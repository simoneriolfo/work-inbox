import sqlite3
from contextlib import closing
from datetime import datetime
from stat import S_IMODE
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.storage import copy_database

ORIGIN = "http://127.0.0.1:4200"
HEADERS = {"X-Work-Inbox": "1", "Origin": ORIGIN}


def launch(settings):
    app = create_app(settings)
    client = AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN)
    return app.router.lifespan_context(app), client


@pytest.mark.anyio
async def test_release_update_recovery_and_restart(
    settings, migration_config, tmp_path
):
    command.upgrade(migration_config, "0008")
    initial = settings.database_path
    assert S_IMODE(initial.stat().st_mode) == 0o600
    today = datetime.now(ZoneInfo(settings.timezone))
    stamp = today.isoformat()
    # DB values for instants are UTC, while a planned calendar date stays local.
    utc = today.astimezone(ZoneInfo("UTC")).isoformat(timespec="microseconds")
    with closing(sqlite3.connect(initial)) as db:
        with db:
            db.executemany(
                """
                INSERT INTO task (title, status, priority, estimated_minutes,
                    planned_at, created_at, updated_at, version)
                VALUES (?, 'todo', 'P2', 30, ?, ?, ?, 1)
                """,
                [(f"Attività sintetica {i}", stamp[:10], utc, utc) for i in range(500)],
            )
            db.execute("""
                INSERT INTO task_event (task_id, event_type, actor,
                    change_summary, timestamp)
                SELECT id, 'created', 'local_user', 'Attività creata', created_at
                FROM task
            """)

    backup = tmp_path / "before-update.sqlite3"
    restored = tmp_path / "safe-copy.sqlite3"
    with pytest.raises(ValueError, match="schema"):
        copy_database(initial, backup)
    assert not backup.exists()
    copy_database(initial, backup, previous_schema=True)
    copy_database(backup, restored, previous_schema=True)
    with pytest.raises(FileExistsError):
        copy_database(backup, restored, previous_schema=True)
    assert S_IMODE(backup.stat().st_mode) == S_IMODE(restored.stat().st_mode) == 0o600

    migration_config.attributes["database_path"] = restored
    command.upgrade(migration_config, "head")
    command.check(migration_config)
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0008",
        )
    recovered = settings.model_copy(update={"database_path": restored})
    lifespan, client = launch(recovered)
    async with lifespan, client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/api/tasks/1")).json()["actual_minutes"] is None
        first = await client.post(
            "/api/sources/teams/simulate", json={}, headers=HEADERS
        )
        assert first.json()["proposals"] == 2

    lifespan, client = launch(recovered)
    async with lifespan, client:
        report = (
            await client.get("/api/reports/weekly", params={"day": stamp[:10]})
        ).json()
        assert report["totals"]["new"] == report["totals"]["open"] == 500
        assert report["workload"]["estimated_minutes"] == 15_000
        replay = await client.post(
            "/api/sources/teams/simulate", json={}, headers=HEADERS
        )
        assert replay.json()["proposals"] == 0
        assert (await client.get("/api/inbox?source=teams")).json()["total"] == 2


@pytest.mark.anyio
async def test_cross_origin_reads_and_no_validation_payload_logging(
    settings, migrated_database, caplog
):
    lifespan, client = launch(settings)
    marker = "segreto-fittizio-riconoscibile"
    async with lifespan, client:
        for headers in (
            {"Origin": "https://example.test"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Sec-Fetch-Site": "same-site"},
        ):
            response = await client.get("/api/tasks", headers=headers)
            assert response.status_code == 403
            assert response.json() == {"detail": "invalid_origin"}
            assert response.headers["cache-control"] == "no-store"
        assert (
            await client.get("/api/tasks", headers={"Sec-Fetch-Site": "same-origin"})
        ).is_success
        assert (await client.get("/openapi.json")).status_code == 404
        response = await client.post(
            "/api/tasks", json={"title": "Attività", "unknown": marker}, headers=HEADERS
        )
        assert response.status_code == 422 and marker not in response.text
        assert marker not in caplog.text
