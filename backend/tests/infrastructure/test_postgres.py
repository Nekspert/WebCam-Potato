"""Repository contracts against a private schema in an explicitly supplied test DB."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import GameRulesConfig
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode
from app.domain.value_objects import PlayerId, Username

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]
BACKEND = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _migrate(connection, direction="upgrade", revision="head"):
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["connection"] = connection
    getattr(command, direction)(config, revision)


@pytest_asyncio.fixture
async def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL integration tests")
    schema = f"repo_test_{uuid4().hex}"
    admin = create_async_engine(url)
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": schema}}
    )
    try:
        async with admin.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        async with engine.begin() as conn:
            await conn.run_sync(_migrate)
        yield engine
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await admin.dispose()


def _match(alice, bob):
    room = Room.create(
        alice, avatar_mode=AvatarMode.WEBCAM, ttl=timedelta(minutes=6), created_at=NOW
    )
    room.add_player(bob, avatar_mode=AvatarMode.AVATAR)
    match = Match.create_from_room(room, now=NOW)
    match.start(GameRulesConfig(), now=NOW)
    return match


async def test_migration_round_trip(database: AsyncEngine):
    async with database.begin() as conn:
        await conn.run_sync(_migrate, "downgrade", "base")
        tables = await conn.run_sync(lambda sync: inspect(sync).get_table_names())
        assert set(tables) <= {"alembic_version"}
        await conn.run_sync(_migrate)
        tables = await conn.run_sync(lambda sync: inspect(sync).get_table_names())
        assert set(tables) == {"players", "matches", "match_players", "alembic_version"}


async def test_concurrent_guest_creation_returns_one_new_identity(
    database: AsyncEngine,
):
    from app.infrastructure.persistence import PostgresPlayerRepository

    repo = PostgresPlayerRepository(database)
    results = await asyncio.gather(
        *(repo.get_or_create(Player(username=Username("guest01"))) for _ in range(8))
    )
    records = [record for record, _ in results]
    assert sum(created for _, created in results) == 1
    assert len(set(records)) == 1
    player = records[0]
    assert await repo.find_by_id(player.player_id) == player
    assert (player.wins, player.losses, player.matches_played) == (0, 0, 0)
    assert await repo.find_by_id(PlayerId.generate()) is None


async def test_draw_and_forfeit_are_idempotent_and_atomic(database: AsyncEngine):
    from app.infrastructure.persistence import (
        PostgresMatchRepository,
        PostgresPlayerRepository,
    )

    players = PostgresPlayerRepository(database)
    matches = PostgresMatchRepository(database)
    alice, bob = (Player(username=Username(name)) for name in ("alice", "bob"))
    await players.get_or_create(alice)
    await players.get_or_create(bob)
    draw = _match(alice, bob)
    draw.finish_by_timer(now=NOW)
    forfeit = _match(alice, bob)
    forfeit.score[bob.id] = 2
    forfeit.forfeit(bob.id, now=NOW)
    await asyncio.gather(*(matches.save(m) for m in [draw, forfeit, draw, forfeit]))
    async with database.connect() as conn:
        outcomes = await conn.execute(
            text("SELECT finish_reason, winner_id FROM matches")
        )
        assert {
            (reason, str(winner) if winner else None) for reason, winner in outcomes
        } == {("timer", None), ("forfeit", alice.id.value)}
        scores = await conn.execute(
            text(
                "SELECT score FROM match_players WHERE player_id = :id ORDER BY score"
            ),
            {"id": bob.id.value},
        )
        assert scores.scalars().all() == [0, 2]
    for player, expected in [(alice, (1, 0, 2)), (bob, (0, 1, 2))]:
        record = await players.find_by_id(player.id)
        assert (record.wins, record.losses, record.matches_played) == expected

    # A missing participant fails after the parent INSERT. The whole save rolls back.
    absent = Player(username=Username("absent"))
    incomplete = _match(alice, absent)
    incomplete.forfeit(absent.id, now=NOW)
    with pytest.raises(IntegrityError):
        await matches.save(incomplete)
    record = await players.find_by_id(alice.id)
    assert (record.wins, record.matches_played) == (1, 2)
    await players.get_or_create(absent)
    await matches.save(incomplete)
    record = await players.find_by_id(alice.id)
    assert (record.wins, record.matches_played) == (2, 3)

    aborted = _match(alice, bob)
    aborted.abort(now=NOW)
    with pytest.raises(ValueError):
        await matches.save(aborted)
    async with database.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM matches")) == 3


async def test_leaderboard_limit_total_and_ties(database: AsyncEngine):
    from app.infrastructure.persistence import (
        PostgresLeaderboardRepository,
        PostgresPlayerRepository,
    )

    repo = PostgresLeaderboardRepository(database)
    players = PostgresPlayerRepository(database)
    assert (await repo.top(limit=100)).total == 0
    for name in ["latest", "most_losses", "earliest", "no_wins"]:
        await players.get_or_create(Player(username=Username(name)))
    async with database.begin() as conn:
        await conn.execute(
            text("""
            UPDATE players SET wins = CASE WHEN username = 'no_wins' THEN 0 ELSE 2 END,
                losses = CASE WHEN username = 'most_losses' THEN 2 ELSE 1 END,
                created_at = CASE WHEN username = 'earliest' THEN now() - interval '2 days'
                                  ELSE now() END
        """)
        )
    page = await repo.top(limit=3)
    assert page.total == 4
    assert [str(row.username) for row in page.items] == [
        "earliest",
        "latest",
        "most_losses",
    ]
