"""Aggiunge fonti e cursori Teams sintetici."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def source_kind(includes_teams: bool) -> None:
    values = (
        "'email','github','manual','teams'"
        if includes_teams
        else "'email','github','manual'"
    )
    with op.batch_alter_table("source_item", recreate="always") as batch:
        batch.drop_constraint("ck_source_item_kind", type_="check")
        batch.create_check_constraint("ck_source_item_kind", f"kind IN ({values})")


def upgrade() -> None:
    source_kind(True)
    op.create_table(
        "teams_sync",
        sa.Column("scope", sa.String(12), primary_key=True),
        sa.Column("seed_at", sa.String(32), nullable=False),
        sa.Column("edited_at", sa.String(32)),
        sa.Column("last_attempt", sa.String(32), nullable=False),
        sa.Column("cursor", sa.String(32)),
        sa.Column("retry_at", sa.String(32)),
        sa.Column("error", sa.String(40)),
        sa.Column("scanned", sa.Integer(), nullable=False),
        sa.Column("proposals", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    if (
        op.get_bind()
        .exec_driver_sql("SELECT 1 FROM source_item WHERE kind='teams' LIMIT 1")
        .first()
    ):
        raise RuntimeError("Il downgrade perderebbe le fonti Teams.")
    op.drop_table("teams_sync")
    source_kind(False)
