from dataclasses import dataclass

from app.application.dto.commands import ProcessCursorMoveCommand
from app.application.exceptions import TooManyRequestsError
from app.application.ports import Clock, MatchStore, RateLimiter
from app.core.config import GameRulesConfig
from app.domain.enums import CursorInputResult
from app.domain.exceptions import (
    InvalidCursorPositionError,
    InvalidRoomStateError,
    NotInRoomError,
)
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcessCursorMoveUseCase:
    """``cursor_move``: anti-cheat and in-memory cursor update (FR-18, KC-M1…M4).

    Runs on the 120 Hz hot path, so it never touches PostgreSQL: the live
    ``Match`` in ``MatchStore`` already owns both the ``ACTIVE`` state and
    the participant roster (``match.cursors``).

    Order of checks:
    1. Primitive validation (``RoomCode``, ``PlayerId``).
    2. Live active match in ``MatchStore``; otherwise ``InvalidRoomStateError``
       (non-terminal on WS for ``cursor_move`` so in-flight samples after
       ``match_finished`` do not tear down the socket, §2.3).
    3. Participant check against ``match.cursors``; a non-participant raises
       ``NotInRoomError`` before touching the rate limiter.
    4. Sustained-abuse gate (KC-M4, §0.6): ``rate_limiter.consume`` on key
       ``cursor:{player_id}:{match_id}`` over ``cursor_abuse_window`` (5 s)
       with cap ``cursor_rate_limit * cursor_abuse_factor * window_sec``
       (240/s × 5 s = 1200). Exceeding it raises ``TooManyRequestsError``
       with exact ``retry_after_sec`` for WS ``4429``.
    5. Domain ``Match.apply_cursor_input``:
       - ``OUT_OF_RANGE`` (KC-M1) → ``InvalidCursorPositionError``
         (``VALIDATION_ERROR``, non-terminal);
       - ``RATE_LIMITED`` (KC-M3, >120/s) and ``TELEPORT`` (KC-M2,
         speed > ``cursor_max_speed``) → silent drop, no error frame;
       - ``ACCEPTED`` → cursor position and velocity updated in place.
    """

    _match_store: MatchStore
    _limiter: RateLimiter
    _clock: Clock
    _rules: GameRulesConfig

    async def execute(
        self, command: ProcessCursorMoveCommand
    ) -> CursorInputResult:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

        match = self._match_store.get(code)
        if match is None or not match.is_active:
            raise InvalidRoomStateError(
                message="Match is not active",
                details={"room_code": code.value},
            )

        if not any(cursor.player_id == player_id for cursor in match.cursors):
            raise NotInRoomError(
                message="Player is not a participant of this match",
                details={"room_code": code.value, "player_id": player_id.value},
            )

        window_sec = self._rules.cursor_abuse_window
        abuse_limit = max(
            1,
            int(
                self._rules.cursor_rate_limit
                * self._rules.cursor_abuse_factor
                * window_sec
            ),
        )
        decision = await self._limiter.consume(
            f"cursor:{player_id.value}:{match.match_id.value}",
            limit=abuse_limit,
            window_sec=window_sec,
        )
        if not decision.allowed:
            raise TooManyRequestsError(
                message="Sustained cursor_move rate limit exceeded",
                details={
                    "limit": abuse_limit,
                    "window_sec": window_sec,
                    "retry_after_sec": decision.retry_after_sec,
                },
            )

        result = match.apply_cursor_input(
            player_id,
            command.x,
            command.y,
            now=self._clock.now(),
        )
        if result is CursorInputResult.OUT_OF_RANGE:
            raise InvalidCursorPositionError(
                message="Cursor coordinates must be within [0, 1]",
                details={"x": command.x, "y": command.y},
            )

        return result
