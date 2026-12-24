from dataclasses import dataclass

from app.application.dto.commands import GetRoomQuery
from app.application.dto.results import RoomDetailsResult, RoomPlayerResult
from app.application.exceptions import RoomNotFoundError, TooManyRequestsError
from app.application.ports import Clock, RateLimiter, RoomRepository
from app.core.config import GameRulesConfig
from app.domain.enums import RoomState
from app.domain.value_objects import RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class GetRoomUseCase:
    """Room lookup: IP rate limit, read-path TTL check, anonymous-friendly result."""

    _rooms: RoomRepository
    _clock: Clock
    _limiter: RateLimiter
    _rules: GameRulesConfig

    async def execute(self, query: GetRoomQuery) -> RoomDetailsResult:
        window_sec = 60
        decision = await self._limiter.consume(
            f"room_lookup:{query.client_ip}",
            limit=self._rules.room_lookup_per_minute,
            window_sec=window_sec,
        )
        if not decision.allowed:
            raise TooManyRequestsError(
                message="Too many room lookups",
                details={
                    "limit": self._rules.room_lookup_per_minute,
                    "window_sec": window_sec,
                    "retry_after_sec": decision.retry_after_sec,
                },
            )

        code = RoomCode(query.room_code)
        record = await self._rooms.find_by_code(code)
        if record is None or record.status == RoomState.FINISHED:
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        # TTL is a liveness rule for WAITING lobbies only; a running match is
        # allowed to outlive ``expires_at`` and must still be visible.
        if (
            record.status == RoomState.WAITING
            and record.expires_at <= self._clock.now()
        ):
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        return RoomDetailsResult(
            room_code=record.code.value,
            host_player_id=record.host_player_id.value,
            status=record.status.value,
            max_players=record.max_players,
            players=[
                RoomPlayerResult(
                    player_id=member.player_id.value,
                    username=member.username.value,
                    ready=member.ready,
                )
                for member in record.players
            ],
            created_at=record.created_at,
            expires_at=record.expires_at,
        )
