"""mvp schedule and briefing"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "briefing_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("day", sa.String(length=10), nullable=False),
        sa.Column("slot", sa.String(length=7), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("day", "slot", name="uq_briefing_day_slot"),
    )
    op.create_index(op.f("ix_briefing_run_day"), "briefing_run", ["day"], unique=False)
    op.create_table(
        "mvp_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("morning", sa.String(length=5), nullable=False),
        sa.Column("evening", sa.String(length=5), nullable=False),
        sa.Column("sync_minutes", sa.Integer(), nullable=True),
        sa.Column("briefing_days", sa.Integer(), nullable=True),
        sa.Column("backup_days", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("mvp_settings")
    op.drop_index(op.f("ix_briefing_run_day"), table_name="briefing_run")
    op.drop_table("briefing_run")
