from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of a counted rate-limit check (§0.6).

    ``allowed`` — pass or deny; ``remaining`` — quota left in the current
    window after this call (0 when denied); ``retry_after_sec`` — seconds
    until the window resets (0 when allowed), so presentation can emit an
    exact ``Retry-After`` / 429 ``details`` without the conservative
    ``window_sec`` guess.
    """

    allowed: bool
    remaining: int
    retry_after_sec: int


class RateLimiter(Protocol):
    """Port: allow or deny a burst of requests per key (contract §1.4, §0.6).

    Every call counts toward the window (fixed-window counter in the
    adapter). ``check`` is the bare gate the REST use cases need today;
    ``consume`` returns the same decision plus window telemetry for flows
    that must surface an exact 429 (WS ``cursor_move`` §0.6). The port
    never raises business errors: too-many-requests is a decision, not an
    exception; a Redis outage is a technical 500/503.
    """

    async def check(self, key: str, *, limit: int, window_sec: int) -> bool: ...

    async def consume(
        self, key: str, *, limit: int, window_sec: int
    ) -> RateLimitResult: ...
