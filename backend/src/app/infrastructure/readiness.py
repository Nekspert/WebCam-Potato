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
from ..core.config import get_backend_config, get_database_config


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
    """Owns the readiness clients and their lifetime; wired in ``main.py``."""

    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._redis: Redis | None = None

    def probes(self) -> Sequence[Probe]:
        """Probe set for the current request.

        Clients resolve lazily so importing this module opens no connection.
        """
        return PostgresProbe(self._engine_for_probes()), RedisProbe(
            self._redis_client()
        )

    async def aclose(self) -> None:
        """Release both clients on shutdown."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None

    def _engine_for_probes(self) -> AsyncEngine:
        if self._engine is None:
            self._engine = create_async_engine(
                get_database_config().postgres.database_url_asyncpg,
                pool_size=1,
                max_overflow=0,
                pool_pre_ping=True,
            )
        return self._engine

    def _redis_client(self) -> Redis:
        if self._redis is None:
            self._redis = Redis.from_url(get_backend_config().redis.backend_url)
        return self._redis
