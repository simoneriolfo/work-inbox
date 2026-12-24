from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import model_validator
from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.orm import selectinload

from app.api.dependencies import AppZone, Db, LocalWrite
from app.api.schemas import (
    DashboardView,
    Id,
    Input,
    NoteAdd,
    NoteImport,
    TaskChoice,
    TaskCreate,
    TaskDetail,
    TaskPage,
    TaskPatch,
    TaskSourceView,
    TaskView,
    Transition,
)
from app.db.inbox import SourceItem, TaskSource
from app.db.models import Label, Task, TaskEvent, task_dependency
from app.domain.tasks import (
    OPEN_STATUSES,
    STATUS_LABELS,
    TRANSITIONS,
    Priority,
    TaskStatus,
)
from app.inbox.source import native_github_link
from app.services.planning import follow_ups
from app.services.task_register import (
    apply_fields,
    begin_write,
    create_task,
    editable_task,
    find_task,
    log_event,
    touch_task,
)

router = APIRouter(prefix="/api")

ACTIVE_TASK = Task.deleted_at.is_(None)
LIST_OPTIONS = (selectinload(Task.project), selectinload(Task.labels))


def view_fields(task: Task) -> dict:
    fields = {
        name: getattr(task, name)
        for name in TaskView.model_fields
        if name not in ("due_at", "planned_at", "follow_up_at")
    }
    for name in ("due_at", "planned_at", "follow_up_at"):
        value = getattr(task, name)
        fields[name] = (
            {"kind": "date" if len(value) == 10 else "datetime", "value": value}
            if value is not None
            else None
        )
    return fields


def detail(task: Task) -> TaskDetail:
    return TaskDetail(
        **view_fields(task),
        description=task.description,
        requester=task.requester,
        assignee=task.assignee,
        estimated_minutes=task.estimated_minutes,
        actual_minutes=task.actual_minutes,
        created_at=task.created_at,
        completed_at=task.completed_at,
        dependencies=task.dependencies,
        events=task.events,
        transitions=TRANSITIONS[TaskStatus(task.status)],
        sources=[
            TaskSourceView(
                kind=link.item.kind,
                native_url=native_github_link(
                    link.item.account_key, link.item.reference
                ),
                reference=link.item.reference,
                subject=link.revision.subject,
                revision=link.revision.revision,
                relation=link.relation_kind,
            )
            for link in task.source_links
        ],
    )


def commit_detail(db: Db, task: Task) -> TaskDetail:
    db.flush()
    view = detail(task)
    db.commit()
    return view


class TaskQuery(Input):
    q: str = Query(default="", max_length=160)
    status: TaskStatus | None = None
    priority: Priority | None = None
    project_id: int | None = Query(default=None, ge=0)
    label_id: Id | None = None
    due_from: date | None = None
    due_to: date | None = None
    planned_day: date | None = None
    source: Literal["manual", "email", "github", "teams"] | None = None
    sort: Literal["updated", "due", "priority", "follow_up"] = "updated"
    limit: int = Query(default=30, ge=1, le=100)
    offset: int = Query(default=0, ge=0, le=1000000)

    @model_validator(mode="after")
    def check_due_range(self):
        if self.due_from and self.due_to and self.due_from > self.due_to:
            raise ValueError("Intervallo di date non valido")
        return self


def date_order(field, zone: AppZone):
    return (
        func.local_day(field, zone.key).asc().nulls_last(),
        (func.length(field) > 10).asc(),
        field.asc(),
        Task.id.asc(),
    )


@router.get("/config")
def public_config(zone: AppZone) -> dict[str, str]:
    return {"timezone": zone.key}


@router.get("/tasks", response_model=TaskPage)
def tasks(filters: Annotated[TaskQuery, Query()], db: Db, zone: AppZone):
    criteria = [ACTIVE_TASK]
    if needle := filters.q.strip().casefold():

        def contains(column):
            return func.casefold(func.coalesce(column, "")).contains(
                needle, autoescape=True
            )

        criteria.append(
            or_(
                contains(Task.title),
                contains(Task.description),
                contains(Task.requester),
                contains(Task.waiting_for),
                Task.source_links.any(
                    TaskSource.item.has(contains(SourceItem.reference))
                ),
                Task.events.any(contains(TaskEvent.note)),
            )
        )
    if filters.status is not None:
        criteria.append(Task.status == filters.status)
    if filters.priority is not None:
        criteria.append(Task.priority == filters.priority)
    if filters.project_id is not None:
        criteria.append(Task.project_id == (filters.project_id or None))
    if filters.label_id is not None:
        criteria.append(Task.labels.any(Label.id == filters.label_id))
    if filters.source is not None:
        from_source = Task.source_links.any(
            TaskSource.item.has(SourceItem.kind == filters.source)
        )
        criteria.append(
            or_(
                from_source,
                ~Task.source_links.any(TaskSource.relation_kind == "accepted"),
            )
            if filters.source == "manual"
            else from_source
        )
    due_day = func.local_day(Task.due_at, zone.key)
    if filters.due_from:
        criteria.append(due_day >= filters.due_from.isoformat())
    if filters.due_to:
        criteria.append(due_day <= filters.due_to.isoformat())

    if filters.planned_day:
        criteria.append(
            func.local_day(Task.planned_at, zone.key) == filters.planned_day.isoformat()
        )

    due_order = date_order(Task.due_at, zone)
    order = {
        "updated": (Task.updated_at.desc(), Task.id.desc()),
        "due": due_order,
        "priority": (Task.priority.asc(), *due_order),
        "follow_up": date_order(Task.follow_up_at, zone),
    }[filters.sort]

    db.execute(text("BEGIN"))
    total = db.scalar(select(func.count()).select_from(Task).where(*criteria))
    rows = db.scalars(
        select(Task)
        .where(*criteria)
        .options(*LIST_OPTIONS)
        .order_by(*order)
        .limit(filters.limit)
        .offset(filters.offset)
    )
    return TaskPage(total=total, items=[TaskView(**view_fields(row)) for row in rows])


@router.get("/tasks/choices", response_model=list[TaskChoice])
def task_choices(db: Db):
    return list(
        db.scalars(select(Task).where(ACTIVE_TASK).order_by(Task.title, Task.id))
    )


@router.get("/tasks/{task_id}", response_model=TaskDetail)
def task_detail(task_id: Id, db: Db):
    db.execute(text("BEGIN"))
    return detail(find_task(db, task_id))


@router.post(
    "/tasks", response_model=TaskDetail, status_code=201, dependencies=LocalWrite
)
def add_task(fields: TaskCreate, db: Db, zone: AppZone):
    begin_write(db)
    task = create_task(db, fields, zone)
    return commit_detail(db, task)


@router.post(
    "/notes", response_model=TaskDetail, status_code=201, dependencies=LocalWrite
)
def import_note(fields: NoteImport, db: Db, zone: AppZone):
    begin_write(db)
    task = create_task(db, TaskCreate(**fields.model_dump(exclude={"note"})), zone)
    log_event(db, task, "note", "Nota manuale importata", fields.note)
    return commit_detail(db, task)


@router.patch("/tasks/{task_id}", response_model=TaskDetail, dependencies=LocalWrite)
def edit_task(task_id: Id, fields: TaskPatch, db: Db, zone: AppZone):
    task = editable_task(db, task_id, fields.version)
    apply_fields(db, task, fields, zone)
    touch_task(task)
    log_event(db, task, "updated", "Dati dell’attività aggiornati")
    return commit_detail(db, task)


@router.post(
    "/tasks/{task_id}/notes", response_model=TaskDetail, dependencies=LocalWrite
)
def add_note(task_id: Id, fields: NoteAdd, db: Db):
    task = editable_task(db, task_id, fields.version)
    touch_task(task)
    log_event(db, task, "note", "Nota aggiunta", fields.note)
    return commit_detail(db, task)


@router.post(
    "/tasks/{task_id}/transition", response_model=TaskDetail, dependencies=LocalWrite
)
def transition(task_id: Id, fields: Transition, db: Db):
    task = editable_task(db, task_id, fields.version)
    previous = TaskStatus(task.status)
    target = fields.status
    if target not in TRANSITIONS[previous]:
        raise HTTPException(409, detail="invalid_transition")
    if target == TaskStatus.WAITING and not fields.blocked_reason:
        raise HTTPException(422, detail="waiting_reason_required")
    if target in (TaskStatus.IN_PROGRESS, TaskStatus.DONE) and any(
        dependency.status != TaskStatus.DONE for dependency in task.dependencies
    ):
        raise HTTPException(409, detail="dependency_pending")

    task.status = target
    touch_task(task)
    task.completed_at = task.updated_at if target == TaskStatus.DONE else None
    task.blocked_reason = (
        fields.blocked_reason if target == TaskStatus.WAITING else None
    )
    log_event(
        db,
        task,
        "transition",
        f"{STATUS_LABELS[previous]} → {STATUS_LABELS[target]}",
        task.blocked_reason,
    )
    return commit_detail(db, task)


@router.delete("/tasks/{task_id}", status_code=204, dependencies=LocalWrite)
def delete_task(task_id: Id, version: Id, db: Db):
    task = editable_task(db, task_id, version)
    dependants = (
        select(task_dependency.c.task_id)
        .join(Task, Task.id == task_dependency.c.task_id)
        .where(task_dependency.c.depends_on_id == task_id, ACTIVE_TASK)
        .limit(1)
    )
    if db.scalar(dependants) is not None:
        raise HTTPException(409, detail="task_in_use")
    touch_task(task)
    task.deleted_at = task.updated_at
    task.labels = []
    task.dependencies = []
    log_event(db, task, "deleted", "Attività rimossa dal registro")
    db.commit()
    return Response(status_code=204)


@router.get("/dashboard", response_model=DashboardView)
def dashboard(db: Db, zone: AppZone):
    db.execute(text("BEGIN"))
    return dashboard_snapshot(db, zone, datetime.now(zone))


def dashboard_snapshot(db, zone, now):
    today = now.astimezone(zone).date()
    today_iso = today.isoformat()
    status_counts = dict(
        db.execute(
            select(Task.status, func.count()).where(ACTIVE_TASK).group_by(Task.status)
        ).all()
    )
    due_day = func.local_day(Task.due_at, zone.key)
    open_tasks = (ACTIVE_TASK, Task.status.in_(OPEN_STATUSES))
    overdue = or_(
        due_day < today_iso,
        and_(
            func.length(Task.due_at) > 10,
            Task.due_at < now.astimezone(UTC).isoformat(timespec="microseconds"),
        ),
    )
    due_today = due_day == today_iso
    scheduled = func.local_day(Task.planned_at, zone.key) == today_iso
    counts = db.execute(
        select(func.count(case((overdue, 1))), func.count(case((due_today, 1)))).where(
            *open_tasks
        )
    ).one()
    focus = db.scalars(
        select(Task)
        .options(*LIST_OPTIONS)
        .where(
            *open_tasks,
            or_(overdue, due_today, scheduled, Task.priority.in_(["P0", "P1"])),
        )
        .order_by(Task.priority, *date_order(Task.due_at, zone))
        .limit(8)
    )
    waiting = db.scalars(
        select(Task)
        .options(*LIST_OPTIONS)
        .where(
            ACTIVE_TASK,
            Task.status == TaskStatus.WAITING,
        )
        .order_by(*date_order(Task.follow_up_at, zone))
        .limit(5)
    )
    return DashboardView(
        timezone=zone.key,
        today=today,
        counts={status: status_counts.get(status, 0) for status in TaskStatus},
        overdue=counts[0],
        due_today=counts[1],
        focus=[TaskView(**view_fields(task)) for task in focus],
        waiting=[TaskView(**view_fields(task)) for task in waiting],
        follow_ups=[
            TaskView(**view_fields(task))
            for task in follow_ups(db, now.astimezone(zone))
        ],
    )
