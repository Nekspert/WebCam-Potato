from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.application.exceptions import ServiceUnavailableError
from app.application.ports import RateLimitResult

# The first request anchors a fixed window. Both the counter and its TTL
# change atomically, including if the calling process loses its connection.
_COUNT_WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('PTTL', KEYS[1])}
"""


class RedisRateLimiter:
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def consume(
        self, key: str, *, limit: int, window_sec: int
    ) -> RateLimitResult:
        try:
            count, ttl_ms = await self._client.eval(
                _COUNT_WINDOW, 1, f"webcam-potato:v1:rate:{key}", window_sec
            )
        except RedisError as exc:
            raise ServiceUnavailableError("Rate limiter unavailable") from exc
        allowed = count <= limit
        return RateLimitResult(
            allowed=allowed,
            remaining=max(0, limit - count),
            retry_after_sec=0 if allowed else max(1, (ttl_ms + 999) // 1000),
        )

    async def check(self, key: str, *, limit: int, window_sec: int) -> bool:
        return (await self.consume(key, limit=limit, window_sec=window_sec)).allowed
