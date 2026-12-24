import csv
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.engine import create_sqlite_engine
from app.db.imap import ImapSync
from app.db.mvp import BriefingRun, MvpSettings
from app.imap.fake import demo_mailbox
from app.main import create_app
from app.services.mvp import tick
from app.services.storage import copy_database, export_tasks, prune_backups, readonly

ZONE = ZoneInfo("Europe/Rome")
DAY = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
HEADERS = {"X-Work-Inbox": "1", "Origin": "http://127.0.0.1:4200"}


@pytest.mark.anyio
async def test_manual_end_to_end_and_restore(settings, migrated_database, tmp_path):
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:4200",
            headers=HEADERS,
        ) as client,
    ):
        options = (await client.get("/api/settings/mvp")).json()
        assert not options["enabled"] and options["morning"] == "09:00"
        result = await client.post("/api/inbox/simulate", json={"preset": "demo"})
        assert result.json()["proposed"] == 4
        item = (await client.get("/api/inbox?source=email")).json()["items"][0]
        accepted = await client.post(
            f"/api/inbox/{item['id']}/accept",
            json={
                "title": "=Titolo sintetico",
                "description": "nota non esportabile",
                "priority": "P1",
            },
        )
        assert accepted.status_code == 201
        task_id = accepted.json()["task_id"]
        url = f"/api/tasks/{task_id}"
        task = (await client.get(url)).json()
        for status in ("in_progress", "waiting", "done"):
            fields = {"status": status, "version": task["version"]}
            if status == "waiting":
                fields["blocked_reason"] = "Attesa sintetica"
            transition = await client.post(url + "/transition", json=fields)
            assert transition.status_code == 200, transition.text
            task = transition.json()
            live = (await client.get("/api/briefings/today")).json()["current"]
            assert live["counts"][status] == 1
            assert live["pending"] == 3 and live["new_items"] == 4
            if status == "waiting":
                assert live["waiting"][0]["blocked_reason"] == "Attesa sintetica"
        assert live["imap"]["state"] == "disabled"
        dashboard = (await client.get("/api/dashboard")).json()
        assert live["counts"] == dashboard["counts"]
        assert (
            await client.patch(
                "/api/settings/mvp",
                json={
                    "enabled": False,
                    "briefing_days": 7,
                    "backup_days": 30,
                },
            )
        ).status_code == 200
        assert (
            await client.patch(
                "/api/settings/mvp",
                json={
                    "enabled": True,
                    "morning": "20:00",
                },
            )
        ).status_code == 422

    backup, restored = tmp_path / "backup.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(settings.database_path, backup)
    copy_database(backup, restored)
    with pytest.raises(FileExistsError):
        copy_database(backup, restored)
    with closing(readonly(restored)) as db:
        assert db.execute("SELECT title, status FROM task").fetchone() == (
            "=Titolo sintetico",
            "done",
        )
        assert db.execute("SELECT backup_days FROM mvp_settings").fetchone() == (30,)
        assert db.execute("SELECT COUNT(*) FROM task_source").fetchone() == (1,)
    csv_path, json_path = tmp_path / "tasks.csv", tmp_path / "tasks.json"
    assert export_tasks(restored, csv_path, "csv") == 1
    assert export_tasks(restored, json_path, "json") == 1
    with csv_path.open() as stream:
        assert next(csv.DictReader(stream))["title"] == "'=Titolo sintetico"
    row = json.loads(json_path.read_text())[0]
    assert set(row) == {"id", "title", "status", "priority", "due_at", "project"}


def test_schedule_concurrent_restart_retention_and_simulated_interval(
    settings, migrated_database
):
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as db:
        db.add(
            MvpSettings(
                id=1, enabled=True, sync_minutes=30, briefing_days=1, backup_days=1
            )
        )
        db.add(ImapSync(id=1, enabled=True))
        db.add(
            BriefingRun(
                day="2026-12-23",
                slot="morning",
                created_at=DAY.isoformat(),
                snapshot={},
            )
        )
        db.commit()
    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [
            workers.submit(tick, engine, ZONE, demo_mailbox, DAY) for _ in range(2)
        ]
        for future in futures:
            future.result(timeout=10)
    with Session(engine) as db:
        assert db.scalars(select(BriefingRun.slot)).all() == ["morning"]
        assert db.get(ImapSync, 1).imported == 2
        assert db.get(ImapSync, 1).last_attempt == DAY.isoformat()
    engine.dispose()
    engine = create_sqlite_engine(settings.database_path)
    tick(engine, ZONE, demo_mailbox, DAY + timedelta(hours=9))
    with Session(engine) as db:
        assert db.scalars(select(BriefingRun.slot).order_by(BriefingRun.id)).all() == [
            "morning",
            "evening",
        ]
        assert db.get(ImapSync, 1).imported == 0
    engine.dispose()


def test_backup_retention_has_preview_and_only_managed_names(
    settings, migrated_database, tmp_path
):
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as db:
        db.add(MvpSettings(id=1, backup_days=2))
        db.commit()
    old = tmp_path / "work-inbox-20261220T080000000000Z.sqlite3"
    current = tmp_path / "work-inbox-20261224T080000000000Z.sqlite3"
    unrelated = tmp_path / "other.sqlite3"
    for path in (old, current, unrelated):
        copy_database(settings.database_path, path)
    assert prune_backups(settings.database_path, tmp_path, DAY, False) == 1
    assert old.exists()
    assert prune_backups(settings.database_path, tmp_path, DAY, True) == 1
    assert not old.exists() and current.exists() and unrelated.exists()
    engine.dispose()
