"""github readonly cursor"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_sync",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=8), nullable=False),
        sa.Column("repository", sa.String(length=140), nullable=False),
        sa.Column("criterion", sa.String(length=12), nullable=False),
        sa.Column("last_attempt", sa.String(length=32), nullable=False),
        sa.Column("cursor", sa.String(length=32), nullable=True),
        sa.Column("retry_at", sa.String(length=32), nullable=True),
        sa.Column("error", sa.String(length=40), nullable=True),
        sa.Column("scanned", sa.Integer(), nullable=False),
        sa.Column("proposals", sa.Integer(), nullable=False),
        sa.Column("demo_seed", sa.String(length=32), nullable=True),
        sa.Column("demo_closed", sa.String(length=32), nullable=True),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index(op.f("ix_github_sync_mode"), "github_sync", ["mode"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_github_sync_mode"), table_name="github_sync")
    op.drop_table("github_sync")
