from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.db.github import GithubSync
from app.db.imap import RealImapSync
from app.db.models import Task, TaskEvent
from app.domain.dates import local_day
from app.domain.tasks import OPEN_STATUSES, STATUS_LABELS, Priority, TaskStatus

ONE_DAY = timedelta(days=1)
STATUS_BY_LABEL = {label: status for status, label in STATUS_LABELS.items()}


class PlannedTask(BaseModel):
    id: int
    title: str
    status: TaskStatus
    priority: Priority
    estimated_minutes: int | None
    actual_minutes: int | None
    visible: bool


class Workload(BaseModel):
    estimated_minutes: int = 0
    missing_estimates: int = 0
    actual_minutes: int = 0
    missing_actual: int = 0


class DayLoad(Workload):
    day: date
    tasks: list[PlannedTask] = []


class Counts(BaseModel):
    new: int = 0
    completed: int = 0
    blocked: int = 0
    open: int = 0


class ProjectCounts(Counts):
    id: int | None
    name: str


class Activity(BaseModel):
    task_id: int
    title: str
    timestamp: str
    summary: str
    visible: bool


class PriorityHint(BaseModel):
    task_id: int
    title: str
    reasons: list[str]
    due_at: str | None


class Block(BaseModel):
    task_id: int
    title: str
    version: int
    day: date
    minutes: int


class Coverage(BaseModel):
    source: str
    state: Literal["never", "stale", "recent", "error", "running", "unavailable"]
    last_success: str | None = None
    older_than_window: bool = False


class WeeklyReport(BaseModel):
    timezone: str
    week_start: date
    days: list[DayLoad]
    totals: Counts
    workload: Workload
    projects: list[ProjectCounts]
    history: list[Activity]
    history_total: int
    priority: list[PriorityHint]
    blocks: list[Block]
    sources: list[Coverage]


def due(value: str, now: datetime) -> bool:
    return (
        date.fromisoformat(value) <= now.date()
        if len(value) == 10
        else datetime.fromisoformat(value) <= now
    )


def follow_ups(db: Session, now: datetime) -> list[Task]:
    today = now.date().isoformat()
    end = now.astimezone(UTC).isoformat(timespec="microseconds")
    rows = db.scalars(
        select(Task)
        .options(selectinload(Task.project), selectinload(Task.labels))
        .where(
            Task.deleted_at.is_(None),
            Task.status == TaskStatus.WAITING,
            or_(Task.follow_up_at <= today, Task.follow_up_at <= end),
        )
    )
    return sorted(
        (task for task in rows if due(task.follow_up_at, now)),
        key=lambda task: (
            local_day(task.follow_up_at, now.tzinfo.key),
            task.follow_up_at,
            task.id,
        ),
    )


def source_coverage(db: Session, now: datetime, week_start: date) -> list[Coverage]:
    def coverage(source, stamp, state=None):
        if state is None:
            state = (
                "never"
                if stamp is None
                else (
                    "stale"
                    if now - datetime.fromisoformat(stamp) > ONE_DAY
                    else "recent"
                )
            )
        return Coverage(
            source=source,
            state=state,
            last_success=stamp,
            older_than_window=week_start < now.date() - timedelta(days=7),
        )

    email = list(db.scalars(select(RealImapSync)))
    github = list(db.scalars(select(GithubSync).where(GithubSync.mode == "real")))
    return [
        coverage(
            "email",
            max((row.last_success for row in email if row.last_success), default=None),
            "error"
            if any(row.state == "error" for row in email)
            else "running"
            if any(row.state == "running" for row in email)
            else None,
        ),
        coverage(
            "github",
            max((row.cursor for row in github if row.cursor), default=None),
            "error" if any(row.error for row in github) else None,
        ),
        Coverage(source="teams", state="unavailable"),
    ]


def as_utc(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)


def add_counts(
    group: Counts, new: bool, completed: bool, status: TaskStatus | None
) -> None:
    group.new += new
    group.completed += completed
    group.blocked += status == TaskStatus.WAITING
    group.open += status in OPEN_STATUSES


def prioritize(tasks: list[Task], now: datetime) -> list[tuple[Task, PriorityHint]]:
    ranked = []
    for task in tasks:
        if task.deleted_at or task.status not in (
            TaskStatus.TODO,
            TaskStatus.IN_PROGRESS,
        ):
            continue
        if any(
            dependency.status != TaskStatus.DONE for dependency in task.dependencies
        ):
            continue
        deadline = local_day(task.due_at, now.tzinfo.key)
        late = task.due_at is not None and (
            deadline < now.date().isoformat()
            or (len(task.due_at) != 10 and due(task.due_at, now))
        )
        today = deadline == now.date().isoformat()
        reasons = []
        if late or today:
            reasons.append("overdue" if late else "due_today")
        if task.priority in (Priority.P0, Priority.P1):
            reasons.append(task.priority)
        hint = PriorityHint(
            task_id=task.id, title=task.title, reasons=reasons, due_at=task.due_at
        )
        rank = (not late, not today, task.priority, task.due_at or "9999", task.id)
        ranked.append((rank, task, hint))
    return [(task, hint) for _, task, hint in sorted(ranked)]


def suggest_blocks(ranked, days, reserved, now: datetime, capacity: int) -> list[Block]:
    available = {
        day: capacity - reserved.get(day.isoformat(), 0)
        for day in days
        if day >= now.date() and day.weekday() < 5
    }
    proposals = []
    for task, _ in ranked:
        if task.planned_at or not task.estimated_minutes:
            continue
        deadline = local_day(task.due_at, now.tzinfo.key)
        # An already overdue task can be suggested starting today.
        latest = max(deadline, now.date().isoformat()) if deadline else None
        for day, minutes_left in available.items():
            if latest and day.isoformat() > latest:
                break
            if task.estimated_minutes <= minutes_left:
                proposals.append(
                    Block(
                        task_id=task.id,
                        title=task.title,
                        version=task.version,
                        day=day,
                        minutes=task.estimated_minutes,
                    )
                )
                available[day] -= task.estimated_minutes
                break
        if len(proposals) == 5:
            break
    return proposals


def report(db: Session, now: datetime, week: date, capacity: int, project: int | None):
    zone = now.tzinfo
    start = as_utc(week, zone)
    end = as_utc(week + timedelta(days=7), zone)
    cutoff = min(now, end)
    historical = end <= now
    end_value = cutoff.isoformat(timespec="microseconds")
    start_value = start.isoformat()
    days = {
        week + timedelta(days=i): DayLoad(day=week + timedelta(days=i))
        for i in range(7)
    }
    totals = Counts()
    groups: dict[int | None, ProjectCounts] = {}
    tasks = select(Task).where(
        Task.created_at <= end_value,
        or_(Task.deleted_at.is_(None), Task.deleted_at >= start_value),
    )
    if project is not None:
        tasks = tasks.where(Task.project_id == (project or None))
    eligible_tasks = tasks.with_only_columns(Task.id).subquery()
    rows = list(
        db.scalars(
            tasks.options(
                selectinload(Task.project), selectinload(Task.dependencies)
            ).order_by(Task.priority, Task.id)
        )
    )

    # Existing transitions already record their destination under fixed labels.
    transitions = {}
    completed_days = {}
    history = []
    events = db.execute(
        select(TaskEvent, Task.title, Task.deleted_at)
        .join(Task, Task.id == TaskEvent.task_id)
        .join(eligible_tasks, TaskEvent.task_id == eligible_tasks.c.id)
        .where(
            TaskEvent.timestamp <= end_value,
            or_(
                TaskEvent.event_type == "transition", TaskEvent.timestamp >= start_value
            ),
        )
        .order_by(TaskEvent.timestamp, TaskEvent.id)
    )
    for event, title, deleted_at in events:
        stamp = datetime.fromisoformat(event.timestamp)
        if stamp > cutoff or (historical and stamp == end):
            continue
        if event.event_type == "transition":
            target = STATUS_BY_LABEL.get(event.change_summary.rsplit(" → ", 1)[-1])
            if target:
                transitions[event.task_id] = target
            if target == TaskStatus.DONE and stamp >= start:
                completed_days[event.task_id] = stamp.astimezone(zone).date()
        if stamp >= start:
            history.append(
                Activity(
                    task_id=event.task_id,
                    title=title,
                    timestamp=event.timestamp,
                    summary=event.change_summary,
                    visible=deleted_at is None,
                )
            )

    for task in rows:
        status = (
            transitions.get(task.id, TaskStatus.TODO)
            if historical
            else TaskStatus(task.status)
        )
        started = datetime.fromisoformat(task.created_at)
        if historical and started >= end:
            continue
        active = task.deleted_at is None or (
            historical and datetime.fromisoformat(task.deleted_at) >= end
        )
        new = start <= started < end
        closed = completed_days.get(task.id)
        has_open_status = active and status in OPEN_STATUSES
        if start <= cutoff and (new or closed is not None or has_open_status):
            if task.project_id not in groups:
                groups[task.project_id] = ProjectCounts(
                    id=task.project_id,
                    name=task.project.name if task.project else "Da classificare",
                )
            group = groups[task.project_id]
            for counts in (totals, group):
                add_counts(counts, new, closed is not None, status if active else None)
        if closed is not None:
            day = days[closed]
            day.actual_minutes += task.actual_minutes or 0
            day.missing_actual += task.actual_minutes is None
        planned = local_day(task.planned_at, zone.key)
        if planned and active and status != TaskStatus.CANCELLED:
            day = days.get(date.fromisoformat(planned))
            if day is not None:
                day.tasks.append(
                    PlannedTask(
                        id=task.id,
                        title=task.title,
                        status=status,
                        priority=task.priority,
                        estimated_minutes=task.estimated_minutes,
                        actual_minutes=task.actual_minutes,
                        visible=task.deleted_at is None,
                    )
                )
                day.estimated_minutes += task.estimated_minutes or 0
                day.missing_estimates += task.estimated_minutes is None

    ranked = prioritize(rows, now) if not historical else []
    planned_day = func.local_day(Task.planned_at, zone.key)
    reserved = (
        dict(
            db.execute(
                select(planned_day, func.sum(Task.estimated_minutes))
                .where(
                    Task.deleted_at.is_(None),
                    Task.status != TaskStatus.CANCELLED,
                    Task.estimated_minutes.is_not(None),
                    planned_day.between(
                        week.isoformat(), (week + timedelta(days=6)).isoformat()
                    ),
                )
                .group_by(planned_day)
            ).all()
        )
        if ranked
        else {}
    )
    return WeeklyReport(
        week_start=week,
        timezone=zone.key,
        days=list(days.values()),
        totals=totals,
        workload=Workload(
            estimated_minutes=sum(day.estimated_minutes for day in days.values()),
            missing_estimates=sum(day.missing_estimates for day in days.values()),
            actual_minutes=sum(day.actual_minutes for day in days.values()),
            missing_actual=sum(day.missing_actual for day in days.values()),
        ),
        projects=sorted(
            groups.values(), key=lambda p: (p.id is None, p.name.casefold(), p.id)
        ),
        history=list(reversed(history[-20:])),
        history_total=len(history),
        priority=[hint for _, hint in ranked if hint.reasons][:8]
        if start <= now
        else [],
        blocks=suggest_blocks(ranked, days, reserved, now, capacity),
        sources=source_coverage(db, now, week),
    )
