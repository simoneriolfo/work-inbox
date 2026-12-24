import asyncio
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.imap import real_status, run_simulation
from app.api.tasks import dashboard_snapshot
from app.db.imap import ImapSync
from app.db.inbox import InboxProposal, SourceRevision
from app.db.mvp import BriefingRun, MvpSettings
from app.services.task_register import begin_write


def settings_view(row: MvpSettings | None) -> dict:
    if row is None:
        return {
            "enabled": False,
            "morning": "09:00",
            "evening": "18:00",
            "sync_minutes": None,
            "briefing_days": None,
            "backup_days": None,
        }
    return {
        "enabled": row.enabled,
        "morning": row.morning,
        "evening": row.evening,
        "sync_minutes": row.sync_minutes,
        "briefing_days": row.briefing_days,
        "backup_days": row.backup_days,
    }


def snapshot(db, zone, now) -> dict:
    dashboard = dashboard_snapshot(db, zone, now).model_dump(mode="json")
    imap = db.get(ImapSync, 1)
    last = imap.last_success if imap else None
    if not imap or not imap.enabled:
        state = "disabled"
    elif imap.error:
        state = "error"
    elif last is None:
        state = "never"
    elif now - datetime.fromisoformat(last) >= timedelta(hours=24):
        state = "stale"
    else:
        state = "current"
    dashboard.update(
        pending=db.scalar(
            select(func.count())
            .select_from(InboxProposal)
            .where(InboxProposal.status == "pending")
        ),
        new_items=db.scalar(
            select(func.count())
            .select_from(SourceRevision)
            .where(
                func.local_day(SourceRevision.captured_at, zone.key)
                == dashboard["today"]
            )
        ),
        imap={"state": state, "last_success": last},
        real_imap=real_status(db),
    )
    return dashboard


def tick(engine, zone, simulator, now: datetime) -> None:
    local = now.astimezone(zone)
    with Session(engine) as db:
        begin_write(db)
        row = db.get(MvpSettings, 1)
        if row is None:
            return
        if row.briefing_days is not None:
            first = (local.date() - timedelta(days=row.briefing_days - 1)).isoformat()
            db.execute(delete(BriefingRun).where(BriefingRun.day < first))
        if row.enabled and local.weekday() < 5:
            day = local.date().isoformat()
            slots = db.scalars(
                select(BriefingRun.slot).where(BriefingRun.day == day)
            ).all()
            missing = [
                (key, at)
                for key, at in (
                    ("morning", row.morning),
                    ("evening", row.evening),
                )
                if local.strftime("%H:%M") >= at and key not in slots
            ]
            if missing:
                data = snapshot(db, zone, now)
                for key, _ in missing:
                    db.add(
                        BriefingRun(
                            day=day, slot=key, snapshot=data, created_at=now.isoformat()
                        )
                    )
        interval = row.sync_minutes if row.enabled else None
        db.commit()

    if interval is not None:
        with Session(engine) as db:
            try:
                run_simulation(db, zone, simulator, now, scheduled=True)
            except HTTPException as error:
                if error.detail not in {
                    "imap_disabled",
                    "imap_not_due",
                    "imap_backoff",
                    "imap_read_failed",
                }:
                    raise


async def scheduler(app, zone, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(
                tick,
                app.state.engine,
                zone,
                app.state.imap_simulator,
                datetime.now(UTC),
            )
        except SQLAlchemyError:
            app.state.scheduler_error = True
        else:
            app.state.scheduler_error = False
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except TimeoutError:
            continue
