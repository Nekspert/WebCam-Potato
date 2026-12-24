"""Readiness adapters (contract §1.1): SQLAlchemy/asyncpg and redis-py clients.

A probe only reports whether its own client answered; the verdict is folded in
``application.readiness``. Clients are created on first use and kept for the
process lifetime — Docker polls /health/ready, and a fresh pool per poll would
turn the health check into a load generator.

Failure detail is limited to the exception class name: a public response body
must not leak a DSN, a password or an internal host.
"""

from collections.abc import Sequence

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ..application.readiness import Probe, ProbeResult


class PostgresProbe:
    """``SELECT 1``: cheap enough for a poll, still opens a real connection."""

    name = "postgres"

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def __call__(self) -> ProbeResult:
        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            return ProbeResult(name=self.name, ok=False, detail=type(exc).__name__)
        return ProbeResult(name=self.name, ok=True)


class RedisProbe:
    """``PING``: does not touch keys, cannot perturb gameplay state."""

    name = "redis"

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def __call__(self) -> ProbeResult:
        try:
            await self._client.ping()
        except RedisError as exc:
            return ProbeResult(name=self.name, ok=False, detail=type(exc).__name__)
        return ProbeResult(name=self.name, ok=True)


class DependencyHealth:
    """Share the process connection pools between all use cases and probes."""

    def __init__(self, database_url: str, redis_url: str) -> None:
        # Small bounded pool with a little burst headroom: one API process is
        # event-loop bound, and Postgres defaults max_connections to 100.
        # pre_ping is off because it adds a second round-trip to every request;
        # readiness probes and repository error mapping cover stale connections.
        self.engine = create_async_engine(
            database_url,
            pool_size=20,
            max_overflow=10,
            pool_pre_ping=False,
            pool_recycle=1800,
            hide_parameters=True,
            connect_args={"timeout": 3},
        )
        self.redis = Redis.from_url(
            redis_url, socket_connect_timeout=2, socket_timeout=2
        )
        self._probes = (PostgresProbe(self.engine), RedisProbe(self.redis))

    def probes(self) -> Sequence[Probe]:
        return self._probes

    async def aclose(self) -> None:
        try:
            await self.redis.aclose()
        finally:
            await self.engine.dispose()
