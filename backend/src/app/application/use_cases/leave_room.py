from dataclasses import dataclass

from app.application.dto.commands import FinishMatchCommand, LeaveRoomCommand
from app.application.dto.realtime import mappings
from app.application.ports import (
    Clock,
    RealtimeGateway,
    RoomRepository,
    StartScheduler,
)
from app.application.use_cases.finish_match import FinishMatchUseCase
from app.domain.enums import FinishReason
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaveRoomUseCase:
    """Explicit ``leave_room`` (FR-13, KC-D2).

    **Waiting lobby** — the member is removed, ``player_left {left}`` goes to
    the survivors and the pending autostart deadline is cancelled: the
    freshest roster owns the start gate (KC-S1). The room itself survives so
    the remaining player keeps it and TTL reaps an empty one (KC-R4/R6).

    **Running match** — an explicit exit is a refusal to continue, not a
    disconnect: there is no grace window and no reconnect intent, so the
    match is forfeited immediately. The loser trigger stays
    ``FinishMatchUseCase`` (single finalization owner); the opponent receives
    ``match_finished {forfeit}`` and keeps their session.

    The frame is idempotent (§2.3): an unknown/finished/expired room, a
    non-member or a repeated ``leave_room`` is a silent no-op — the WS
    handler still closes the leaver's socket with ``1000``. Leaving never
    raises application errors, so a stale duplicate cannot produce an
    ``error`` frame on a socket that is already going away.
    """

    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _finish_match: FinishMatchUseCase
    _autostart: StartScheduler

    async def execute(self, command: LeaveRoomCommand) -> None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

        room = await self._rooms.find_by_code_for_update(code)
        if room is None or room.is_finished:
            return
        if room.is_waiting and room.expires_at <= self._clock.now():
            return
        if room.member_ready(player_id) is None:
            return  # stranger or a repeated leave: quiet no-op

        if room.is_waiting:
            room.remove_member(player_id)

            await self._rooms.save(room)
            await self._realtime_gateway.broadcast(
                code, mappings.player_left(player_id, "left")
            )
            self._autostart.cancel(code)
            return

        # Explicit leave during a match: immediate forfeit, no grace window.
        await self._finish_match.execute(
            FinishMatchCommand(
                room_code=code.value,
                reason=FinishReason.FORFEIT,
                player_id=player_id.value,
            )
        )
