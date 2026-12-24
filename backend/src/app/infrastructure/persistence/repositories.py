from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from asyncpg import (  # type: ignore[import-untyped]
    CannotConnectNowError,
    InsufficientResourcesError,
    PostgresConnectionError,
)
from sqlalchemy import RowMapping, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

from app.application.dto.read_models import (
    LeaderboardEntry,
    LeaderboardPage,
    PlayerRecord,
)
from app.application.exceptions import ServiceUnavailableError
from app.domain.entities import Match, Player
from app.domain.enums import FinishReason
from app.domain.value_objects import PlayerId, Username

from .models import match_players, matches, players


class _PostgresRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self._sessions.begin() as session:
                yield session
        except (
            OSError,
            PoolTimeout,
            PostgresConnectionError,
            CannotConnectNowError,
            InsufficientResourcesError,
            InterfaceError,
            OperationalError,
        ) as exc:
            raise ServiceUnavailableError("PostgreSQL is unavailable") from exc
        except DBAPIError as exc:
            if not exc.connection_invalidated:
                raise
            raise ServiceUnavailableError("PostgreSQL connection was lost") from exc

    @asynccontextmanager
    async def _read_connection(self) -> AsyncIterator[AsyncConnection]:
        """Single-statement read on an autocommit connection.

        Read endpoints run under 100-way concurrency; skipping BEGIN/COMMIT
        saves two network round-trips per request. Writes still use
        ``_session`` inside a real transaction.
        """
        try:
            async with self._engine.connect() as connection:
                connection = await connection.execution_options(
                    isolation_level="AUTOCOMMIT"
                )
                yield connection
        except (
            OSError,
            PoolTimeout,
            PostgresConnectionError,
            CannotConnectNowError,
            InsufficientResourcesError,
            InterfaceError,
            OperationalError,
        ) as exc:
            raise ServiceUnavailableError("PostgreSQL is unavailable") from exc
        except DBAPIError as exc:
            if not exc.connection_invalidated:
                raise
            raise ServiceUnavailableError("PostgreSQL connection was lost") from exc


_matches_played = (
    select(func.count())
    .select_from(match_players)
    .where(match_players.c.player_id == players.c.id)
    .scalar_subquery()
)
_player_query = select(players, _matches_played.label("matches_played"))

_player_by_id_sql = text(
    "SELECT id::text AS id, username, wins, losses, created_at, "
    "(SELECT count(*) FROM match_players "
    " WHERE match_players.player_id = players.id) AS matches_played "
    "FROM players WHERE id = CAST(:player_id AS uuid)"
)
_leaderboard_top_sql = text(
    "SELECT id::text AS id, username, wins, losses, "
    "(SELECT count(*) FROM players) AS total "
    "FROM players "
    "ORDER BY wins DESC, losses, created_at, id LIMIT :limit"
)


def _player_record(row: RowMapping) -> PlayerRecord:
    return PlayerRecord(
        player_id=PlayerId(row["id"]),
        username=Username(row["username"]),
        wins=row["wins"],
        losses=row["losses"],
        created_at=row["created_at"],
        matches_played=row["matches_played"],
    )


class PostgresPlayerRepository(_PostgresRepository):
    async def get_or_create(self, player: Player) -> tuple[PlayerRecord, bool]:
        async with self._session() as session:
            created_id = await session.scalar(
                insert(players)
                .values(id=player.id.value, username=player.username.value)
                .on_conflict_do_nothing(index_elements=[players.c.username])
                .returning(players.c.id)
            )
            # Under READ COMMITTED this new statement sees the winning concurrent INSERT.
            result = await session.execute(
                _player_query.where(players.c.username == player.username.value)
            )
            return _player_record(result.mappings().one()), created_id is not None

    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None:
        async with self._read_connection() as connection:
            result = await connection.execute(
                _player_by_id_sql, {"player_id": player_id.value}
            )
            row = result.mappings().one_or_none()
            return _player_record(row) if row is not None else None


class PostgresMatchRepository(_PostgresRepository):
    async def save(self, match: Match) -> None:
        if not match.is_ended or match.finish_reason not in (
            FinishReason.TIMER,
            FinishReason.FORFEIT,
        ):
            raise ValueError("Only a timer or forfeit result can be saved")

        async with self._session() as session:
            inserted = await session.scalar(
                insert(matches)
                .values(
                    id=match.match_id.value,
                    room_code=match.room_code.value,
                    started_at=match.started_at,
                    finished_at=match.ended_at,
                    finish_reason=match.finish_reason.value,
                    winner_id=match.winner_id.value if match.winner_id else None,
                )
                .on_conflict_do_nothing(index_elements=[matches.c.id])
                .returning(matches.c.id)
            )
            if inserted is None:
                return
            await session.execute(
                match_players.insert(),
                [
                    {
                        "match_id": match.match_id.value,
                        "player_id": pid.value,
                        "score": match.score[pid],
                    }
                    for pid in match.player_ids
                ],
            )
            if match.draw:
                return
            # Consistent lock order when concurrent results involve the same players.
            for player_id in sorted(match.player_ids, key=lambda pid: pid.value):
                counter = (
                    players.c.wins if player_id == match.winner_id else players.c.losses
                )
                await session.execute(
                    update(players)
                    .where(players.c.id == player_id.value)
                    .values({counter: counter + 1})
                )


class PostgresLeaderboardRepository(_PostgresRepository):
    async def top(self, *, limit: int) -> LeaderboardPage:
        if limit < 1:
            raise ValueError("Leaderboard limit must be positive")
        async with self._read_connection() as connection:
            result = await connection.execute(_leaderboard_top_sql, {"limit": limit})
            rows = result.mappings().all()
            return LeaderboardPage(
                items=[
                    LeaderboardEntry(
                        player_id=PlayerId(row["id"]),
                        username=Username(row["username"]),
                        wins=row["wins"],
                        losses=row["losses"],
                    )
                    for row in rows
                ],
                total=rows[0]["total"] if rows else 0,
            )
