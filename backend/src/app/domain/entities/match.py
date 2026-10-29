from __future__ import annotations

import datetime as dt
import math
import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, final

from app.core.config import GameRulesConfig

from ..enums import CursorInputResult, FinishReason, MatchState
from ..events import GoalScored, MatchFinished, Respawn
from ..exceptions import InvalidRoomStateError
from ..services.physics import advance_potato
from ..value_objects import (
    Geometry,
    MatchId,
    MatchParticipant,
    PlayerId,
    Position,
    RoomCode,
    Velocity,
)
from .cursor import Cursor
from .player import Player
from .potato import Potato

if TYPE_CHECKING:
    from .room import Room


def _require_aware_utc(now: dt.datetime) -> dt.datetime:
    """Normalize an injected instant, rejecting naive datetimes.

    ``Match`` never reads the system clock: the application ``Clock`` owns the
    wall-clock instant. Keeping every timestamp aware and in UTC makes the
    persisted values and the values sent to the frontend unambiguous.
    """

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")
    return now.astimezone(dt.UTC)


@final
@dataclass(slots=True)
class Match:
    """
    Aggregate root: one authoritative 1v1 match.

    Rules and behaviour are specified in ``docs/game-rules.md``. Consequences
    (``game_state``, goals, finish) are emitted as domain events from
    ``tick``/``forfeit``/``abort``; broadcasting is an outer-layer concern.

    Wall-clock metadata (``created_at``, ``started_at``, ``ended_at``) is
    injected by the caller on every entry point. The simulation itself is
    driven by ``tick(dt)``/``elapsed_sec``, so the authoritative clock shared
    with the frontend is ``seq`` + ``t``, not the server clock.
    """

    room_code: RoomCode
    match_id: MatchId = field(default_factory=MatchId.generate)
    participants: list[MatchParticipant] = field(default_factory=list)
    state: MatchState = field(default_factory=lambda: MatchState.WAITING)
    rules: GameRulesConfig | None = None
    geometry: Geometry | None = None
    potato: Potato = field(default_factory=Potato)
    cursors: list[Cursor] = field(default_factory=list)
    score: dict[PlayerId, int] = field(default_factory=dict)
    seq: int = 0
    elapsed_sec: float = 0.0
    respawn_remaining_sec: float = 0.0
    started_at: dt.datetime | None = None
    ended_at: dt.datetime | None = None
    winner_id: PlayerId | None = None
    loser_id: PlayerId | None = None
    finish_reason: FinishReason | None = None
    draw: bool = False
    created_at: dt.datetime = field(kw_only=True)
    _rng: random.Random = field(
        default_factory=random.Random, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        if isinstance(self.match_id, str):
            self.match_id = MatchId(self.match_id)
        if isinstance(self.room_code, str):
            self.room_code = RoomCode(self.room_code)
        if isinstance(self.winner_id, str):
            self.winner_id = PlayerId(self.winner_id)
        if isinstance(self.loser_id, str):
            self.loser_id = PlayerId(self.loser_id)
        self.created_at = _require_aware_utc(self.created_at)

    @classmethod
    def create_from_room(cls, room: Room, *, now: dt.datetime) -> Match:
        if not room.is_waiting:
            raise InvalidRoomStateError(
                message="Cannot create match from non-waiting room",
                details={"room_code": str(room.code), "state": room.state.value},
            )
        if room.player_count < room.max_players:
            raise InvalidRoomStateError(
                message=f"Cannot create match: need {room.max_players} players",
                details={
                    "room_code": str(room.code),
                    "player_count": room.player_count,
                },
            )

        return cls(
            room_code=room.code,
            participants=[
                MatchParticipant(
                    player=Player(
                        id=member.player.id,
                        username=member.player.username,
                    ),
                    avatar_mode=member.avatar_mode,
                )
                for member in room.members
            ],
            state=MatchState.WAITING,
            created_at=_require_aware_utc(now),
        )

    @property
    def is_waiting(self) -> bool:
        return self.state == MatchState.WAITING

    @property
    def is_active(self) -> bool:
        return self.state == MatchState.ACTIVE

    @property
    def is_ended(self) -> bool:
        return self.state == MatchState.ENDED

    @property
    def is_aborted(self) -> bool:
        return self.state == MatchState.ABORTED

    @property
    def is_finished(self) -> bool:
        return self.state in (MatchState.ENDED, MatchState.ABORTED)

    @property
    def is_respawning(self) -> bool:
        return self.respawn_remaining_sec > 0.0

    @property
    def players(self) -> list[Player]:
        """Players in match order; avatar modes live in ``participants``."""

        return [participant.player for participant in self.participants]

    @property
    def player_ids(self) -> list[PlayerId]:
        return [participant.player_id for participant in self.participants]

    @property
    def remaining_sec(self) -> float:
        if self.rules is None:
            return 0.0
        return max(0.0, self.rules.match_duration - self.elapsed_sec)

    @property
    def is_time_over(self) -> bool:
        return self.rules is not None and self.elapsed_sec >= self.rules.match_duration

    @staticmethod
    def convert_to_player_id(value: Player | PlayerId | str) -> PlayerId:
        if isinstance(value, PlayerId):
            return value
        if isinstance(value, str):
            return PlayerId(value)
        if isinstance(value, Player):
            return value.id
        raise ValueError(
            "PlayerId must be a valid string, Player instance or PlayerId instance"
        )

    def start(self, rules: GameRulesConfig, *, now: dt.datetime) -> None:
        """Turn a WAITING match into an ACTIVE one (``docs/game-rules.md`` §4)."""

        if not self.is_waiting:
            raise InvalidRoomStateError(
                message=f"Can start match only from {MatchState.WAITING.name} state",
                details={"current_state": self.state.value},
            )
        if len(self.participants) < rules.max_players:
            raise InvalidRoomStateError(
                message=f"Cannot start match: need {rules.max_players} players",
                details={"player_count": len(self.participants)},
            )

        started_at = _require_aware_utc(now)
        self.rules = rules
        self._rng = random.Random(rules.rng_seed)
        self.geometry = Geometry.for_players(
            self.player_ids,
            arena_radius=rules.arena_radius,
            basket_radius=rules.basket_radius,
            ball_radius=rules.potato_radius,
            cursor_radius=rules.cursor_radius,
        )
        self.cursors = [
            Cursor(
                player_id=player_id, position=self._initial_cursor_position(player_id)
            )
            for player_id in self.player_ids
        ]
        self.score = {player_id: 0 for player_id in self.player_ids}

        self.seq = 0
        self.elapsed_sec = 0.0
        self.respawn_remaining_sec = 0.0
        self.started_at = started_at
        self.ended_at = None
        self.winner_id = None
        self.loser_id = None
        self.finish_reason = None
        self.draw = False

        self._spawn_potato()
        self.state = MatchState.ACTIVE

    def apply_cursor_input(
        self,
        player_id: Player | PlayerId | str,
        x: float,
        y: float,
        *,
        now: dt.datetime,
    ) -> CursorInputResult:
        """Validate and apply one ``cursor_move`` sample (``docs/game-rules.md`` §10)."""

        if not self.is_active:
            return CursorInputResult.NOT_IN_MATCH

        target = self.convert_to_player_id(player_id)
        cursor = next((item for item in self.cursors if item.player_id == target), None)
        if cursor is None:
            return CursorInputResult.UNKNOWN_PLAYER

        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            return CursorInputResult.OUT_OF_RANGE

        assert self.rules is not None
        moment = _require_aware_utc(now)
        new_position = Position(float(x), float(y))

        if cursor.last_input_at is None:
            cursor.move_to(new_position, elapsed=0.0, now=moment)
            return CursorInputResult.ACCEPTED

        elapsed = (moment - cursor.last_input_at).total_seconds()
        if elapsed < 1.0 / self.rules.cursor_rate_limit:
            return CursorInputResult.RATE_LIMITED
        if elapsed <= 0.0:
            return CursorInputResult.RATE_LIMITED

        speed = cursor.position.distance_to(new_position) / elapsed
        if speed > self.rules.cursor_max_speed:
            return CursorInputResult.TELEPORT

        cursor.move_to(new_position, elapsed=elapsed, now=moment)
        return CursorInputResult.ACCEPTED

    def tick(
        self, dt: float, *, now: dt.datetime
    ) -> list[GoalScored | Respawn | MatchFinished]:
        """Advance the simulation by ``dt`` seconds; see ``docs/game-rules.md`` §5."""

        if not self.is_active or self.rules is None or self.geometry is None:
            raise InvalidRoomStateError(
                message="Can tick only in ACTIVE state",
                details={"current_state": self.state.value},
            )

        now = _require_aware_utc(now)
        rules = self.rules
        events: list[GoalScored | Respawn | MatchFinished] = []
        self.seq += 1
        self.elapsed_sec += dt

        if self.is_respawning:
            self.respawn_remaining_sec = max(0.0, self.respawn_remaining_sec - dt)
            if self.respawn_remaining_sec <= 0.0:
                self._spawn_potato()
        else:
            position, velocity = advance_potato(
                self.potato.position,
                self.potato.velocity,
                dt,
                cursors=[(cursor.position, cursor.velocity) for cursor in self.cursors],
                arena_center=self.geometry.arena.center,
                arena_radius=self.geometry.arena.radius,
                potato_radius=rules.potato_radius,
                cursor_radius=rules.cursor_radius,
                wall_restitution=rules.wall_restitution,
                cursor_bounce_transfer=rules.cursor_bounce_transfer,
                min_speed=rules.potato_base_speed,
                max_speed=rules.potato_max_speed,
            )
            self.potato.update_position(position)
            self.potato.update_velocity(velocity)

            basket = self._basket_hit(position)
            if basket is not None:
                conceded_by = basket.owner_id
                self.score[conceded_by] = self.score.get(conceded_by, 0) + 1
                scored_by = next(pid for pid in self.player_ids if pid != conceded_by)
                events.append(
                    GoalScored(
                        scored_by=scored_by,
                        conceded_by=conceded_by,
                        score=self._scores(),
                    )
                )
                self._begin_respawn()
                events.append(
                    Respawn(
                        potato=self.geometry.arena.center,
                        delay_ms=rules.respawn_delay_ms,
                    )
                )

        if self.is_time_over:
            events.append(self.finish_by_timer(now=now))

        return events

    def finish_by_timer(self, *, now: dt.datetime) -> MatchFinished:
        """End at ``timer = 0``; winner = fewer conceded, equal = draw (§9)."""

        if not self.is_active:
            raise InvalidRoomStateError(
                message=f"Can finish by timer only in {MatchState.ACTIVE.name} state",
                details={"current_state": self.state.value},
            )

        scores = self._scores()
        distinct = set(scores.values())
        if len(distinct) <= 1:
            return self._finalize(
                FinishReason.TIMER,
                winner_id=None,
                loser_id=None,
                draw=True,
                now=now,
            )

        min_score = min(scores.values())
        max_score = max(scores.values())
        winner_id = next(pid for pid, value in scores.items() if value == min_score)
        loser_id = next(pid for pid, value in scores.items() if value == max_score)
        return self._finalize(
            FinishReason.TIMER,
            winner_id=winner_id,
            loser_id=loser_id,
            draw=False,
            now=now,
        )

    def timeout(self, *, now: dt.datetime) -> MatchFinished:
        """Backwards-friendly alias for ``finish_by_timer``."""

        return self.finish_by_timer(now=now)

    def forfeit(
        self,
        leaving_player: Player | PlayerId | str,
        *,
        now: dt.datetime,
    ) -> MatchFinished:
        """Opponent left / heartbeat timeout: the other player wins (§11)."""

        if not self.is_active:
            raise InvalidRoomStateError(
                message=f"Can forfeit only in {MatchState.ACTIVE.name} state",
                details={"current_state": self.state.value},
            )

        leaver = self.convert_to_player_id(leaving_player)
        if leaver not in self.player_ids:
            raise InvalidRoomStateError(
                message="Leaving player is not part of this match",
                details={"player_id": str(leaver)},
            )

        winner_id = next(pid for pid in self.player_ids if pid != leaver)
        return self._finalize(
            FinishReason.FORFEIT,
            winner_id=winner_id,
            loser_id=leaver,
            draw=False,
            now=now,
        )

    def abort(self, *, now: dt.datetime) -> MatchFinished | None:
        """Both players left / host closed the room: no result, not persisted (§11)."""

        if self.is_finished:
            return None
        return self._finalize(
            FinishReason.ABORTED,
            winner_id=None,
            loser_id=None,
            draw=False,
            now=now,
        )

    def to_game_state(self) -> dict:
        """Serialize the current tick for the ``game_state`` event (``§2.6``)."""

        avatar_modes = {
            participant.player_id: participant.avatar_mode.value
            for participant in self.participants
        }
        return {
            "seq": self.seq,
            "t": round(self.elapsed_sec, 3),
            "players": [
                {
                    "player_id": str(cursor.player_id),
                    "x": cursor.position.x,
                    "y": cursor.position.y,
                    "avatar_mode": avatar_modes[cursor.player_id],
                }
                for cursor in self.cursors
            ],
            "potato": {
                "x": self.potato.position.x,
                "y": self.potato.position.y,
                "vx": self.potato.velocity.vx,
                "vy": self.potato.velocity.vy,
            },
            "score": {str(pid): value for pid, value in self._scores().items()},
            "remaining_sec": round(self.remaining_sec, 3),
        }

    def _finalize(
        self,
        reason: FinishReason,
        *,
        winner_id: PlayerId | None,
        loser_id: PlayerId | None,
        draw: bool,
        now: dt.datetime,
    ) -> MatchFinished:
        if self.is_finished:
            raise InvalidRoomStateError(
                message="Cannot finish already finished match",
                details={"current_state": self.state.value},
            )

        ended_at = _require_aware_utc(now)
        self.state = (
            MatchState.ABORTED if reason is FinishReason.ABORTED else MatchState.ENDED
        )
        self.finish_reason = reason
        self.winner_id = winner_id
        self.loser_id = loser_id
        self.draw = draw
        self.ended_at = ended_at
        self.respawn_remaining_sec = 0.0

        return MatchFinished(
            match_id=self.match_id,
            reason=reason,
            score=self._scores(),
            winner_id=winner_id,
            loser_id=loser_id,
            draw=draw,
        )

    def _scores(self) -> dict[PlayerId, int]:
        return {
            player_id: self.score.get(player_id, 0) for player_id in self.player_ids
        }

    def _basket_hit(self, position: Position):
        assert self.geometry is not None
        for sector in self.geometry.sectors:
            if sector.basket.contains(position):
                return sector.basket
        return None

    def _initial_cursor_position(self, player_id: PlayerId) -> Position:
        assert self.geometry is not None
        sector = self.geometry.sector_for(player_id)
        assert sector is not None
        mid_angle = (sector.start_angle_deg + sector.end_angle_deg) / 2.0
        radians = math.radians(mid_angle)
        arena = self.geometry.arena
        reach = arena.radius * 0.55
        return Position(
            arena.center.x + reach * math.cos(radians),
            arena.center.y + reach * math.sin(radians),
        )

    def _spawn_potato(self) -> None:
        assert self.geometry is not None and self.rules is not None
        angle = self._rng.uniform(0.0, 2.0 * math.pi)
        speed = self.rules.potato_base_speed
        self.potato.update_position(self.geometry.arena.center)
        self.potato.update_velocity(
            Velocity(math.cos(angle) * speed, math.sin(angle) * speed)
        )
        self.respawn_remaining_sec = 0.0

    def _begin_respawn(self) -> None:
        assert self.rules is not None and self.geometry is not None
        self.potato.update_position(self.geometry.arena.center)
        self.potato.update_velocity(Velocity(0.0, 0.0))
        self.respawn_remaining_sec = self.rules.respawn_delay_ms / 1000.0

    def __repr__(self) -> str:
        return (
            f"Match(id={self.match_id!r}, "
            f"room={self.room_code!r}, "
            f"state={self.state.value!r}, "
            f"participants={len(self.participants)}, "
            f"score={ {str(k): v for k, v in self.score.items()} })"
        )
