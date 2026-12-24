from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.engine import create_sqlite_engine
from app.db.github import GithubSync
from app.db.inbox import InboxProposal
from app.github.adapter import API_HOST, GithubError, RestReader, Scope, entries
from app.github.fake import DEMO_REPO, FakeReader
from app.github.sync import sync_repository
from app.inbox.source import github_keys, native_github_link
from app.main import create_app

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
ZONE = ZoneInfo("Europe/Rome")
HEADERS = {"X-Work-Inbox": "1", "Origin": "http://127.0.0.1:4200"}


@pytest.mark.anyio
async def test_simulation_link_review_closure_and_errors(settings, migrated_database):
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:4200",
            headers=HEADERS,
        ) as client,
    ):
        sync = "/api/sources/github/simulate"
        assert (await client.get("/api/sources/github")).json()["rows"] == []
        email = await client.post("/api/inbox/simulate", json={"preset": "demo"})
        assert email.status_code == 200
        first = await client.post(sync, json={})
        assert first.status_code == 200, first.text
        assert first.json()["scanned"] == first.json()["proposals"] == 2
        replay = await client.post(sync, json={})
        assert replay.json()["proposals"] == 0
        rows = (await client.get("/api/inbox", params={"source": "github"})).json()[
            "items"
        ]
        issue = next(row for row in rows if "atlas#123" in row["source"]["reference"])
        assert any(
            hint["match"] == "similar" and "mappa campione" in hint["title"]
            for hint in issue["suggestions"]
        )
        accepted = await client.post(
            f"/api/inbox/{issue['id']}/accept",
            json={"title": "Verifica raster sintetica"},
        )
        assert accepted.status_code == 201
        task = f"/api/tasks/{accepted.json()['task_id']}"
        closed = await client.post(sync, json={"scenario": "closed"})
        assert closed.json()["proposals"] == 1
        rows = (await client.get("/api/inbox", params={"source": "github"})).json()[
            "items"
        ]
        closure = next(
            row
            for row in rows
            if row["proposal"]["title"].startswith("Valutare chiusura")
        )
        assert closure["proposal"]["action_kind"] == "update_task"
        assert any(
            hint["match"] == "reference" and hint["kind"] == "task"
            for hint in closure["suggestions"]
        )
        assert (
            await client.post(
                f"/api/inbox/{closure['id']}/accept",
                json={"title": "Duplice"},
            )
        ).status_code == 409
        assert (await client.get(task)).json()["status"] == "todo"
        last = closed.json()["last_success"]
        assert (await client.post(sync, json={"scenario": "access"})).status_code == 503
        state = (await client.get("/api/sources/github")).json()["rows"][0]
        assert (
            state["error"] == "github_access_denied" and state["last_success"] == last
        )
        assert (await client.post(sync, json={"scenario": "quota"})).status_code == 429
        state = (await client.get("/api/sources/github")).json()["rows"][0]
        assert state["retry_at"] and state["last_success"] == last
        assert (await client.post(sync, json={})).status_code == 429
        assert (
            await client.post(sync, json={"criterion": "assigned"})
        ).status_code == 429


def test_native_links_and_filters_with_fake_transport(settings, migrated_database):
    class ContractReader(FakeReader):
        def get(self, path, params):
            assert path.startswith(f"/repos/{DEMO_REPO}/issues")
            status, headers, rows = super().get(path, params)
            if headers:
                headers["link"] = (
                    f'<https://{API_HOST}/repositories/123/issues?page=2>; rel="next"'
                )
            if params["page"] == 1 and not path.endswith("/comments"):
                old = dict(
                    rows[0],
                    number=998,
                    updated_at=(NOW - timedelta(days=8)).isoformat(),
                )
                rows.insert(0, old)
            return status, headers, rows

    fake = ContractReader(NOW, None, "normal")
    scope = Scope(DEMO_REPO, "assigned", "collaudatore")
    result = list(entries(fake, scope, NOW - timedelta(days=7), NOW))
    assert [entry.issue.number for entry in result] == [123]
    assert "Nota sintetica" in result[0].discussion
    assert (
        len(
            list(
                entries(
                    fake,
                    Scope(DEMO_REPO, "mentioned", "collaudatore"),
                    NOW - timedelta(days=7),
                    NOW,
                )
            )
        )
        == 2
    )
    engine = create_sqlite_engine(settings.database_path)
    try:
        assert (
            sync_repository(engine, ZONE, scope, reader=fake, now=NOW)["proposals"] == 1
        )
        with Session(engine) as db:
            item = db.scalars(select(InboxProposal)).one().revision.item
            url = native_github_link(item.account_key, item.reference)
            assert url == f"https://github.com/{DEMO_REPO}/issues/123"
            assert github_keys(url) == {f"github:{DEMO_REPO}#123"}
            row = db.scalars(select(GithubSync)).one()
            assert row.cursor == NOW.isoformat()
    finally:
        engine.dispose()


def test_http_uses_get_and_rejects_redirect(monkeypatch):
    commands = []

    class Response:
        status = 302

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def getheaders(self):
            return [("Location", "https://example.invalid/elsewhere")]

    class Connection:
        def __init__(self, host, *, timeout, context):
            assert host == API_HOST and timeout == 10 and context.check_hostname

        def request(self, method, path, headers):
            commands.append((method, path))
            assert headers["Authorization"] == "Bearer token-sintetico"

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr("app.github.adapter.http.client.HTTPSConnection", Connection)
    with pytest.raises(GithubError, match="github_unavailable"):
        list(
            entries(
                RestReader("token-sintetico"),
                Scope(DEMO_REPO),
                NOW - timedelta(days=7),
                NOW,
            )
        )
    assert len(commands) == 1 and commands[0][0] == "GET"
