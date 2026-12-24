from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import TaskCreate, TaskPatch
from app.db.models import Label, Project, Task, TaskEvent, task_dependency
from app.domain.dates import as_storage, now_utc
from app.domain.tasks import TaskStatus

TEMPORAL_FIELDS = ("due_at", "planned_at", "follow_up_at")


def find_task(db: Session, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.deleted_at is not None:
        raise HTTPException(404, detail="task_not_found")
    return task


def begin_write(db: Session) -> None:
    # Acquire the SQLite write lock before reading versions or dependency edges.
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")


def editable_task(db: Session, task_id: int, version: int) -> Task:
    begin_write(db)
    task = find_task(db, task_id)
    if task.version != version:
        raise HTTPException(409, detail="version_conflict")
    return task


def log_event(
    db: Session,
    task: Task,
    event_type: str,
    summary: str,
    note: str | None = None,
) -> None:
    db.add(
        TaskEvent(
            task_id=task.id,
            event_type=event_type,
            change_summary=summary,
            note=note,
            actor="local_user",
            timestamp=task.updated_at,
        )
    )


def touch_task(task: Task) -> None:
    task.version += 1
    task.updated_at = now_utc()


def set_task_dependencies(db: Session, task: Task, ids: list[int]) -> None:
    candidates = list(
        db.scalars(select(Task).where(Task.id.in_(ids), Task.deleted_at.is_(None)))
    )
    if len(candidates) != len(ids):
        raise HTTPException(422, detail="invalid_dependency")

    reachable = select(Task.id.label("id")).where(Task.id.in_(ids)).cte(recursive=True)
    reachable = reachable.union(
        select(task_dependency.c.depends_on_id).join(
            reachable, task_dependency.c.task_id == reachable.c.id
        )
    )
    if db.scalar(select(reachable.c.id).where(reachable.c.id == task.id)) is not None:
        raise HTTPException(409, detail="dependency_cycle")

    task.dependencies = candidates


def apply_fields(
    db: Session,
    task: Task,
    fields: TaskCreate | TaskPatch,
    zone: ZoneInfo,
) -> None:
    changes = fields.model_dump(exclude_unset=True, exclude={"version"})
    if "project_id" in changes:
        project_id = changes["project_id"]
        if project_id is not None and project_id != task.project_id:
            project = db.get(Project, project_id)
            if project is None or project.archived_at is not None:
                raise HTTPException(422, detail="invalid_project")
        task.project_id = changes.pop("project_id")

    if "label_ids" in changes:
        ids = changes.pop("label_ids")
        labels = list(db.scalars(select(Label).where(Label.id.in_(ids))))
        if len(labels) != len(ids):
            raise HTTPException(422, detail="invalid_label")
        task.labels = labels
    if "dependency_ids" in changes:
        set_task_dependencies(db, task, changes.pop("dependency_ids"))

    for name in TEMPORAL_FIELDS:
        if name in changes and (value := changes[name]) is not None:
            parse = (
                date.fromisoformat
                if value["kind"] == "date"
                else datetime.fromisoformat
            )
            try:
                changes[name] = as_storage(parse(value["value"]), zone)
            except (ValueError, OverflowError) as error:
                raise HTTPException(422, detail="invalid_local_time") from error

    for name, value in changes.items():
        setattr(task, name, value)
    if task.status == TaskStatus.WAITING and not task.blocked_reason:
        raise HTTPException(422, detail="waiting_reason_required")


def create_task(db: Session, fields: TaskCreate, zone: ZoneInfo) -> Task:
    # The caller owns the write transaction, including any associated source.
    timestamp = now_utc()
    task = Task(
        title=fields.title,
        status=TaskStatus.TODO,
        priority=fields.priority,
        version=1,
        created_at=timestamp,
        updated_at=timestamp,
    )
    db.add(task)
    db.flush()
    apply_fields(db, task, fields, zone)
    log_event(db, task, "created", "Attività creata")
    return task
