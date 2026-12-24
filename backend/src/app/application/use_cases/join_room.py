from dataclasses import dataclass

from app.application.dto.commands import JoinRoomCommand
from app.application.dto.realtime import mappings
from app.application.exceptions import (
    ActiveRoomConflictError,
    AlreadyInRoomError,
    RoomNotFoundError,
    TooManyRequestsError,
    UnauthenticatedError,
)
from app.application.ports import (
    Clock,
    ConnectionRegistry,
    PlayerRepository,
    RateLimiter,
    RealtimeGateway,
    RoomRepository,
)
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode
from app.domain.exceptions import (
    InvalidAvatarModeError,
    InvalidRoomStateError,
    RoomClosedError,
)
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class JoinRoomUseCase:
    """``join_room``: enter a waiting lobby (FR-02/FR-15, KC-J1/J2/R5/R7/W2).

    Order follows §0.6: identity, then the per-player rate limit
    (``rate_limiter.consume`` keeps the exact ``retry_after_sec`` for the
    WS 429), then business rules. The read-path TTL check makes an expired
    lobby ``ROOM_NOT_FOUND`` even before the sweeper runs (KC-R6).

    A member of the waiting room is an idempotent rejoin (KC-J2):
    ``room_joined`` with the current roster, no save and no repeated
    ``player_joined``. A ``running`` room rejects every ``join_room``
    (KC-R7) — reconnection is owned by ``HandleReconnectUseCase``, not by
    this use case; a ``finished`` room answers ``ROOM_CLOSED`` (§2.3).

    The aggregate owns the remaining lobby rules (full room, username
    taken, ready flags). After a successful ``save`` the joiner receives
    ``room_joined`` addressed to them, and everyone — including the joiner
    (KC-J1) — receives ``player_joined``.
    """

    _rooms: RoomRepository
    _players: PlayerRepository
    _clock: Clock
    _limiter: RateLimiter
    _realtime_gateway: RealtimeGateway
    _rules: GameRulesConfig
    _connections: ConnectionRegistry

    async def execute(self, command: JoinRoomCommand) -> object | None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)
        avatar_mode = self._parse_avatar_mode(command.avatar_mode)

        player = await self._players.find_by_id(player_id)
        if player is None:
            raise UnauthenticatedError(message="Unknown player identity")

        window_sec = 60
        decision = await self._limiter.consume(
            f"join_room:{player_id.value}",
            limit=self._rules.join_room_per_minute,
            window_sec=window_sec,
        )
        if not decision.allowed:
            raise TooManyRequestsError(
                message="Too many join attempts",
                details={
                    "limit": self._rules.join_room_per_minute,
                    "window_sec": window_sec,
                    "retry_after_sec": decision.retry_after_sec,
                },
            )

        room = await self._rooms.find_by_code_for_update(code)
        if room is None:
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )
        if room.is_waiting and room.expires_at <= self._clock.now():
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        member_ready = room.member_ready(player_id)
        if member_ready is not None and room.is_waiting:
            superseded = self._connections.add(
                code, player_id, command.connection, now=self._clock.now()
            )

            # KC-J2: duplicate join_room is idempotent — current state only,
            # no save, no repeated player_joined, no USERNAME_TAKEN noise.
            await self._send_room_joined(room, player_id)
            return superseded

        if room.is_finished:
            raise RoomClosedError(
                message="Cannot join a closed room",
                details={"room_code": code.value},
            )
        if not room.is_waiting:
            # KC-R7: a running match is reachable only through reconnect (KC-D3).
            raise InvalidRoomStateError(
                message="Cannot join room while match is in progress",
                details={"room_code": code.value, "state": room.state.value},
            )

        active = await self._rooms.find_active_by_player(player_id)
        if active is not None and active.code != code:
            raise AlreadyInRoomError(
                message="Player is already in another active room",
                details={"room_code": active.code.value},
            )

        room.add_player(
            Player(id=player.player_id, username=player.username),
            avatar_mode=avatar_mode,
        )
        member = room.members[-1]  # the member appended by the aggregate

        try:
            await self._rooms.save(room)
        except ActiveRoomConflictError as exc:
            raise AlreadyInRoomError(
                message="Player is already in another active room",
                details=exc.details,
            ) from exc

        superseded = self._connections.add(
            code, player_id, command.connection, now=self._clock.now()
        )

        await self._send_room_joined(room, player_id)
        await self._realtime_gateway.broadcast(code, mappings.player_joined(member))
        return superseded

    @staticmethod
    def _parse_avatar_mode(raw: str) -> AvatarMode:
        try:
            return AvatarMode(raw)
        except ValueError:
            raise InvalidAvatarModeError(
                message="Invalid avatar_mode",
                details={
                    "avatar_mode": raw,
                    "allowed": [mode.value for mode in AvatarMode],
                },
            ) from None

    async def _send_room_joined(self, room: Room, player_id: PlayerId) -> None:
        await self._realtime_gateway.send_to(
            room.code,
            player_id,
            mappings.room_joined(room, player_id),
        )
