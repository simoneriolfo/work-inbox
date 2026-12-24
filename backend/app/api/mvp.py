from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import Field, model_validator
from sqlalchemy import select, text

from app.api.dependencies import AppZone, Db, LocalWrite
from app.api.schemas import Input
from app.db.mvp import BriefingRun, MvpSettings
from app.services.mvp import settings_view, snapshot
from app.services.task_register import begin_write

router = APIRouter(prefix="/api")
Clock = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
Days = Annotated[int, Field(ge=1, le=3650)]


class Schedule(Input):
    enabled: bool
    morning: Clock = "09:00"
    evening: Clock = "18:00"
    sync_minutes: Annotated[int, Field(ge=5, le=1440)] | None = None
    briefing_days: Days | None = None
    backup_days: Days | None = None

    @model_validator(mode="after")
    def ordered(self):
        if self.morning >= self.evening:
            raise ValueError("L’orario mattutino deve precedere quello serale")
        return self


@router.get("/briefings/today")
def briefing(db: Db, zone: AppZone):
    now = datetime.now(UTC)
    db.execute(text("BEGIN"))
    current = snapshot(db, zone, now)
    saved = db.scalars(
        select(BriefingRun)
        .where(
            BriefingRun.day == current["today"],
        )
        .order_by(BriefingRun.id)
    ).all()
    return {
        "current": current,
        "drafts": [
            {
                "slot": row.slot,
                "created_at": row.created_at,
                "snapshot": row.snapshot,
            }
            for row in saved
        ],
    }


@router.get("/settings/mvp")
def read_settings(db: Db, request: Request):
    return {
        **settings_view(db.get(MvpSettings, 1)),
        "error": request.app.state.scheduler_error,
    }


@router.patch("/settings/mvp", dependencies=LocalWrite)
def update_settings(values: Schedule, db: Db, request: Request):
    begin_write(db)
    row = db.get(MvpSettings, 1)
    if row is None:
        row = MvpSettings(id=1)
        db.add(row)
    for name, value in values.model_dump().items():
        setattr(row, name, value)
    db.commit()
    return {**settings_view(row), "error": request.app.state.scheduler_error}
