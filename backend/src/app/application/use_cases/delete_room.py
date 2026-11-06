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
)
from app.application.use_cases.finish_match import FinishMatchUseCase
from app.domain.enums import FinishReason, RoomState
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteRoomUseCase:
    """Host closes the room; a running match is aborted first."""

    _players: PlayerRepository
    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _finish_match: FinishMatchUseCase

    async def execute(self, command: DeleteRoomCommand) -> None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

        if await self._players.find_by_id(player_id) is None:
            raise UnauthenticatedError(message="Unknown player identity")

        record = await self._rooms.find_by_code(code)
        if record is None or record.status == RoomState.FINISHED:
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        if (
            record.status == RoomState.WAITING
            and record.expires_at <= self._clock.now()
        ):
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )

        if record.host_player_id != player_id:
            raise ForbiddenError(
                message="Player does not have the right to perform this action",
                details={"player_id": player_id.value},
            )

        if record.status == RoomState.RUNNING:
            await self._finish_match.execute(
                FinishMatchCommand(room_code=code.value, reason=FinishReason.ABORTED)
            )

        await self._rooms.delete(code)

        await self._realtime_gateway.close_room(
            code, reason=RoomCloseReason.HOST_DELETED
        )
