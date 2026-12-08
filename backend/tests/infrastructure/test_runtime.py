import asyncio
import os
from datetime import UTC
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError

from app.application.exceptions import ServiceUnavailableError, UnauthenticatedError
from app.domain.value_objects import PlayerId, RoomCode, Username
from app.infrastructure.rate_limiter import RedisRateLimiter
from app.infrastructure.runtime import JwtTokenService, RoomCodes, SystemClock


def test_clock_and_room_codes_return_domain_inputs():
    assert SystemClock().now().tzinfo is UTC
    assert isinstance(RoomCodes().next_code(), RoomCode)


def test_invalid_token_is_an_authentication_error(monkeypatch):
    from app.infrastructure import runtime

    monkeypatch.setattr(
        runtime, "decode_token", lambda _: {"sub": 1, "username": "Alice"}
    )
    with pytest.raises(UnauthenticatedError):
        JwtTokenService().decode("signed-invalid-claims")


def test_valid_claims_are_converted_to_domain_types(monkeypatch):
    from app.infrastructure import runtime

    player, name = PlayerId.generate(), Username("Alice")
    monkeypatch.setattr(runtime, "create_access_token", lambda payload: payload["sub"])
    monkeypatch.setattr(
        runtime, "decode_token", lambda _: {"sub": player.value, "username": name.value}
    )
    service = JwtTokenService()
    assert service.issue(player_id=player, username=name) == player.value
    assert service.decode("signed").player_id == player


@pytest.mark.asyncio
async def test_redis_unavailable_fails_closed():
    client = AsyncMock(spec=Redis)
    client.eval.side_effect = ConnectionError("redis unavailable")
    with pytest.raises(ServiceUnavailableError):
        await RedisRateLimiter(client).check("guest:client", limit=1, window_sec=60)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_live_redis_counts_concurrent_requests_and_expires():
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("TEST_REDIS_URL is required")
    async with Redis.from_url(url) as client:
        limiter = RedisRateLimiter(client)
        key = f"test:{uuid4()}"
        decisions = await asyncio.gather(
            *(limiter.consume(key, limit=2, window_sec=2) for _ in range(5))
        )
        assert sorted(d.remaining for d in decisions if d.allowed) == [0, 1]
        assert all(1 <= d.retry_after_sec <= 2 for d in decisions if not d.allowed)
        assert await limiter.check(key + ":other", limit=1, window_sec=2)
        await asyncio.sleep(2.05)
        assert await limiter.check(key, limit=1, window_sec=2)
