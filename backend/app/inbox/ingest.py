import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.inbox import InboxAudit, InboxProposal, SourceItem, SourceRevision
from app.domain.dates import now_utc
from app.inbox.classifier import (
    PROMPT_VERSION,
    Provider,
    ProviderUnavailable,
    grounded_output,
    review_proposal,
)
from app.inbox.source import Source, normalize
from app.services.task_register import begin_write

CLAIM_TIMEOUT = timedelta(seconds=90)
FALLBACK = "manual-review"


class RevisionConflict(Exception):
    pass


def audit(
    db: Session,
    revision_id: int,
    event_type: str,
    proposal_id: int | None = None,
    *,
    actor: str = "system",
) -> None:
    db.add(
        InboxAudit(
            revision_id=revision_id,
            proposal_id=proposal_id,
            event_type=event_type,
            actor=actor,
            timestamp=now_utc(),
        )
    )


def digest(values) -> str:
    payload = json.dumps(values, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return sha256(payload).hexdigest()


def latest_revision(db: Session, item_id: int) -> int | None:
    return db.scalar(
        select(func.max(SourceRevision.revision)).where(
            SourceRevision.source_item_id == item_id
        )
    )


def can_retry(revision: SourceRevision) -> bool:
    if revision.state in ("invalid", "unavailable"):
        return True
    return revision.state == "processing" and (
        datetime.now(UTC) - datetime.fromisoformat(revision.claimed_at) >= CLAIM_TIMEOUT
    )


def supersede(db: Session, proposals) -> None:
    for row in proposals:
        row.status = "superseded"
        audit(db, row.revision_id, "superseded", row.id)


def claim(
    db: Session,
    source: Source,
    provider: Provider,
    *,
    atomic: bool = False,
) -> tuple[int, int] | Literal["replay", "superseded"]:
    if not atomic:
        begin_write(db)
    item = db.scalar(
        select(SourceItem).where(
            SourceItem.kind == source.kind,
            SourceItem.account_key == source.account_key,
            SourceItem.external_key == source.external_key,
        )
    )
    if item is None:
        item = SourceItem(
            kind=source.kind,
            account_key=source.account_key,
            external_key=source.external_key,
            reference=source.reference,
            related_reference=source.related_reference,
        )
        db.add(item)
        db.flush()
    current = latest_revision(db, item.id)
    source_date = source.received.astimezone(UTC).isoformat()
    fingerprint = digest((source.subject, source.text, source_date))
    previous = db.scalar(
        select(SourceRevision).where(
            SourceRevision.source_item_id == item.id,
            SourceRevision.revision == source.revision,
        )
    )
    if previous is not None:
        if previous.content_hash != fingerprint:
            if not atomic:
                db.rollback()
            raise RevisionConflict
        if not atomic:
            db.commit()
        return "replay"

    latest = current is None or source.revision > current
    now = now_utc()
    revision = SourceRevision(
        source_item_id=item.id,
        revision=source.revision,
        subject=source.subject,
        excerpt=source.text[:280],
        content_hash=fingerprint,
        source_date=source_date,
        captured_at=now,
        claimed_at=now,
        attempt=1,
        state="processing" if latest else "superseded",
        provider_label=provider.label,
        prompt_version=PROMPT_VERSION,
    )
    db.add(revision)
    db.flush()
    audit(db, revision.id, "captured")
    if latest and current is not None:
        supersede(
            db,
            db.scalars(
                select(InboxProposal)
                .join(SourceRevision)
                .where(
                    SourceRevision.source_item_id == item.id,
                    SourceRevision.revision < source.revision,
                    InboxProposal.status == "pending",
                )
            ),
        )
    result = (revision.id, revision.attempt) if latest else "superseded"
    if not atomic:
        db.commit()
    return result


def retryable(db: Session, revision: SourceRevision) -> bool:
    if not can_retry(revision) or revision.revision != latest_revision(
        db, revision.source_item_id
    ):
        return False
    decided = db.scalar(
        select(InboxProposal.id)
        .where(
            InboxProposal.revision_id == revision.id,
            InboxProposal.status.in_(("accepted", "ignored", "linked")),
        )
        .limit(1)
    )
    return decided is None


def claim_retry(
    db: Session, revision_id: int, provider: Provider
) -> tuple[int, int] | None:
    begin_write(db)
    revision = db.get(SourceRevision, revision_id)
    if revision is None or not retryable(db, revision):
        db.rollback()
        return None
    revision.attempt += 1
    revision.claimed_at = now_utc()
    revision.state = "processing"
    revision.provider_label = provider.label
    revision.prompt_version = PROMPT_VERSION
    audit(db, revision.id, "retry", actor="local_user")
    result = (revision.id, revision.attempt)
    db.commit()
    return result


def classify(
    db: Session,
    claim_id: tuple[int, int],
    source: Source,
    provider: Provider,
    zone: ZoneInfo,
    *,
    atomic: bool = False,
) -> tuple[str, int]:
    output = None
    try:
        output = grounded_output(provider.classify(source, zone), source, zone)
        state = "classified"
    except ProviderUnavailable:
        state = "unavailable"
    except (ValueError, OverflowError):
        state = "invalid"

    revision_id, attempt = claim_id
    if not atomic:
        begin_write(db)
    revision = db.get(SourceRevision, revision_id)
    if revision.attempt != attempt or revision.state != "processing":
        db.rollback()
        return "superseded", 0
    if revision.revision != latest_revision(db, revision.source_item_id):
        revision.state = "superseded"
        audit(db, revision_id, "superseded")
        if not atomic:
            db.commit()
        return "superseded", 0
    revision.state = state
    revision.classification = output.classification if output else None
    audit(db, revision_id, state)
    existing = {
        row.fingerprint: row
        for row in db.scalars(
            select(InboxProposal).where(InboxProposal.revision_id == revision_id)
        )
    }
    if output is not None:
        fallback = existing.get(FALLBACK)
        if fallback is not None and fallback.status == "pending":
            supersede(db, [fallback])
        proposals = ((digest(p.model_dump()), p) for p in output.proposals)
    else:
        reason = (
            "Il classificatore ha restituito un risultato non valido."
            if state == "invalid"
            else "Il classificatore locale non è disponibile."
        )
        proposals = [(FALLBACK, review_proposal(reason))]

    created = 0
    for fingerprint, proposal in proposals:
        if fingerprint in existing:
            continue
        row = InboxProposal(
            revision_id=revision_id,
            fingerprint=fingerprint,
            payload={"schema_version": 1, **proposal.model_dump()},
            status="pending",
            created_at=now_utc(),
        )
        db.add(row)
        db.flush()
        audit(db, revision_id, "proposed", row.id)
        created += 1
    if not atomic:
        db.commit()
    return state, created


def ingest(
    db: Session,
    source: Source,
    provider: Provider,
    zone: ZoneInfo,
    *,
    atomic: bool = False,
):
    source = normalize(source)
    identifier = claim(db, source, provider, atomic=atomic)
    if isinstance(identifier, str):
        return identifier, 0
    return classify(db, identifier, source, provider, zone, atomic=atomic)
