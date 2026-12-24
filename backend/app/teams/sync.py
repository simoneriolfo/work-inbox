import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.inbox import SourceItem, SourceRevision
from app.db.teams import TeamsSync
from app.inbox.classifier import Output, Proposal
from app.inbox.ingest import digest, ingest
from app.inbox.source import Source, normalize
from app.services.task_register import begin_write
from app.teams.adapter import TeamsError, messages, text_of
from app.teams.fake import SCOPES, FakeGraph

REQUEST = re.compile(
    r"^\s*(?:richiesta:\s*|puoi\s+|ti chiedo di\s+)(.+)", re.IGNORECASE
)


def action(text: str) -> str | None:
    for line in text.splitlines():
        match = REQUEST.match(line)
        if match:
            return match.group(1).strip()[:160] or None
    return None


class TeamsReview:
    label = "teams-local"

    def available(self) -> bool:
        return True

    def classify(self, source, zone) -> str:
        title = action(source.text)
        if not title:
            return Output(
                schema_version=1, classification="informational", proposals=[]
            ).model_dump_json()
        return Output(
            schema_version=1,
            classification="action_required",
            proposals=[
                Proposal(
                    title=title,
                    action_kind="create_task",
                    confidence="medium",
                    evidence="Il messaggio contiene una richiesta esplicita.",
                    requires_review=True,
                )
            ],
        ).model_dump_json()


def view(row: TeamsSync) -> dict:
    return {
        "scope": row.scope,
        "last_attempt": row.last_attempt,
        "last_success": row.cursor,
        "retry_at": row.retry_at,
        "error": row.error,
        "scanned": row.scanned,
        "proposals": row.proposals,
    }


def sync(db: Session, zone, scope_key: str, scenario: str, *, now=None, reader=None):
    now = (now or datetime.now(UTC)).astimezone(UTC)
    scope = SCOPES[scope_key]
    begin_write(db)
    row = db.get(TeamsSync, scope_key)
    if row is None:
        row = TeamsSync(
            scope=scope_key, seed_at=now.isoformat(), last_attempt=now.isoformat()
        )
        db.add(row)
        db.flush()
    if row.retry_at and now < datetime.fromisoformat(row.retry_at):
        raise TeamsError("teams_backoff", datetime.fromisoformat(row.retry_at))

    since = now - timedelta(days=7)
    if row.cursor:
        since = max(since, datetime.fromisoformat(row.cursor) - timedelta(minutes=5))
    edited = (
        datetime.fromisoformat(row.edited_at)
        if row.edited_at
        else now
        if scope_key == "channel" and scenario == "edit"
        else None
    )
    reader = (
        reader
        if reader is not None
        else FakeGraph(scope, datetime.fromisoformat(row.seed_at), edited, scenario)
    )
    scanned = proposals = 0
    try:
        # Commit the synthetic batch and its cursor together.
        with db.begin_nested():
            seen = set()
            for thread, message in messages(reader, scope, since, now):
                key = f"{scope_key}:{thread}:{message.id}"
                fingerprint = (key, message.updated, text_of(message))
                if fingerprint in seen:
                    continue
                seen.add(fingerprint)
                scanned += 1
                text = fingerprint[2]
                title = action(text)
                reference = f"{scope.name} · thread {thread}"
                if thread != message.id:
                    reference += f" · risposta {message.id}"
                source = normalize(
                    Source(
                        kind="teams",
                        account_key="teams-mock",
                        external_key=key,
                        revision=1,
                        received=message.updated.astimezone(UTC),
                        subject=title or "Messaggio informativo Teams",
                        text=text if title else "",
                        reference=reference,
                        related_reference=f"teams:{scope_key}:{thread}",
                    )
                )
                previous = db.scalar(
                    select(SourceRevision)
                    .join(SourceItem)
                    .where(
                        SourceItem.kind == "teams",
                        SourceItem.account_key == source.account_key,
                        SourceItem.external_key == key,
                    )
                    .order_by(SourceRevision.revision.desc())
                    .limit(1)
                )
                stamp = source.received.isoformat()
                if previous is not None:
                    if stamp < previous.source_date or previous.content_hash == digest(
                        (source.subject, source.text, stamp)
                    ):
                        continue
                    source = replace(source, revision=previous.revision + 1)
                _, added = ingest(db, source, TeamsReview(), zone, atomic=True)
                proposals += added
    except TeamsError as error:
        row.last_attempt = now.isoformat()
        row.error = error.code
        row.retry_at = error.retry_at.isoformat() if error.retry_at else None
        db.commit()
        raise

    row.edited_at = edited.isoformat() if edited is not None else None
    row.last_attempt = row.cursor = now.isoformat()
    row.scanned, row.proposals = scanned, proposals
    row.retry_at = row.error = None
    result = view(row)
    db.commit()
    return result
