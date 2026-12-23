from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import Settings


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        database_path=tmp_path / "synthetic.sqlite3",
        timezone="Europe/Rome",
        connector_mode="mock",
    )


@pytest.fixture
def migration_config(settings):
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.attributes["database_path"] = settings.database_path
    return config


@pytest.fixture
def migrated_database(migration_config):
    command.upgrade(migration_config, "head")
