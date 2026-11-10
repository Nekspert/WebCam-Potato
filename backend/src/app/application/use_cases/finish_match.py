from dataclasses import dataclass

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
    """Match finalization: registry removal, persistence, stats, frame.

    Triggered by the game loop when the timer expires (or by forfeit/abort,
    e.g. from ``DeleteRoomUseCase`` for a ``running`` room).

    The room ends with the match: ``mark_finished`` runs after the claim and
    the persistence, before the frame, so a client that reacts to
    ``match_finished`` by joining gets ``ROOM_CLOSED``, never a live lobby.
    The room record itself stays as a tombstone while sockets are attached;
    ``HandleDisconnectUseCase`` removes it when the last socket leaves.
    """

    _players: PlayerRepository
    _matches: MatchRepository
    _match_store: MatchStore
    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway

    async def execute(self, command: FinishMatchCommand) -> None:
        player_id = PlayerId(command.player_id) if command.player_id else None
        reason = FinishReason(command.reason)
        code = RoomCode(command.room_code)

        if reason is FinishReason.FORFEIT and player_id is None:
            raise InvalidRoomStateError(
                message="FORFEIT requires the leaving player id",
                details={"room_code": command.room_code},
            )

        match = self._match_store.remove(code)

        if match is None:
            return

        if not match.is_finished:
            self._finalize(match, player_id, reason)

        if match.is_ended:
            await self._matches.save(match)
            await self._apply_stats(match)

        await self._rooms.mark_finished(code)

        records = {
            participant.player_id: record
            for participant in match.participants
            if (record := await self._players.find_by_id(participant.player_id))
            is not None
        }
        event = mappings.match_finished(match, records)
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

    async def _apply_stats(self, match: Match) -> None:
        if match.draw:
            for player_id in match.player_ids:
                await self._players.update_stats(
                    player_id, wins_delta=0, losses_delta=0
                )
            return
        if match.winner_id is not None:
            await self._players.update_stats(
                match.winner_id, wins_delta=1, losses_delta=0
            )
        if match.loser_id is not None:
            await self._players.update_stats(
                match.loser_id, wins_delta=0, losses_delta=1
            )
