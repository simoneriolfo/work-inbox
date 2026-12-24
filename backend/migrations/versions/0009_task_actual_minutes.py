"""Aggiunge la durata effettiva inserita a mano."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "task",
        sa.Column(
            "actual_minutes",
            sa.Integer(),
            sa.CheckConstraint(
                "actual_minutes >= 0 AND actual_minutes <= 525600",
                name="ck_task_actual_minutes",
            ),
            nullable=True,
        ),
    )


def downgrade() -> None:
    if (
        op.get_bind()
        .exec_driver_sql("SELECT 1 FROM task WHERE actual_minutes IS NOT NULL LIMIT 1")
        .first()
    ):
        raise RuntimeError("Il downgrade perderebbe durate effettive registrate.")
    op.drop_column("task", "actual_minutes")
