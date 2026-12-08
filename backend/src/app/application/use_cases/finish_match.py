from asyncio import Lock
from dataclasses import dataclass, field
from weakref import WeakValueDictionary

from app.application.dto.commands import FinishMatchCommand
from app.application.dto.realtime import mappings
from app.application.ports import (
    Clock,
    MatchRepository,
    MatchStore,
    PlayerRepository,
    RealtimeGateway,
    RoomRepository,
)
from app.domain.entities import Match
from app.domain.enums import FinishReason
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishMatchUseCase:
    """Commit a terminal result before marking the room and publishing its final frame.

    Finalizers for the same room wait for each other, including a host deletion
    racing the timer. A failed write or profile read leaves the terminal match
    in the store for the game loop to retry.
    """

    _players: PlayerRepository
    _matches: MatchRepository
    _match_store: MatchStore
    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway

    _locks: WeakValueDictionary[RoomCode, Lock] = field(
        default_factory=WeakValueDictionary, init=False, compare=False, repr=False
    )

    async def execute(self, command: FinishMatchCommand) -> None:
        player_id = PlayerId(command.player_id) if command.player_id else None
        reason = FinishReason(command.reason)
        code = RoomCode(command.room_code)

        if reason is FinishReason.FORFEIT and player_id is None:
            raise InvalidRoomStateError(
                message="FORFEIT requires the leaving player id",
                details={"room_code": command.room_code},
            )

        match = self._match_store.get(code)
        # Wait through any in-flight broadcast before a caller tears down the room.
        lock = self._locks.setdefault(code, Lock())
        async with lock:
            if match is None or self._match_store.get(code) is not match:
                return

            if not match.is_finished:
                self._finalize(match, player_id, reason)
            if match.is_ended:
                await self._matches.save(match)

            records = {
                participant.player_id: record
                for participant in match.participants
                if (record := await self._players.find_by_id(participant.player_id))
                is not None
            }
            event = mappings.match_finished(match, records)
            await self._rooms.mark_finished(code)
            self._match_store.remove(code)
            await self._realtime_gateway.broadcast(code, event)

    def _finalize(
        self,
        match: Match,
        player_id: PlayerId | None,
        reason: FinishReason,
    ) -> None:
        now = self._clock.now()
        if reason is FinishReason.FORFEIT:
            assert player_id is not None
            match.forfeit(leaving_player=player_id, now=now)
        elif reason is FinishReason.TIMER:
            match.finish_by_timer(now=now)
        else:
            match.abort(now=now)
