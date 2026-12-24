"""Create player identities and the leaderboard index."""

import sqlalchemy as sa
from alembic import op

revision = "001_create_players"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "players",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.String(20), nullable=False, unique=True),
        sa.Column("wins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("losses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("wins >= 0 AND losses >= 0", name="ck_players_stats"),
    )
    op.create_index(
        "ix_players_leaderboard",
        "players",
        [sa.text("wins DESC"), "losses", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_table("players")
