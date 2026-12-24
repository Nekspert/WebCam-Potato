from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application.dto.commands import CreateRoomCommand
from app.application.dto.read_models import RoomRecord
from app.application.dto.results import RoomCreatedResult, RoomPlayerResult
from app.application.exceptions import (
    ActiveRoomConflictError,
    AlreadyInRoomError,
    RoomCodeConflictError,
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
    """Room creation: host is the first member, not ready, in webcam mode."""

    _rooms: RoomRepository
    _players: PlayerRepository
    _clock: Clock
    _generator: CodeGenerator
    _limiter: RateLimiter
    _frontend: FrontendConfig
    _rules: GameRulesConfig

    async def execute(self, command: CreateRoomCommand) -> RoomCreatedResult:
        player_id = PlayerId(command.player_id)

        player = await self._players.find_by_id(player_id)
        if player is None:
            raise UnauthenticatedError(message="Unknown player identity")

        window_sec = 60
        decision = await self._limiter.consume(
            f"rooms:{player_id.value}",
            limit=self._rules.rooms_per_minute,
            window_sec=window_sec,
        )
        if not decision.allowed:
            raise TooManyRequestsError(
                message="Too many rooms created",
                details={
                    "limit": self._rules.rooms_per_minute,
                    "window_sec": window_sec,
                    "retry_after_sec": decision.retry_after_sec,
                },
            )

        active_room = await self._rooms.find_active_by_player(player_id)
        if active_room is not None:
            raise AlreadyInRoomError(
                message="Player is already in another active room",
                details={"room_code": active_room.code.value},
            )

        now = self._clock.now()
        record = await self._create_room(
            Player(id=player.player_id, username=player.username),
            now=now,
            ttl=timedelta(seconds=self._rules.room_existing_timeout),
        )

        return RoomCreatedResult(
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
            share_url=self._frontend.share_url_template.format(
                room_code=record.code.value
            ),
        )

    CODE_ATTEMPTS = 10

    async def _create_room(
        self, player: Player, *, now: datetime, ttl: timedelta
    ) -> RoomRecord:
        """Create a room, retrying a code race lost at the storage boundary.

        ``find_by_code`` is only a cheap pre-check: another process can take
        the code before ``create``. The adapter reports that race as
        ``RoomCodeConflictError``; the use case asks the generator for the next
        code instead of leaking a 500. ``ActiveRoomConflictError`` means the
        pre-check itself raced with another create and is translated to the
        contract's ``ALREADY_IN_ROOM``.
        """

        for _ in range(self.CODE_ATTEMPTS):
            code = self._generator.next_code()
            if await self._rooms.find_by_code(code) is not None:
                continue

            room = Room.create(
                player,
                avatar_mode=AvatarMode.WEBCAM,
                code=code,
                created_at=now,
                ttl=ttl,
                max_players=self._rules.max_players,
            )
            try:
                return await self._rooms.create(room)
            except RoomCodeConflictError:
                continue
            except ActiveRoomConflictError as exc:
                active_room = await self._rooms.find_active_by_player(player.id)
                details = (
                    {"room_code": active_room.code.value}
                    if active_room is not None
                    else dict(exc.details)
                )
                raise AlreadyInRoomError(
                    message="Player is already in another active room",
                    details=details,
                ) from exc

        raise RoomCodeConflictError(
            message="Could not allocate a unique room code",
            details={"attempts": self.CODE_ATTEMPTS},
        )
