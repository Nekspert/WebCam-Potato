from dataclasses import dataclass

from app.application.dto.commands import ReconnectCommand
from app.application.dto.realtime import mappings
from app.application.exceptions import RoomNotFoundError, UnauthenticatedError
from app.application.ports import (
    Clock,
    ConnectionRegistry,
    GraceScheduler,
    MatchStore,
    PlayerRepository,
    RealtimeGateway,
    RoomRepository,
)
from app.domain.enums import RoomState
from app.domain.exceptions import InvalidRoomStateError, NotInRoomError
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class HandleReconnectUseCase:
    """Return to a live match after a dropped socket (FR-19, KC-D3, KC-SYNC1).

    Only a ``running`` room with a live ``Match`` can be resumed. A lobby is
    re-entered through ``join_room`` instead (KC-R7 keeps the two paths apart).

    Order: identity, then the room record (missing, finished or expired →
    ``ROOM_NOT_FOUND``; lobby → ``INVALID_ROOM_STATE``; not a member →
    ``NOT_IN_ROOM``), then the live match. The live-match check and the
    registration run without an ``await`` between them, so a match that
    finishes meanwhile cannot be joined half-way.

    The connection is registered before the grace deadline is cancelled. A
    deadline that fires in between would see the player back in the registry
    and do nothing; the reverse order could forfeit a player who just returned.

    Frames: ``match_resumed`` goes to the whole room, because the opponent
    received ``player_disconnected`` and needs the resolution too. The
    returning socket additionally gets the layout (``game_started``, same
    ``match_id``) and a fresh snapshot (``game_state``), so it can render
    without waiting for the next tick.

    Returns the connection this one superseded, if any. The registry gives
    the slot to the new socket; presentation closes the old one with ``1000``
    and no error frame, and its later close callback is a no-op (identity
    guard in ``HandleDisconnectUseCase``).
    """

    _rooms: RoomRepository
    _players: PlayerRepository
    _match_store: MatchStore
    _connections: ConnectionRegistry
    _grace: GraceScheduler
    _clock: Clock
    _realtime_gateway: RealtimeGateway

    async def execute(self, command: ReconnectCommand) -> object | None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

        if await self._players.find_by_id(player_id) is None:
            raise UnauthenticatedError(message="Unknown player identity")

        record = await self._rooms.find_by_code(code)
        if record is None or record.status is RoomState.FINISHED:
            raise RoomNotFoundError(
                message="Room not found", details={"room_code": code.value}
            )
        if record.status is RoomState.WAITING:
            if record.expires_at <= self._clock.now():
                raise RoomNotFoundError(
                    message="Room not found", details={"room_code": code.value}
                )
            raise InvalidRoomStateError(
                message="Lobby is not a match: use join_room",
                details={"room_code": code.value, "state": record.status.value},
            )
        if player_id not in {player.player_id for player in record.players}:
            raise NotInRoomError(
                message="Player is not a member of this room",
                details={"room_code": code.value, "player_id": player_id.value},
            )

        match = self._match_store.get(code)
        if match is None or not match.is_active:
            raise RoomNotFoundError(
                message="No live match to resume",
                details={"room_code": code.value},
            )

        superseded = self._connections.add(
            code, player_id, command.connection, now=self._clock.now()
        )
        self._grace.cancel(code)

        await self._realtime_gateway.broadcast(
            code, mappings.match_resumed(record.players)
        )
        await self._realtime_gateway.send_to(
            code, player_id, mappings.game_started(match)
        )
        await self._realtime_gateway.send_to(
            code, player_id, mappings.game_state(match)
        )

        return superseded
