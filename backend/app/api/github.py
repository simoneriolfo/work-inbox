from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.dependencies import AppZone, Db, LocalWrite
from app.api.schemas import Input
from app.db.github import GithubSync
from app.github.adapter import Criterion, GithubError, Scope
from app.github.fake import DEMO_REPO
from app.github.sync import sync_repository, view

router = APIRouter(prefix="/api/sources/github")


class Simulation(Input):
    scenario: Literal["normal", "closed", "access", "quota"] = "normal"
    criterion: Criterion = "repo"


@router.get("")
def status(db: Db):
    rows = db.scalars(
        select(GithubSync).order_by(GithubSync.last_attempt.desc()).limit(30)
    )
    return {"rows": [view(row) for row in rows]}


@router.post("/simulate", dependencies=LocalWrite)
def simulate(fields: Simulation, zone: AppZone, request: Request):
    try:
        return sync_repository(
            request.app.state.engine,
            zone,
            Scope(DEMO_REPO, fields.criterion, "collaudatore"),
            scenario=fields.scenario,
        )
    except GithubError as error:
        code = 429 if error.retry_at else 409 if error.code == "github_busy" else 503
        raise HTTPException(code, detail=error.code) from None
