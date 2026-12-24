from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from app.api.dependencies import AppZone, Db
from app.services.planning import WeeklyReport, report

router = APIRouter(prefix="/api/reports")


@router.get("/weekly", response_model=WeeklyReport)
def weekly(
    db: Db,
    zone: AppZone,
    day: date | None = None,
    capacity: int = Query(default=480, ge=15, le=1440),
    project_id: int | None = Query(default=None, ge=0),
):
    now = datetime.now(zone)
    selected = day or now.date()
    if not date(2, 1, 1) <= selected <= date(9998, 12, 31):
        raise HTTPException(422, detail="invalid_request")
    monday = selected - timedelta(days=selected.weekday())
    db.execute(text("BEGIN"))
    return report(db, now, monday, capacity, project_id)
