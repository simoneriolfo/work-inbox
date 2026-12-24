import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.teams.adapter import TeamsError, messages
from app.teams.fake import SCOPES, FakeGraph

HEADERS = {"X-Work-Inbox": "1", "Origin": "http://127.0.0.1:4200"}
ENDPOINT = "/api/sources/teams"


def client_for(app):
    return AsyncClient(
        transport=ASGITransport(app=app), base_url=HEADERS["Origin"], headers=HEADERS
    )


@pytest.mark.anyio
async def test_synthetic_channel_chat_and_failures(settings, migrated_database):
    app = create_app(settings)
    async with app.router.lifespan_context(app), client_for(app) as client:
        assert (await client.get(ENDPOINT)).json() == {
            "real_available": False,
            "rows": [],
        }
        simulate = f"{ENDPOINT}/simulate"
        first = await client.post(simulate, json={})
        assert first.status_code == 200, first.text
        assert first.json()["scanned"] == 4
        assert first.json()["proposals"] == 2
        assert (await client.post(simulate, json={})).json()["proposals"] == 0
        inbox = await client.get("/api/inbox", params={"source": "teams"})
        rows = inbox.json()["items"]
        assert len(rows) == 2
        reply = next(
            row for row in rows if "risposta 101" in row["source"]["reference"]
        )
        assert reply["source"]["native_url"] is None
        assert [hint["match"] for hint in reply["suggestions"]] == ["reference"]
        edit = await client.post(simulate, json={"scenario": "edit"})
        assert edit.json()["proposals"] == 1
        updated = (await client.get("/api/inbox", params={"source": "teams"})).json()[
            "items"
        ]
        assert any(row["source"]["revision"] == 2 for row in updated)
        assert any(
            row["source"]["revision"] == 1
            for row in (
                await client.get(
                    "/api/inbox", params={"source": "teams", "status": "superseded"}
                )
            ).json()["items"]
        )
        chat = await client.post(simulate, json={"scope": "chat"})
        assert chat.json()["proposals"] == 1
        assert (await client.get("/api/tasks")).json()["total"] == 0

        last = edit.json()["last_success"]
        assert (
            await client.post(simulate, json={"scenario": "access"})
        ).status_code == 503
        state = (await client.get(ENDPOINT)).json()["rows"][0]
        assert state["error"] == "teams_unavailable" and state["last_success"] == last
        assert (
            await client.post(simulate, json={"scenario": "quota"})
        ).status_code == 429
        state = (await client.get(ENDPOINT)).json()["rows"][0]
        assert state["retry_at"] and state["last_success"] == last
        blocked = await client.post(simulate, json={})
        assert (
            blocked.status_code == 429 and blocked.json()["detail"] == "teams_backoff"
        )


def test_graph_scope_and_seven_days():
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)
    chat = SCOPES["chat"]
    channel = SCOPES["channel"]
    cutoff = now - timedelta(days=7)

    class ChatReader(FakeGraph):
        def get(self, path, params):
            assert path == chat.path
            assert params["$orderby"] == "lastModifiedDateTime desc"
            assert params["$filter"].startswith("lastModifiedDateTime gt ")
            return super().get(path, params)

    assert (
        len(list(messages(ChatReader(chat, now, None, "normal"), chat, cutoff, now)))
        == 2
    )
    old = FakeGraph(channel, cutoff, now, "normal")
    assert list(messages(old, channel, cutoff, now)) == []

    class InvalidLink:
        def get(self, path, _params):
            assert path == channel.path
            return (
                200,
                {},
                {
                    "value": [],
                    "@odata.nextLink": f"https://other.invalid{path}?%24skiptoken=demo",
                },
            )

    with pytest.raises(TeamsError, match="teams_invalid_pagination"):
        list(messages(InvalidLink(), channel, cutoff, now))


@pytest.mark.anyio
async def test_migration_preserves_existing_inbox_and_task_links(
    settings, migration_config
):
    command.upgrade(migration_config, "0007")
    with sqlite3.connect(settings.database_path) as db:
        db.execute("""
            INSERT INTO task (id, title, status, priority,
                created_at, updated_at, version)
            VALUES (1, 'Attività preesistente', 'todo', 'P2',
                    '2026-12-24T11:00:00+00:00', '2026-12-24T11:00:00+00:00', 1)
        """)
        db.execute("""
            INSERT INTO source_item (id, kind, account_key, external_key, reference)
            VALUES (1, 'email', 'mock', 'test-1', 'Email sintetica')
        """)
        db.execute("""
            INSERT INTO source_revision (id, source_item_id, revision, subject, excerpt,
                content_hash, source_date, captured_at, claimed_at,
                attempt, state, provider_label, prompt_version)
            VALUES (1, 1, 1, 'Richiesta sintetica', '', 'fixture', '2026-12-24',
                    '2026-12-24T11:00:00+00:00', '2026-12-24T11:00:00+00:00',
                    1, 'classified', 'mock', '1')
        """)
        db.execute("""
            INSERT INTO task_source (task_id, source_item_id, revision_id,
                relation_kind, linked_at)
            VALUES (1, 1, 1, 'accepted', '2026-12-24T11:00:00+00:00')
        """)
    task_id = 1
    app = create_app(settings)
    command.upgrade(migration_config, "head")
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT COUNT(*) FROM source_item").fetchone()[0] > 0
        assert db.execute("SELECT COUNT(*) FROM task_source").fetchone()[0] > 0
    async with app.router.lifespan_context(app), client_for(app) as client:
        task = (await client.get(f"/api/tasks/{task_id}")).json()
        assert task["title"] == "Attività preesistente"
        assert task["actual_minutes"] is None
        assert task["sources"][0]["reference"] == "Email sintetica"
