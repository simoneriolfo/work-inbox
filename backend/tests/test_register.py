from contextlib import asynccontextmanager

import anyio
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app

pytestmark = pytest.mark.anyio
LOCAL_WRITE = {"X-Work-Inbox": "1", "Origin": "http://127.0.0.1:4200"}


@asynccontextmanager
async def registry(settings, *, headers=LOCAL_WRITE):
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:4200",
            headers=headers,
        ) as client,
    ):
        yield client


async def checked(client, method, path, status=200, **kwargs):
    response = await client.request(method, f"/api/{path}", **kwargs)
    assert response.status_code == status, response.text
    return response.json() if status != 204 else None


async def change_status(client, task, status, **fields):
    return await checked(
        client,
        "POST",
        f"tasks/{task['id']}/transition",
        json={"status": status, "version": task["version"], **fields},
    )


async def test_manual_workflow_survives_restart(settings, migrated_database):
    async with registry(settings) as client:
        dashboard = await checked(client, "GET", "dashboard")
        assert dashboard["timezone"] == "Europe/Rome"
        assert set(dashboard["counts"].values()) == {0}
        assert dashboard["focus"] == dashboard["waiting"] == []
        assert await checked(client, "GET", "tasks") == {"items": [], "total": 0}
        project = await checked(
            client, "POST", "projects", 201, json={"name": "Progetto sintetico"}
        )
        label = await checked(client, "POST", "labels", 201, json={"name": "Verifica"})
        task = await checked(
            client,
            "POST",
            "notes",
            201,
            json={
                "title": "Verifica della mappa fittizia",
                "note": "Materiale inventato",
                "project_id": project["id"],
                "priority": "P1",
            },
        )
        path = f"tasks/{task['id']}"
        assert task["status"] == "todo"
        assert task["events"][0]["note"] == "Materiale inventato"
        task = await checked(
            client,
            "PATCH",
            path,
            json={
                "version": task["version"],
                "due_at": {"kind": "date", "value": "2026-12-28"},
                "planned_at": {"kind": "datetime", "value": "2026-12-27T09:00"},
                "follow_up_at": {"kind": "date", "value": "2026-12-27"},
                "label_ids": [label["id"]],
                "waiting_for": "Persona fittizia",
            },
        )
        assert task["planned_at"]["value"] == "2026-12-27T08:00:00.000000+00:00"
        task = await change_status(client, task, "in_progress")
        await checked(
            client,
            "POST",
            path + "/transition",
            422,
            json={
                "status": "waiting",
                "version": task["version"],
            },
        )
        task = await change_status(
            client, task, "waiting", blocked_reason="Attendo un esempio"
        )
        result = await checked(
            client,
            "GET",
            "tasks",
            params={
                "q": "MAPPA",
                "project_id": project["id"],
                "label_id": label["id"],
                "status": "waiting",
                "due_from": "2026-12-27",
                "due_to": "2026-12-29",
                "priority": "P1",
                "source": "manual",
                "sort": "follow_up",
            },
        )
        assert result["total"] == 1
        assert result["items"][0]["id"] == task["id"]
        assert (await checked(client, "GET", "dashboard"))["counts"]["waiting"] == 1
        task = await change_status(client, task, "done")
        assert task["completed_at"]
        task = await change_status(client, task, "todo")
        assert task["completed_at"] is None
        task = await checked(
            client,
            "POST",
            path + "/notes",
            json={
                "version": task["version"],
                "note": "Riaperta dopo una prova simulata",
            },
        )

    async with registry(settings) as restarted:
        assert await checked(restarted, "GET", path) == task
        assert task["version"] == 7
        assert task["due_at"] == {"kind": "date", "value": "2026-12-28"}
        assert len(task["events"]) == 8
        assert (await checked(restarted, "GET", "tasks", params={"q": "SIMULATA"}))[
            "total"
        ] == 1


async def test_constraints_and_rollback(settings, migrated_database):
    async with registry(settings) as client:
        a = await checked(client, "POST", "tasks", 201, json={"title": "Esempio alfa"})
        b = await checked(
            client,
            "POST",
            "tasks",
            201,
            json={
                "title": "Esempio beta",
                "dependency_ids": [a["id"]],
            },
        )
        assert (
            await checked(
                client,
                "PATCH",
                f"tasks/{a['id']}",
                409,
                json={
                    "version": a["version"],
                    "dependency_ids": [b["id"]],
                    "title": "Non salvato",
                },
            )
        )["detail"] == "dependency_cycle"
        assert (await checked(client, "GET", f"tasks/{a['id']}")) == a
        await checked(
            client,
            "PATCH",
            f"tasks/{a['id']}",
            409,
            json={
                "version": a["version"],
                "dependency_ids": [a["id"]],
            },
        )
        assert (
            await checked(
                client,
                "POST",
                f"tasks/{b['id']}/transition",
                409,
                json={
                    "status": "in_progress",
                    "version": b["version"],
                },
            )
        )["detail"] == "dependency_pending"
        await checked(
            client, "DELETE", f"tasks/{a['id']}", 409, params={"version": a["version"]}
        )
        a = await change_status(client, a, "in_progress")
        a = await change_status(client, a, "done")
        b = await change_status(client, b, "in_progress")
        await checked(
            client,
            "PATCH",
            f"tasks/{b['id']}",
            409,
            json={
                "version": b["version"] - 1,
                "title": "Versione vecchia",
            },
        )
        await checked(
            client, "DELETE", f"tasks/{b['id']}", 204, params={"version": b["version"]}
        )
        await checked(client, "GET", f"tasks/{b['id']}", 404)

        await checked(client, "POST", "tasks", 422, json={"title": "  "})
        await checked(
            client,
            "GET",
            "tasks",
            422,
            params={
                "due_from": "2026-12-30",
                "due_to": "2026-12-29",
            },
        )
        for local in ("2026-03-29T02:30", "2026-10-25T02:30"):
            failure = await checked(
                client,
                "POST",
                "tasks",
                422,
                json={
                    "title": "Ora locale fittizia",
                    "due_at": {"kind": "datetime", "value": local},
                },
            )
            assert failure["detail"] == "invalid_local_time"
        assert (await checked(client, "GET", "tasks"))["total"] == 1


async def test_project_labels_and_zoned_filters(settings, migrated_database):
    async with registry(settings) as client:
        project = await checked(
            client, "POST", "projects", 201, json={"name": "Progetto prova"}
        )
        label = await checked(client, "POST", "labels", 201, json={"name": "Fittizia"})
        task = await checked(
            client,
            "POST",
            "tasks",
            201,
            json={
                "title": "È un esempio",
                "project_id": project["id"],
                "label_ids": [label["id"]],
                "due_at": {"kind": "datetime", "value": "2026-12-27T00:30+01:00"},
            },
        )
        assert task["due_at"]["value"].startswith("2026-12-26T23:30")
        assert (
            await checked(
                client,
                "GET",
                "tasks",
                params={
                    "due_from": "2026-12-27",
                    "due_to": "2026-12-27",
                    "q": "è",
                },
            )
        )["total"] == 1
        await checked(client, "DELETE", f"labels/{label['id']}", 409)
        updated = await checked(
            client,
            "PATCH",
            f"projects/{project['id']}",
            json={
                "name": "Progetto prova",
                "archived": True,
            },
        )
        assert updated["archived_at"]
        assert (await checked(client, "GET", f"tasks/{task['id']}"))["project"][
            "archived_at"
        ]
        await checked(
            client,
            "POST",
            "tasks",
            422,
            json={
                "title": "Esempio",
                "project_id": project["id"],
            },
        )
        revised = await checked(
            client,
            "PATCH",
            f"tasks/{task['id']}",
            json={
                "version": task["version"],
                "label_ids": [],
            },
        )
        assert revised["labels"] == []
        await checked(client, "DELETE", f"labels/{label['id']}", 204)


async def test_local_mutations_and_private_response(settings, migrated_database):
    async with registry(settings, headers={}) as client:
        await checked(client, "POST", "tasks", 403, json={"title": "Prova"})
        await checked(
            client,
            "POST",
            "tasks",
            403,
            headers={
                "X-Work-Inbox": "1",
                "Origin": "http://127.0.0.1:9999",
            },
            json={"title": "Prova"},
        )
        await checked(client, "POST", "tasks", 415, headers=LOCAL_WRITE, content="{}")
        response = await client.get("/api/tasks")
        assert response.headers["cache-control"] == "no-store"
        assert "access-control-allow-origin" not in response.headers
        assert response.json() == {"items": [], "total": 0}


async def test_concurrent_edits_keep_one_version(settings, migrated_database):
    async with registry(settings) as client:
        task = await checked(client, "POST", "tasks", 201, json={"title": "Esempio"})
        results = []

        async def change(title):
            response = await client.patch(
                f"/api/tasks/{task['id']}",
                json={
                    "version": task["version"],
                    "title": title,
                },
            )
            results.append(response.status_code)

        async with anyio.create_task_group() as group:
            group.start_soon(change, "Esempio uno")
            group.start_soon(change, "Esempio due")

        assert sorted(results) == [200, 409]
        updated = await checked(client, "GET", f"tasks/{task['id']}")
        assert updated["version"] == 2
        assert len(updated["events"]) == 2
