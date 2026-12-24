from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import mvp, planning
from app.db.models import Task, TaskEvent
from app.main import create_app
from app.services import task_register
from app.services.planning import report

ZONE = ZoneInfo("Europe/Rome")
DAY = "2026-12-24"
NOW = datetime(2026, 12, 24, 11, 0, tzinfo=UTC)
HEADERS = {"X-Work-Inbox": "1", "Origin": "http://127.0.0.1:4200"}


@pytest.mark.anyio
async def test_week_and_followups_from_persisted_tasks(
    settings, migrated_database, monkeypatch
):
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    monkeypatch.setattr(planning, "datetime", FixedClock)
    monkeypatch.setattr(mvp, "datetime", FixedClock)
    monkeypatch.setattr(task_register, "now_utc", lambda: NOW.isoformat())
    request_date = {"kind": "date", "value": DAY}
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url=HEADERS["Origin"],
            headers=HEADERS,
        ) as client,
    ):

        async def create(title, **fields):
            response = await client.post("/api/tasks", json={"title": title, **fields})
            assert response.status_code == 201, response.text
            return response.json()

        async def transition(task, status, **fields):
            response = await client.post(
                f"/api/tasks/{task['id']}/transition",
                json={"version": task["version"], "status": status, **fields},
            )
            assert response.status_code == 200, response.text
            return response.json()

        project = (
            await client.post("/api/projects", json={"name": "Atlante demo"})
        ).json()
        urgent = await create(
            "Verificare il raster demo",
            priority="P0",
            estimated_minutes=40,
            due_at=request_date,
            project_id=project["id"],
        )
        completed = await create(
            "Rilevare il tempo",
            planned_at=request_date,
            estimated_minutes=20,
            actual_minutes=35,
            project_id=project["id"],
        )
        completed = await transition(await transition(completed, "in_progress"), "done")
        missing = await create("Attività senza tempi", planned_at=request_date)
        await transition(await transition(missing, "in_progress"), "done")
        waiting = await create(
            "Risposta tecnica",
            follow_up_at=request_date,
            waiting_for="Ada Demo",
            project_id=project["id"],
        )
        waiting = await transition(
            waiting, "waiting", blocked_reason="Serve una conferma"
        )
        later = await create(
            "Ricontatto pomeridiano",
            follow_up_at={"kind": "datetime", "value": DAY + "T18:00"},
        )
        await transition(later, "waiting", blocked_reason="Aspetto il risultato")
        blocked = await create(
            "Prerequisito aperto", estimated_minutes=15, dependency_ids=[waiting["id"]]
        )
        await client.post("/api/sources/teams/simulate", json={})
        weekly = (await client.get("/api/reports/weekly")).json()
        assert weekly["week_start"] == "2026-12-21"
        assert weekly["totals"] == {"new": 6, "completed": 2, "blocked": 2, "open": 4}
        assert weekly["workload"] == {
            "estimated_minutes": 20,
            "actual_minutes": 35,
            "missing_estimates": 1,
            "missing_actual": 1,
        }
        assert (
            weekly["days"][3]["day"] == DAY
            and weekly["days"][3]["actual_minutes"] == 35
        )
        assert weekly["priority"][0]["reasons"] == ["due_today", "P0"]
        assert [row["task_id"] for row in weekly["blocks"]] == [urgent["id"]]
        assert weekly["sources"][-1]["state"] == "unavailable"
        assert any("Completata" in item["summary"] for item in weekly["history"])
        assert (await client.get("/api/reports/weekly")).json() == weekly
        filtered = (
            await client.get(
                "/api/reports/weekly",
                params={"project_id": project["id"], "capacity": 30},
            )
        ).json()
        assert filtered["totals"]["new"] == 3 and filtered["blocks"] == []

        assert (await client.get(f"/api/tasks/{urgent['id']}")).json()[
            "planned_at"
        ] is None
        confirmation = {"version": urgent["version"], "planned_at": request_date}
        response = await client.patch(f"/api/tasks/{urgent['id']}", json=confirmation)
        assert response.status_code == 200
        assert (
            await client.patch(f"/api/tasks/{urgent['id']}", json=confirmation)
        ).status_code == 409
        found = (await client.get("/api/tasks", params={"planned_day": DAY})).json()
        assert {task["id"] for task in found["items"]} == {
            urgent["id"],
            completed["id"],
            missing["id"],
        }
        assert (await client.get("/api/tasks", params={"q": "ada DEMO"})).json()[
            "total"
        ] == 1
        assert (await client.get(f"/api/tasks/{blocked['id']}")).json()[
            "status"
        ] == "todo"

        for _ in range(2):
            dashboard = (await client.get("/api/briefings/today")).json()["current"]
            assert [task["id"] for task in dashboard["follow_ups"]] == [waiting["id"]]
        await transition(waiting, "in_progress")
        dashboard = (await client.get("/api/briefings/today")).json()["current"]
        assert dashboard["follow_ups"] == []
        assert (await client.get(f"/api/tasks/{completed['id']}")).json()[
            "actual_minutes"
        ] == 35


def test_historical_counts_across_dst_and_reopen(settings, migrated_database):
    from app.db.engine import create_sqlite_engine

    engine = create_sqlite_engine(settings.database_path)
    try:
        # The local week ends Monday 00:00 CEST, Sunday 22:00 UTC.
        with Session(engine) as db:
            task = Task(
                title="Raster di prova",
                status="todo",
                priority="P2",
                version=3,
                created_at="2026-03-23T09:00:00+00:00",
                updated_at="2026-03-29T22:00:00+00:00",
                actual_minutes=0,
            )
            db.add(task)
            db.flush()
            for summary, stamp in [
                ("In corso → Completata", "2026-03-29T21:59:59+00:00"),
                ("Completata → Da fare", "2026-03-29T22:00:00+00:00"),
            ]:
                db.add(
                    TaskEvent(
                        task_id=task.id,
                        event_type="transition",
                        actor="local_user",
                        change_summary=summary,
                        timestamp=stamp,
                    )
                )
            db.commit()
        with Session(engine) as db:
            now = datetime(2026, 3, 30, 12, tzinfo=ZONE)
            week = report(db, now, date(2026, 3, 23), 480, None)
            assert week.totals.model_dump() == {
                "new": 1,
                "completed": 1,
                "blocked": 0,
                "open": 0,
            }
            assert (
                week.workload.actual_minutes == 0 and week.workload.missing_actual == 0
            )
            assert len(week.history) == 1
            assert db.scalars(select(Task)).one().status == "todo"
    finally:
        engine.dispose()
