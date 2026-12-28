import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.catalog import router as catalog_router
from app.api.dependencies import is_local_request
from app.api.github import router as github_router
from app.api.health import router as health_router
from app.api.imap import router as imap_router
from app.api.inbox import router as inbox_router
from app.api.mvp import router as mvp_router
from app.api.planning import router as planning_router
from app.api.tasks import router as tasks_router
from app.api.teams import router as teams_router
from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.imap.fake import demo_mailbox
from app.inbox.classifier import MockProvider, OllamaProvider, Provider
from app.services.mvp import scheduler


def create_app(
    settings: Settings | None = None, *, inbox_provider: Provider | None = None
) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_sqlite_engine(settings.database_path)
        app.state.engine = engine
        stop = asyncio.Event()
        worker = asyncio.create_task(scheduler(app, ZoneInfo(settings.timezone), stop))
        try:
            yield
        finally:
            stop.set()
            try:
                await worker
            finally:
                engine.dispose()

    app = FastAPI(
        title="Work Inbox",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.timezone = settings.timezone
    app.state.scheduler_error = False
    app.state.imap_simulator = demo_mailbox
    if inbox_provider is not None:
        app.state.inbox_provider = inbox_provider
    elif settings.classifier_provider == "ollama" and settings.ollama_model:
        app.state.inbox_provider = OllamaProvider(
            settings.ollama_model, settings.ollama_port
        )
    else:
        app.state.inbox_provider = MockProvider()

    @app.middleware("http")
    async def protect_local_responses(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        if not is_local_request(request):
            response = JSONResponse(
                status_code=403, content={"detail": "invalid_origin"}
            )
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "detail": "invalid_request",
                "fields": [list(issue["loc"]) for issue in error.errors()],
            },
        )

    @app.exception_handler(IntegrityError)
    async def conflict(_request: Request, _error: IntegrityError):
        return JSONResponse(status_code=409, content={"detail": "data_conflict"})

    @app.exception_handler(OperationalError)
    async def database_unavailable(_request: Request, _error: OperationalError):
        return JSONResponse(status_code=503, content={"detail": "database_unavailable"})

    app.include_router(health_router)
    app.include_router(catalog_router)
    app.include_router(tasks_router)
    app.include_router(inbox_router)
    app.include_router(imap_router)
    app.include_router(github_router)
    app.include_router(teams_router)
    app.include_router(mvp_router)
    app.include_router(planning_router)
    return app
