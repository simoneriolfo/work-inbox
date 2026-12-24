import sqlite3

import pytest
from alembic import command
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app


async def get_health(settings: Settings, base_url: str):
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=base_url) as client,
    ):
        return await client.get("/health")


@pytest.mark.anyio
async def test_health(settings, migrated_database):
    response = await get_health(settings, "http://127.0.0.1")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_health_without_migration(settings):
    response = await get_health(settings, "http://localhost")

    assert response.status_code == 503
    assert response.json() == {"detail": "database_unavailable"}


@pytest.mark.anyio
async def test_host_validation(settings):
    response = await get_health(settings, "http://example.test")

    assert response.status_code == 400


def test_migration_reapply(settings, migration_config):
    command.upgrade(migration_config, "head")
    command.downgrade(migration_config, "base")
    command.upgrade(migration_config, "head")

    with sqlite3.connect(settings.database_path) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("0008",)]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("connector_mode", "remote"),
        ("timezone", "Synthetic/Invalid"),
        ("database_path", ""),
    ],
)
def test_invalid_configuration(field, value):
    with pytest.raises(ValidationError, match=field):
        Settings(_env_file=None, **{field: value})
