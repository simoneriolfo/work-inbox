from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.dependencies import AppZone, Db, LocalWrite
from app.api.schemas import Input
from app.db.imap import ImapSync, RealImapSync
from app.db.mvp import MvpSettings
from app.imap.client import ImapError, read_page
from app.inbox.classifier import MockProvider
from app.inbox.ingest import RevisionConflict, ingest
from app.services.task_register import begin_write

router = APIRouter(prefix="/api/sources/imap")


class Toggle(Input):
    enabled: bool


def state(db: Db) -> ImapSync:
    row = db.get(ImapSync, 1)
    if row is None:
        row = ImapSync(id=1)
        db.add(row)
        db.flush()
    return row


def view(row: ImapSync | None) -> dict:
    return {
        "mode": "simulation",
        "enabled": row.enabled if row else False,
        "last_attempt": row.last_attempt if row else None,
        "last_success": row.last_success if row else None,
        "retry_at": row.retry_at if row else None,
        "error": row.error if row else None,
        "scanned": row.scanned if row else 0,
        "imported": row.imported if row else 0,
        "proposals": row.proposals if row else 0,
        "more": row.more if row else False,
    }


@router.get("")
def status(db: Db):
    return view(db.get(ImapSync, 1))


def real_status(db: Db) -> dict | None:
    row = db.scalar(
        select(RealImapSync).order_by(RealImapSync.last_attempt.desc()).limit(1)
    )
    if row is None:
        return None
    return {
        "state": row.state,
        "last_attempt": row.last_attempt,
        "last_success": row.last_success,
        "scanned": row.scanned,
        "imported": row.imported,
        "proposals": row.proposals,
    }


@router.get("/real")
def real_status_route(db: Db):
    return real_status(db)


@router.patch("", dependencies=LocalWrite)
def toggle(fields: Toggle, db: Db):
    begin_write(db)
    row = state(db)
    row.enabled = fields.enabled
    db.commit()
    return view(row)


@router.post("/sync", dependencies=LocalWrite)
def sync(fields: Input, db: Db, zone: AppZone, request: Request):
    return run_simulation(db, zone, request.app.state.imap_simulator, datetime.now(UTC))


def run_simulation(db, zone, simulator, now, *, scheduled=False):
    begin_write(db)
    row = state(db)
    if not row.enabled:
        raise HTTPException(409, detail="imap_disabled")
    if row.retry_at and now < datetime.fromisoformat(row.retry_at):
        raise HTTPException(429, detail="imap_backoff")
    interval = None
    if scheduled:
        options = db.get(MvpSettings, 1)
        if options is None or not options.enabled or options.sync_minutes is None:
            raise HTTPException(409, detail="imap_not_due")
        interval = options.sync_minutes
    if (
        interval is not None
        and row.last_attempt
        and (
            now < datetime.fromisoformat(row.last_attempt) + timedelta(minutes=interval)
        )
    ):
        raise HTTPException(409, detail="imap_not_due")
    try:
        # The HTTP route can use only the synthetic mailbox. No config, host or
        # credentials from requests can influence the transport or classifier.
        seed = datetime.fromisoformat(row.seed_at) if row.seed_at else now
        mailbox = simulator(seed)
        with db.begin_nested():
            page = read_page(mailbox, row.validity, row.last_uid, now)
            results = [
                ingest(db, source, MockProvider(), zone, atomic=True)
                for source in page.sources
            ]
        row.seed_at = seed.isoformat()
        row.validity, row.last_uid = page.validity, page.uid
        row.last_attempt = row.last_success = now.isoformat()
        row.error = row.retry_at = None
        row.failures = 0
        row.scanned = page.scanned
        row.imported = sum(kind != "replay" for kind, _ in results)
        row.proposals = sum(count for _, count in results)
        row.more = page.more
        result = view(row)
        db.commit()
        return result
    except (ImapError, RevisionConflict):
        # Record the failed attempt while keeping the previous good cursor.
        row.failures += 1
        row.last_attempt = now.isoformat()
        row.retry_at = (
            now + timedelta(seconds=min(300, 5 * 2 ** min(row.failures - 1, 6)))
        ).isoformat()
        row.error = "imap_read_failed"
        db.commit()
        raise HTTPException(503, detail="imap_read_failed") from None
