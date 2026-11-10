from dataclasses import dataclass

from app.application.dto.commands import SetReadyCommand, StartMatchCommand
from app.application.dto.realtime import mappings
from app.application.exceptions import RoomNotFoundError
from app.application.ports import (
    Clock,
    RealtimeGateway,
    RoomRepository,
    StartScheduler,
)
from app.application.use_cases.start_match import StartMatchUseCase
from app.core.config import GameRulesConfig
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class SetReadyUseCase:
    """Player readiness switch and the autostart deadline (KC-S1/S2).

    Serves the ``ready``/``unready`` frames. When the full composition is
    ready, a delayed StartMatch call is scheduled through ``StartScheduler``
    with delay ``rules.autostart``; any unreadiness cancels the pending
    deadline, so the freshest all-ready moment owns it (KC-S1). A duplicate
    frame is a silent no-op: no ``ready_changed`` noise and no deadline reset.
    ``StartMatchUseCase`` stays the single start owner — the deadline calls
    into it and a stale deadline loses silently; SetReady itself never starts
    a match and never spawns tasks.
    """

    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _scheduler: StartScheduler
    _start_match: StartMatchUseCase
    _rules: GameRulesConfig

    async def execute(self, command: SetReadyCommand) -> None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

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

        if not room.is_waiting:
            # contract §2.3: ready/unready after the match started → 4409,
            # with no duplicate carve-out — the client must be corrected
            raise InvalidRoomStateError(
                message="Can change readiness only before the match starts",
                details={
                    "room_code": code.value,
                    "current_state": room.state.value,
                },
            )

        if room.member_ready(player_id) == command.ready:
            return

        room.mark_ready(player_id, command.ready)

        await self._rooms.save(room)
        await self._realtime_gateway.broadcast(
            code, mappings.ready_changed(player_id, command.ready)
        )

        if room.all_ready:
            self._schedule_autostart(code)
        else:
            self._scheduler.cancel(code)

    def _schedule_autostart(self, code: RoomCode) -> None:
        self._scheduler.schedule(
            code,
            delay_seconds=float(self._rules.autostart),
            action=lambda: self._fire_deadline(code),
        )

    async def _fire_deadline(self, code: RoomCode) -> None:
        """Deadline trigger: start via the single owner; a stale one is silent."""
        try:
            await self._start_match.execute(StartMatchCommand(room_code=code.value))
        except (InvalidRoomStateError, RoomNotFoundError):
            return
