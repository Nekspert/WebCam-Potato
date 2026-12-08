"""Store one terminal result per match."""

import sqlalchemy as sa
from alembic import op

revision = "002_create_matches"
down_revision = "001_create_players"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "matches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_code", sa.String(4), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finish_reason", sa.String(7), nullable=False),
        sa.Column("winner_id", sa.Uuid(), sa.ForeignKey("players.id"), nullable=True),
        sa.CheckConstraint(
            "finish_reason IN ('timer', 'forfeit')", name="ck_matches_finish_reason"
        ),
        sa.CheckConstraint(
            "finish_reason != 'forfeit' OR winner_id IS NOT NULL",
            name="ck_matches_forfeit_winner",
        ),
    )


def downgrade() -> None:
    op.drop_table("matches")
