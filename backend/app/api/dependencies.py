from collections.abc import Iterator
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def is_local_request(request: Request) -> bool:
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    return (origin is None or origin == f"http://{host}") and (
        request.headers.get("sec-fetch-site") in (None, "same-origin", "none")
    )


def require_local_write(request: Request) -> None:
    if request.headers.get("x-work-inbox") != "1" or not is_local_request(request):
        raise HTTPException(403, detail="invalid_origin")

    if request.method in {"POST", "PATCH"}:
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
        if media_type != "application/json":
            raise HTTPException(415, detail="json_required")


def get_zone(request: Request) -> ZoneInfo:
    return ZoneInfo(request.app.state.timezone)


Db = Annotated[Session, Depends(get_session)]
AppZone = Annotated[ZoneInfo, Depends(get_zone)]
LocalWrite = [Depends(require_local_write)]
