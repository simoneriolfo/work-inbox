from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.db.inbox import TaskSource


class Base(DeclarativeBase):
    pass


task_label = Table(
    "task_label",
    Base.metadata,
    Column("task_id", ForeignKey("task.id", ondelete="CASCADE"), primary_key=True),
    Column("label_id", ForeignKey("label.id", ondelete="RESTRICT"), primary_key=True),
    Index("ix_task_label_label_id", "label_id"),
)

task_dependency = Table(
    "task_dependency",
    Base.metadata,
    Column("task_id", ForeignKey("task.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "depends_on_id", ForeignKey("task.id", ondelete="RESTRICT"), primary_key=True
    ),
    CheckConstraint("task_id <> depends_on_id", name="ck_task_dependency_no_self"),
    Index("ix_task_dependency_depends_on_id", "depends_on_id"),
)


class Project(Base):
    __tablename__ = "project"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100, collation="NOCASE"), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[str | None] = mapped_column(String(32))


class Label(Base):
    __tablename__ = "label"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60, collation="NOCASE"), unique=True)


class Task(Base):
    __tablename__ = "task"
    __table_args__ = (
        CheckConstraint(
            "status IN ('todo','in_progress','waiting','done','cancelled')",
            name="ck_task_status",
        ),
        CheckConstraint("priority IN ('P0','P1','P2','P3')", name="ck_task_priority"),
        CheckConstraint("version > 0", name="ck_task_version"),
        CheckConstraint(
            "estimated_minutes IS NULL OR estimated_minutes > 0",
            name="ck_task_estimate",
        ),
        CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)", name="ck_task_completion"
        ),
        CheckConstraint(
            "status <> 'waiting' OR length(trim(coalesce(blocked_reason, ''))) > 0",
            name="ck_task_waiting_reason",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("project.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), index=True)
    priority: Mapped[str] = mapped_column(String(2))
    requester: Mapped[str | None] = mapped_column(String(120))
    assignee: Mapped[str | None] = mapped_column(String(120))
    waiting_for: Mapped[str | None] = mapped_column(String(120))
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[str | None] = mapped_column(String(32))
    planned_at: Mapped[str | None] = mapped_column(String(32))
    follow_up_at: Mapped[str | None] = mapped_column(String(32))
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    actual_minutes: Mapped[int | None] = mapped_column(
        Integer,
        CheckConstraint(
            "actual_minutes >= 0 AND actual_minutes <= 525600",
            name="ck_task_actual_minutes",
        ),
    )
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))
    completed_at: Mapped[str | None] = mapped_column(String(32))
    deleted_at: Mapped[str | None] = mapped_column(String(32))
    version: Mapped[int]

    project: Mapped[Project | None] = relationship()
    labels: Mapped[list[Label]] = relationship(
        secondary=task_label, order_by=Label.name
    )
    dependencies: Mapped[list["Task"]] = relationship(
        secondary=task_dependency,
        primaryjoin=id == task_dependency.c.task_id,
        secondaryjoin=id == task_dependency.c.depends_on_id,
        order_by="Task.id",
    )
    events: Mapped[list["TaskEvent"]] = relationship(order_by="TaskEvent.id.desc()")
    source_links: Mapped[list["TaskSource"]] = relationship(order_by="TaskSource.id")


class TaskEvent(Base):
    __tablename__ = "task_event"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(32))
    change_summary: Mapped[str] = mapped_column(String(240))
    note: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[str] = mapped_column(String(32))
