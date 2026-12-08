"""Preserve participation and conceded goals, including draws."""

import sqlalchemy as sa
from alembic import op

revision = "003_create_match_players"
down_revision = "002_create_matches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "match_players",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("match_id", sa.Uuid(), sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("player_id", sa.Uuid(), sa.ForeignKey("players.id"), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "match_id", "player_id", name="uq_match_players_membership"
        ),
        sa.CheckConstraint("score >= 0", name="ck_match_players_score"),
    )
    op.create_index("ix_match_players_player_id", "match_players", ["player_id"])


def downgrade() -> None:
    op.drop_table("match_players")
