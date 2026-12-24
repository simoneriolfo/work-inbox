from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter()
REQUIRED_REVISION = "0006"


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/health", response_model=Health)
def health(request: Request) -> Health:
    try:
        with request.app.state.engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
    except SQLAlchemyError:
        revision = None

    if revision != REQUIRED_REVISION:
        raise HTTPException(status_code=503, detail="database_unavailable")

    return Health()
