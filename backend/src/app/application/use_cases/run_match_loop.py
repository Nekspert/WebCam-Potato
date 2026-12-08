from dataclasses import dataclass

from app.application.dto.commands import FinishMatchCommand
from app.application.dto.realtime import mappings
from app.application.ports import Clock, MatchStore, RealtimeGateway
from app.application.use_cases.finish_match import FinishMatchUseCase
from app.domain.entities import Match
from app.domain.events import GoalScored, MatchFinished, Respawn


@dataclass(frozen=True, slots=True, kw_only=True)
class RunMatchLoopUseCase:
    """Game loop pass over the live matches (60 Hz; ``docs/game-rules.md`` §5).

    ``execute`` runs **one pass** — the presentation lifespan paces it every
    ``1 / tick_rate`` seconds; the use case never sleeps and never spawns
    tasks. Per match on the ``MatchStore`` snapshot: guard ``is_active``
    **before any await** (the snapshot is not a lease — a forfeit/abort
    trigger may finalize the match mid-pass), then one fixed step
    ``dt = 1 / tick_rate`` — fixed timestep keeps the physics deterministic
    and CCD-safe if a pass runs late — one ``game_state`` snapshot frame
    **before** the tick's frames (§5.3: state first, then events), then the
    tick events in domain order: ``goal_scored`` → ``respawn`` → terminal.

    A ``MatchFinished`` from ``tick`` is terminal ``timer`` (the only finish
    path reachable by ticking). FinishMatch serializes finalizers per room,
    persists the result, then removes the match. A persistence failure leaves
    a finished match available for a later pass.
    """

    _match_store: MatchStore
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _finish_match: FinishMatchUseCase

    async def execute(self) -> None:
        for match in self._match_store.list():
            if self._match_store.get(match.room_code) is not match:
                continue
            if match.is_finished:
                await self._finish(match)
                continue
            if not match.is_active:
                continue

            events = match.tick(self._tick_interval(match), now=self._clock.now())

            await self._realtime_gateway.broadcast(
                match.room_code, mappings.game_state(match)
            )
            for event in events:
                if isinstance(event, GoalScored):
                    frame = mappings.goal_scored(event)
                elif isinstance(event, Respawn):
                    frame = mappings.respawn(event)
                else:  # MatchFinished — terminal timer, claimed by FinishMatch
                    assert isinstance(event, MatchFinished)
                    if self._match_store.get(match.room_code) is match:
                        await self._finish(match)
                    continue
                await self._realtime_gateway.broadcast(match.room_code, frame)

    async def _finish(self, match: Match) -> None:
        assert match.finish_reason is not None
        await self._finish_match.execute(
            FinishMatchCommand(
                room_code=match.room_code.value,
                reason=match.finish_reason.value,
                player_id=match.loser_id.value if match.loser_id else None,
            )
        )

    @staticmethod
    def _tick_interval(match: Match) -> float:
        assert match.rules is not None
        return 1.0 / match.rules.tick_rate
