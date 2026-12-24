from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models import Base


class SourceItem(Base):
    __tablename__ = "source_item"
    __table_args__ = (
        UniqueConstraint(
            "kind", "account_key", "external_key", name="uq_source_item_origin"
        ),
        CheckConstraint(
            "kind IN ('email','github','manual','teams')", name="ck_source_item_kind"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))
    account_key: Mapped[str] = mapped_column(String(80))
    external_key: Mapped[str] = mapped_column(String(120))
    reference: Mapped[str] = mapped_column(String(160))
    related_reference: Mapped[str | None] = mapped_column(String(120), index=True)


class SourceRevision(Base):
    __tablename__ = "source_revision"
    __table_args__ = (
        UniqueConstraint(
            "source_item_id", "revision", name="uq_source_revision_number"
        ),
        CheckConstraint(
            "revision > 0 AND attempt > 0", name="ck_source_revision_attempt"
        ),
        CheckConstraint(
            "state IN ('processing','classified','invalid','unavailable','superseded')",
            name="ck_source_revision_state",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_item_id: Mapped[int] = mapped_column(
        ForeignKey("source_item.id", ondelete="RESTRICT")
    )
    revision: Mapped[int]
    subject: Mapped[str] = mapped_column(String(160))
    excerpt: Mapped[str] = mapped_column(String(280))
    content_hash: Mapped[str] = mapped_column(String(64))
    source_date: Mapped[str] = mapped_column(String(32))
    captured_at: Mapped[str] = mapped_column(String(32))
    claimed_at: Mapped[str] = mapped_column(String(32))
    attempt: Mapped[int]
    state: Mapped[str] = mapped_column(String(16))
    classification: Mapped[str | None] = mapped_column(String(20))
    provider_label: Mapped[str] = mapped_column(String(30))
    prompt_version: Mapped[str] = mapped_column(String(12))

    item: Mapped[SourceItem] = relationship()


class InboxProposal(Base):
    __tablename__ = "inbox_proposal"
    __table_args__ = (
        UniqueConstraint(
            "revision_id", "fingerprint", name="uq_inbox_proposal_fingerprint"
        ),
        CheckConstraint(
            "status IN ('pending','accepted','ignored','linked','superseded')",
            name="ck_inbox_proposal_status",
        ),
        CheckConstraint(
            "(status IN ('accepted','linked')) = (linked_task_id IS NOT NULL)",
            name="ck_inbox_proposal_task",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("source_revision.id", ondelete="RESTRICT")
    )
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), index=True)
    linked_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("task.id", ondelete="RESTRICT")
    )
    created_at: Mapped[str] = mapped_column(String(32))

    revision: Mapped[SourceRevision] = relationship()


class TaskSource(Base):
    __tablename__ = "task_source"
    __table_args__ = (
        UniqueConstraint("task_id", "source_item_id", name="uq_task_source_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="RESTRICT"))
    source_item_id: Mapped[int] = mapped_column(
        ForeignKey("source_item.id", ondelete="RESTRICT")
    )
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("source_revision.id", ondelete="RESTRICT")
    )
    relation_kind: Mapped[str] = mapped_column(String(12))
    linked_at: Mapped[str] = mapped_column(String(32))

    item: Mapped[SourceItem] = relationship()
    revision: Mapped[SourceRevision] = relationship()


class InboxAudit(Base):
    __tablename__ = "inbox_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("source_revision.id", ondelete="RESTRICT"), index=True
    )
    proposal_id: Mapped[int | None] = mapped_column(
        ForeignKey("inbox_proposal.id", ondelete="RESTRICT"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(12))
    timestamp: Mapped[str] = mapped_column(String(32))
