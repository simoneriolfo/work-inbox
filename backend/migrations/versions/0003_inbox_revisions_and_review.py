"""inbox revisions and review"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "source_item",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("account_key", sa.String(length=80), nullable=False),
        sa.Column("external_key", sa.String(length=120), nullable=False),
        sa.Column("reference", sa.String(length=160), nullable=False),
        sa.Column("related_reference", sa.String(length=120), nullable=True),
        sa.CheckConstraint(
            "kind IN ('email','github','manual')", name="ck_source_item_kind"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "kind", "account_key", "external_key", name="uq_source_item_origin"
        ),
    )
    op.create_index(
        op.f("ix_source_item_related_reference"),
        "source_item",
        ["related_reference"],
        unique=False,
    )
    op.create_table(
        "source_revision",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_item_id", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(length=160), nullable=False),
        sa.Column("excerpt", sa.String(length=280), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("source_date", sa.String(length=32), nullable=False),
        sa.Column("captured_at", sa.String(length=32), nullable=False),
        sa.Column("claimed_at", sa.String(length=32), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("classification", sa.String(length=20), nullable=True),
        sa.Column("provider_label", sa.String(length=30), nullable=False),
        sa.Column("prompt_version", sa.String(length=12), nullable=False),
        sa.CheckConstraint(
            "state IN ('processing','classified','invalid','unavailable','superseded')",
            name="ck_source_revision_state",
        ),
        sa.CheckConstraint(
            "revision > 0 AND attempt > 0", name="ck_source_revision_attempt"
        ),
        sa.ForeignKeyConstraint(
            ["source_item_id"], ["source_item.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_item_id", "revision", name="uq_source_revision_number"
        ),
    )
    op.create_table(
        "inbox_proposal",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("linked_task_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.CheckConstraint(
            "(status IN ('accepted','linked')) = (linked_task_id IS NOT NULL)",
            name="ck_inbox_proposal_task",
        ),
        sa.CheckConstraint(
            "status IN ('pending','accepted','ignored','linked','superseded')",
            name="ck_inbox_proposal_status",
        ),
        sa.ForeignKeyConstraint(["linked_task_id"], ["task.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["source_revision.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "revision_id", "fingerprint", name="uq_inbox_proposal_fingerprint"
        ),
    )
    op.create_index(
        op.f("ix_inbox_proposal_status"), "inbox_proposal", ["status"], unique=False
    )
    op.create_table(
        "task_source",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("source_item_id", sa.Integer(), nullable=False),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("relation_kind", sa.String(length=12), nullable=False),
        sa.Column("linked_at", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["source_revision.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["source_item_id"], ["source_item.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "source_item_id", name="uq_task_source_pair"),
    )
    op.create_table(
        "inbox_audit",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("proposal_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=20), nullable=False),
        sa.Column("actor", sa.String(length=12), nullable=False),
        sa.Column("timestamp", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["proposal_id"], ["inbox_proposal.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["source_revision.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_inbox_audit_proposal_id"), "inbox_audit", ["proposal_id"], unique=False
    )
    op.create_index(
        op.f("ix_inbox_audit_revision_id"), "inbox_audit", ["revision_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_inbox_audit_revision_id"), table_name="inbox_audit")
    op.drop_index(op.f("ix_inbox_audit_proposal_id"), table_name="inbox_audit")
    op.drop_table("inbox_audit")
    op.drop_table("task_source")
    op.drop_index(op.f("ix_inbox_proposal_status"), table_name="inbox_proposal")
    op.drop_table("inbox_proposal")
    op.drop_table("source_revision")
    op.drop_index(op.f("ix_source_item_related_reference"), table_name="source_item")
    op.drop_table("source_item")
