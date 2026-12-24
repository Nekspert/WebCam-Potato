from dataclasses import dataclass

from app.application.dto.commands import StartMatchCommand
from app.application.dto.realtime import mappings
from app.application.exceptions import RoomNotFoundError
from app.application.ports import Clock, MatchStore, RealtimeGateway, RoomRepository
from app.core.config import GameRulesConfig
from app.domain.value_objects import RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class StartMatchUseCase:
    """Match start: room WAITING → RUNNING, live match into the store, frame.

    Called by two racing triggers (2× ready via ``SetReadyUseCase`` and the
    autostart deadline, KC-S1), so it is idempotent: a live match in the
    store makes any repeat call a silent no-op. The room revision guards
    the transition before the winning match becomes visible to the ticker.
    The tick loop is not spawned
    here — the global ticker picks the match up from ``match_store``.
    """

    _rooms: RoomRepository
    _match_store: MatchStore
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _rules: GameRulesConfig

    async def execute(self, command: StartMatchCommand) -> None:
        code = RoomCode(command.room_code)

        if self._match_store.get(code) is not None:
            return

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

        match = room.start_match(now=self._clock.now())
        match.start(self._rules, now=self._clock.now())

        await self._rooms.save(room)
        if not self._match_store.put(match):
            return

        await self._realtime_gateway.broadcast(code, mappings.game_started(match))
