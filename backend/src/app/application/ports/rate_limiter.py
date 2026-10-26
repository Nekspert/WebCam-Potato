from typing import Protocol


class RateLimiter(Protocol):
    """Port: allow or deny a burst of requests per key (contract §1.4)."""

    async def check(self, key: str, *, limit: int, window_sec: int) -> bool: ...
