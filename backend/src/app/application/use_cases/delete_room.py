from dataclasses import dataclass

from app.application.dto.commands import DeleteRoomCommand, FinishMatchCommand
from app.application.dto.realtime import RoomCloseReason
from app.application.exceptions import (
    ForbiddenError,
    RoomNotFoundError,
    UnauthenticatedError,
)
from app.application.ports import (
    Clock,
    PlayerRepository,
    RealtimeGateway,
    RoomRepository,
    StartScheduler,
)
from app.application.use_cases.finish_match import FinishMatchUseCase
from app.domain.enums import FinishReason
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteRoomUseCase:
    """Host closes the room; a running match is aborted first.

    A pending autostart deadline dies with the room (§7): ``DeleteRoom``
    (like ``SetReady`` on a non-ready transition) cancels it through
    ``start_scheduler.cancel`` before anything is torn down, so a stale
    deadline cannot outlive the record it belongs to.
    """

    _players: PlayerRepository
    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _finish_match: FinishMatchUseCase
    _autostart: StartScheduler

    async def execute(self, command: DeleteRoomCommand) -> None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

        if await self._players.find_by_id(player_id) is None:
            raise UnauthenticatedError(message="Unknown player identity")

        # decided under the room lock: a match that starts between a plain read
        # and the delete would otherwise run on, without its room
        room = await self._rooms.find_by_code_for_update(code)
        if room is None or room.is_finished:
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        if room.is_waiting and room.expires_at <= self._clock.now():
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        if room.host_player_id != player_id:
            raise ForbiddenError(
                message="Player does not have the right to perform this action",
                details={"player_id": player_id.value},
            )

        # the room is mere: its pending autostart deadline must not survive
        self._autostart.cancel(code)

        if room.is_running:
            await self._finish_match.execute(
                FinishMatchCommand(room_code=code.value, reason=FinishReason.ABORTED)
            )

        await self._rooms.delete(code)

        await self._realtime_gateway.close_room(
            code, reason=RoomCloseReason.HOST_DELETED
        )
