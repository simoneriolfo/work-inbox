from typing import Literal

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.dependencies import AppZone, Db, LocalWrite
from app.api.schemas import Input
from app.db.teams import TeamsSync
from app.teams.adapter import TeamsError
from app.teams.sync import sync, view

router = APIRouter(prefix="/api/sources/teams")


class Simulation(Input):
    scope: Literal["chat", "channel"] = "channel"
    scenario: Literal["normal", "edit", "access", "quota"] = "normal"


@router.get("")
def status(db: Db):
    return {
        "real_available": False,
        "rows": [
            view(row) for row in db.scalars(select(TeamsSync).order_by(TeamsSync.scope))
        ],
    }


@router.post("/simulate", dependencies=LocalWrite)
def simulate(fields: Simulation, db: Db, zone: AppZone):
    try:
        return sync(db, zone, fields.scope, fields.scenario)
    except TeamsError as error:
        raise HTTPException(429 if error.retry_at else 503, detail=error.code) from None
