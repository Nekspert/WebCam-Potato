from dataclasses import dataclass
from datetime import timedelta

from app.application.dto.commands import CreateRoomCommand
from app.application.dto.results import RoomCreated
from app.application.dto.results.room_created import RoomPlayerResult
from app.application.exceptions import (
    AlreadyInRoomError,
    TooManyRequestsError,
    UnauthenticatedError,
)
from app.application.ports import (
    Clock,
    CodeGenerator,
    PlayerRepository,
    RateLimiter,
    RoomRepository,
)
from app.core.config import FrontendConfig, GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode
from app.domain.value_objects import PlayerId


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateRoomUseCase:
    """Room creation: host becomes the first member and is not ready yet."""

    _rooms: RoomRepository
    _players: PlayerRepository
    _clock: Clock
    _generator: CodeGenerator
    _limiter: RateLimiter
    _frontend: FrontendConfig
    _rules: GameRulesConfig

    async def execute(self, command: CreateRoomCommand) -> RoomCreated:
        player_id = PlayerId(command.player_id)
        avatar_mode = AvatarMode(command.avatar_mode)

        window_sec = 60
        allowed = await self._limiter.check(
            f"rooms:{player_id.value}",
            limit=self._rules.rooms_per_minute,
            window_sec=window_sec,
        )
        if not allowed:
            raise TooManyRequestsError(
                message="Too many rooms created",
                details={
                    "limit": self._rules.rooms_per_minute,
                    "window_sec": window_sec,
                    "retry_after_sec": window_sec,
                },
            )

        player = await self._players.find_by_id(player_id)
        if player is None:
            raise UnauthenticatedError(message="Unknown player identity")

        active_room = await self._rooms.find_active_by_player(player_id)
        if active_room is not None:
            raise AlreadyInRoomError(
                message="Player is already in another active room",
                details={"room_code": active_room.code.value},
            )

        code = self._generator.next_code()
        while await self._rooms.find_by_code(code) is not None:
            code = self._generator.next_code()

        now = self._clock.now()
        room = Room.create(
            Player(id=player.player_id, username=player.username),
            avatar_mode=avatar_mode,
            code=code,
            created_at=now,
            max_players=self._rules.max_players,
        )
        record = await self._rooms.create(room)

        expires_at = record.created_at + timedelta(
            seconds=self._rules.room_existing_timeout
        )

        return RoomCreated(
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
            expires_at=expires_at,
            share_url=self._frontend.share_url_template.format(
                room_code=record.code.value
            ),
        )
