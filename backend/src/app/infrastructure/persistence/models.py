"""SQLAlchemy metadata used by async repository sessions and Alembic."""

import sqlalchemy as sa

metadata = sa.MetaData()
players = sa.Table(
    "players",
    metadata,
    sa.Column("id", sa.Uuid(as_uuid=False), primary_key=True),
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
sa.Index(
    "ix_players_leaderboard",
    players.c.wins.desc(),
    players.c.losses,
    players.c.created_at,
    players.c.id,
)
matches = sa.Table(
    "matches",
    metadata,
    sa.Column("id", sa.Uuid(as_uuid=False), primary_key=True),
    sa.Column("room_code", sa.String(4), nullable=False),
    sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("finish_reason", sa.String(7), nullable=False),
    sa.Column(
        "winner_id", sa.Uuid(as_uuid=False), sa.ForeignKey("players.id"), nullable=True
    ),
    sa.CheckConstraint(
        "finish_reason IN ('timer', 'forfeit')", name="ck_matches_finish_reason"
    ),
    sa.CheckConstraint(
        "finish_reason != 'forfeit' OR winner_id IS NOT NULL",
        name="ck_matches_forfeit_winner",
    ),
)
match_players = sa.Table(
    "match_players",
    metadata,
    sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
    sa.Column(
        "match_id", sa.Uuid(as_uuid=False), sa.ForeignKey("matches.id"), nullable=False
    ),
    sa.Column(
        "player_id",
        sa.Uuid(as_uuid=False),
        sa.ForeignKey("players.id"),
        nullable=False,
        index=True,
    ),
    sa.Column("score", sa.Integer(), nullable=False),
    sa.UniqueConstraint("match_id", "player_id", name="uq_match_players_membership"),
    sa.CheckConstraint("score >= 0", name="ck_match_players_score"),
)
