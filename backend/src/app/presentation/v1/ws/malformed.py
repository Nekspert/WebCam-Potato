"""Malformed-frame budget for one authenticated player (contract §0.6, §2.3).

The key is ``malformed:{player_id}``: the action and the identity are both in
it, so one player's mistakes never consume another player's quota, and this
budget is separate from ``join_room``. The counter lives in the shared
``RateLimiter`` port, not in the socket, so a reconnect neither resets nor
duplicates it, and the pre-join and live phases spend the same window.
"""

from starlette.websockets import WebSocket

from app.application.ports import RateLimiter
from app.core.config import GameRulesConfig
from app.domain.value_objects import PlayerId
from app.presentation.protocol import ErrorCode, WsCloseCode

from .errors import send_error, send_error_and_close


async def reject_malformed_frame(
    rules: GameRulesConfig,
    rate_limiter: RateLimiter,
    websocket: WebSocket,
    player_id: PlayerId,
    message: str,
    details: dict | None = None,
) -> bool:
    """Count one malformed frame; ``True`` = keep the socket open.

    The first ``rules.malformed_frame_limit`` frames in the window get a
    non-terminal ``VALIDATION_ERROR``. The next one is terminal: a
    ``TOO_MANY_REQUESTS`` error frame carrying the exact remaining window,
    then close ``4429``. The helper deliberately takes the two ports it needs
    instead of the whole container, so the policy is unit-testable without an
    application object.
    """

    window_sec = rules.malformed_frame_window
    limit = rules.malformed_frame_limit
    decision = await rate_limiter.consume(
        f"malformed:{player_id.value}", limit=limit, window_sec=window_sec
    )

    if decision.allowed:
        await send_error(websocket, ErrorCode.VALIDATION_ERROR, message, details)
        return True

    await send_error_and_close(
        websocket,
        ErrorCode.TOO_MANY_REQUESTS,
        "Too many malformed frames",
        {
            "limit": limit,
            "window_sec": window_sec,
            "retry_after_sec": decision.retry_after_sec,
        },
        close=WsCloseCode.RATE_LIMIT,
    )
    return False
