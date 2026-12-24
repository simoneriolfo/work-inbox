from collections import defaultdict
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import joinedload

from app.api.dependencies import AppZone, Db, LocalWrite
from app.api.schemas import Body, Id, Input, TaskCreate, Temporal, Title
from app.db.inbox import (
    InboxAudit,
    InboxProposal,
    SourceItem,
    SourceRevision,
    TaskSource,
)
from app.db.models import Task
from app.domain.dates import now_utc
from app.domain.tasks import Priority
from app.inbox.classifier import Provider
from app.inbox.fixtures import demo_batch
from app.inbox.ingest import (
    RevisionConflict,
    audit,
    claim_retry,
    classify,
    ingest,
    latest_revision,
    retryable,
)
from app.inbox.similarity import suggestions
from app.inbox.source import SourceKind, native_github_link
from app.services.task_register import (
    begin_write,
    create_task,
    find_task,
    log_event,
    touch_task,
)

router = APIRouter(prefix="/api/inbox")
ProposalStatus = Literal["pending", "accepted", "ignored", "linked", "superseded"]
WITH_SOURCE = joinedload(InboxProposal.revision).joinedload(SourceRevision.item)


class Accept(Input):
    title: Title
    description: Body | None = None
    project_id: Id | None = None
    priority: Priority = Priority.P2
    due_at: Temporal | None = None


class Link(Input):
    task_id: Id


class Simulate(Input):
    preset: Literal["demo", "revision"] = "demo"


def provider_for(request: Request) -> Provider:
    return request.app.state.inbox_provider


def revision_view(revision: SourceRevision, *, can_retry: bool = False) -> dict:
    item = revision.item
    return {
        "id": revision.id,
        "revision": revision.revision,
        "kind": item.kind,
        "real_imap": item.account_key.startswith("imap-real:"),
        "reference": item.reference,
        "native_url": native_github_link(item.account_key, item.reference),
        "subject": revision.subject,
        "excerpt": revision.excerpt,
        "source_date": revision.source_date,
        "state": revision.state,
        "classification": revision.classification,
        "provider": revision.provider_label,
        "retryable": can_retry,
    }


@router.get("")
def inbox(
    db: Db,
    status: ProposalStatus = "pending",
    source: SourceKind | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
):
    db.execute(text("BEGIN"))
    filters = [InboxProposal.status == status]
    if source is not None:
        filters.append(
            InboxProposal.revision.has(
                SourceRevision.item.has(SourceItem.kind == source)
            )
        )
    total = db.scalar(select(func.count()).select_from(InboxProposal).where(*filters))
    rows = list(
        db.scalars(
            select(InboxProposal)
            .options(WITH_SOURCE)
            .where(*filters)
            .order_by(InboxProposal.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    hints = suggestions(db, rows)
    decisions = defaultdict(list)
    history = db.scalars(
        select(InboxAudit)
        .where(
            or_(
                InboxAudit.proposal_id.in_([row.id for row in rows]),
                InboxAudit.proposal_id.is_(None)
                & InboxAudit.revision_id.in_([row.revision_id for row in rows]),
            )
        )
        .order_by(InboxAudit.id.desc())
    )
    for event in history:
        decisions[(event.proposal_id, event.revision_id)].append(
            {
                "event": event.event_type,
                "actor": event.actor,
                "timestamp": event.timestamp,
            }
        )
    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "status": row.status,
                "proposal": row.payload,
                "linked_task_id": row.linked_task_id,
                "created_at": row.created_at,
                "source": revision_view(row.revision),
                "suggestions": hints.get(row.id, []),
                "events": sorted(
                    decisions[(row.id, row.revision_id)]
                    + decisions[(None, row.revision_id)],
                    key=lambda event: event["timestamp"],
                    reverse=True,
                ),
            }
            for row in rows
        ],
    }


@router.get("/revisions")
def recent_sources(db: Db):
    rows = db.scalars(
        select(SourceRevision)
        .options(joinedload(SourceRevision.item))
        .order_by(SourceRevision.id.desc())
        .limit(20)
    )
    return [revision_view(row, can_retry=retryable(db, row)) for row in rows]


@router.get("/provider")
def provider_status(request: Request):
    provider = provider_for(request)
    return {"name": provider.label, "available": provider.available()}


@router.post("/simulate", dependencies=LocalWrite)
def simulate(fields: Simulate, db: Db, zone: AppZone, request: Request):
    counter = {
        "classified": 0,
        "invalid": 0,
        "unavailable": 0,
        "superseded": 0,
        "replay": 0,
    }
    proposed = 0
    provider = provider_for(request)
    for source in demo_batch(fields.preset):
        try:
            state, created = ingest(db, source, provider, zone)
        except RevisionConflict as error:
            raise HTTPException(409, detail="source_revision_conflict") from error
        proposed += created
        counter[state] += 1
    return {**counter, "proposed": proposed}


@router.post("/revisions/{revision_id}/retry", dependencies=LocalWrite)
def retry(revision_id: Id, fields: Input, db: Db, zone: AppZone, request: Request):
    revision = db.get(SourceRevision, revision_id)
    if revision is None:
        raise HTTPException(404, detail="revision_not_found")
    source = next(
        (
            row
            for row in [*demo_batch("demo"), *demo_batch("revision")]
            if (row.kind, row.account_key, row.external_key, row.revision)
            == (
                revision.item.kind,
                revision.item.account_key,
                revision.item.external_key,
                revision.revision,
            )
        ),
        None,
    )
    if source is None:
        raise HTTPException(409, detail="revision_cannot_retry")
    db.rollback()
    provider = provider_for(request)
    identifier = claim_retry(db, revision_id, provider)
    if not identifier:
        raise HTTPException(409, detail="revision_cannot_retry")
    state, proposed = classify(db, identifier, source, provider, zone)
    return {"state": state, "proposed": proposed}


def pending(db: Db, proposal_id: int) -> InboxProposal:
    begin_write(db)
    row = db.get(InboxProposal, proposal_id)
    if row is None:
        raise HTTPException(404, detail="proposal_not_found")
    if row.status != "pending" or row.revision.state == "processing":
        raise HTTPException(409, detail="proposal_decided")
    return row


def decision(
    db: Db, row: InboxProposal, status: ProposalStatus, task: Task | None = None
):
    row.status = status
    row.linked_task_id = task.id if task else None
    if task is not None:
        item_id = row.revision.source_item_id
        existing = db.scalar(
            select(TaskSource).where(
                TaskSource.task_id == task.id,
                TaskSource.source_item_id == item_id,
            )
        )
        if existing is None:
            db.add(
                TaskSource(
                    task_id=task.id,
                    source_item_id=item_id,
                    revision_id=row.revision_id,
                    relation_kind=status,
                    linked_at=now_utc(),
                )
            )
            if status == "linked":
                touch_task(task)
            log_event(db, task, "source_linked", "Fonte Inbox associata")
    audit(db, row.revision_id, status, row.id, actor="local_user")
    db.commit()


@router.post("/{proposal_id}/accept", status_code=201, dependencies=LocalWrite)
def accept(proposal_id: Id, fields: Accept, db: Db, zone: AppZone):
    row = pending(db, proposal_id)
    if (
        row.revision.provider_label == "github-local"
        and row.payload["action_kind"] == "update_task"
    ):
        raise HTTPException(409, detail="github_closure_review")
    task = create_task(db, TaskCreate(**fields.model_dump()), zone)
    task_id = task.id
    decision(db, row, "accepted", task)
    return {"task_id": task_id, "status": "accepted"}


@router.post("/{proposal_id}/link", dependencies=LocalWrite)
def link(proposal_id: Id, fields: Link, db: Db):
    row = pending(db, proposal_id)
    task = find_task(db, fields.task_id)
    decision(db, row, "linked", task)
    return {"task_id": fields.task_id, "status": "linked"}


@router.post("/{proposal_id}/ignore", dependencies=LocalWrite)
def ignore(proposal_id: Id, fields: Input, db: Db):
    row = pending(db, proposal_id)
    decision(db, row, "ignored")
    return {"status": "ignored"}


@router.post("/{proposal_id}/reopen", dependencies=LocalWrite)
def reopen(proposal_id: Id, fields: Input, db: Db):
    begin_write(db)
    row = db.get(InboxProposal, proposal_id)
    if row is None:
        raise HTTPException(404, detail="proposal_not_found")
    if row.status not in ("linked", "ignored"):
        raise HTTPException(409, detail="proposal_decided")
    item_id = row.revision.source_item_id
    task_id = row.linked_task_id
    new_status = (
        "pending"
        if row.revision.revision == latest_revision(db, item_id)
        else "superseded"
    )
    row.linked_task_id = None
    row.status = new_status
    if task_id is not None:
        others = db.scalar(
            select(InboxProposal.id)
            .join(SourceRevision)
            .where(
                InboxProposal.linked_task_id == task_id,
                SourceRevision.source_item_id == item_id,
                InboxProposal.id != row.id,
            )
            .limit(1)
        )
        if others is None:
            association = db.scalar(
                select(TaskSource).where(
                    TaskSource.task_id == task_id, TaskSource.source_item_id == item_id
                )
            )
            if association is not None:
                db.delete(association)
                task = db.get(Task, task_id)
                touch_task(task)
                log_event(db, task, "source_unlinked", "Associazione Inbox annullata")
    status = row.status
    audit(db, row.revision_id, "reopened", row.id, actor="local_user")
    db.commit()
    return {"status": status}
