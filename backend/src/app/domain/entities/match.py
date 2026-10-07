from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import final

from .player import Player
from .potato import Potato
from ..enums import MatchState
from ..exceptions import InvalidRoomStateError
from ..value_objects import MatchId, PlayerId, RoomCode


@final
@dataclass(slots=True)
class Match:
    room_code: RoomCode
    match_id: MatchId = field(default_factory=MatchId.generate)
    players: list[Player] = field(default_factory=list)
    potato: Potato = field(default_factory=Potato)
    state: MatchState = field(default_factory=lambda: MatchState.WAITING)
    holder_id: PlayerId | None = None
    round_started_at: dt.datetime | None = None
    round_duration_sec: int = 60
    expires_at: dt.datetime | None = None
    winner_id: PlayerId | None = None
    loser_id: PlayerId | None = None
    created_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))
    ended_at: dt.datetime | None = None

    def __post_init__(self) -> None:
        if isinstance(self.match_id, str):
            self.match_id = MatchId(self.match_id)
        if isinstance(self.room_code, str):
            self.room_code = RoomCode(self.room_code)
        if isinstance(self.holder_id, str):
            self.holder_id = PlayerId(self.holder_id)
        if isinstance(self.winner_id, str):
            self.winner_id = PlayerId(self.winner_id)
        if isinstance(self.loser_id, str):
            self.loser_id = PlayerId(self.loser_id)

        if self.holder_id is not None:
            self.potato.set_holder(self.holder_id)
        else:
            self.potato.clear_holder()

    @classmethod
    def create_from_room(cls, room: "Room") -> "Match":
        if room.player_count < room.max_players:
            raise InvalidRoomStateError(
                message=f"Cannot create match: need {room.max_players} players",
                details={"room_code": str(room.code), "player_count": room.player_count},
            )
        if not room.is_waiting:
            raise InvalidRoomStateError(
                message="Cannot create match from non-waiting room",
                details={"room_code": str(room.code), "state": room.state.value},
            )

        return cls(room_code=room.code, players=list(room.players), state=MatchState.WAITING)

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

    @staticmethod
    def convert_to_player_id(value: Player | PlayerId | str) -> PlayerId:
        if not isinstance(value, PlayerId):
            if isinstance(value, str):
                player_id = PlayerId(value)
            elif isinstance(value, Player):
                player_id = value.id
            else:
                raise ValueError("PlayerId must be a valid string, Player instance or PlayerId instance")
        else:
            player_id = value
        return player_id

    def start_round(self, starter: Player | PlayerId | str | None = None) -> None:
        if not self.is_waiting:
            raise InvalidRoomStateError(
                message=f"Can start round only from {MatchState.WAITING.name} state",
                details={"current_state": self.state.value},
            )
        now = dt.datetime.now(dt.UTC)
        expires = now + dt.timedelta(seconds=self.round_duration_sec)

        if not isinstance(starter, PlayerId):
            if isinstance(starter, str):
                starter_id = PlayerId(starter)
            elif isinstance(starter, Player):
                starter_id = starter.id
            else:
                starter_id = self.players[0].id
        else:
            starter_id = starter

        self.holder_id = starter_id
        self.potato.set_holder(starter_id)

        self.state = MatchState.ACTIVE
        self.round_started_at = now
        self.expires_at = expires

        self.ended_at = None
        self.winner_id = None
        self.loser_id = None

    def pass_potato(self, from_player: Player | PlayerId | str, to_player: Player | PlayerId | str) -> None:
        if not self.is_active:
            raise InvalidRoomStateError(
                message="Can pass potato only in ACTIVE state",
                details={"current_state": self.state.value},
            )

        from_id = self.convert_to_player_id(from_player)
        to_id = self.convert_to_player_id(to_player)

        if self.holder_id != from_id:
            raise InvalidRoomStateError(
                message="Only current holder can pass the potato",
                details={"current_holder": str(self.holder_id) if self.holder_id else None, "from": str(from_id)},
            )

        if from_id == to_id:
            raise InvalidRoomStateError(
                message="Cannot pass potato to self",
                details={"player_id": str(from_id)},
            )

        self.holder_id = to_id
        self.potato.set_holder(to_id)

    def end_match(self, winner: Player | PlayerId | str, loser: Player | PlayerId | str) -> None:
        if self.is_finished:
            raise InvalidRoomStateError(
                message="Cannot end already finished match",
                details={"current_state": self.state.value},
            )

        winner_id = self.convert_to_player_id(winner)
        loser_id = self.convert_to_player_id(loser)

        self.state = MatchState.ENDED

        self.winner_id = winner_id
        self.loser_id = loser_id

        self.ended_at = dt.datetime.now(dt.UTC)
        self.expires_at = None

        self.potato.clear_holder()
        self.holder_id = None

    def abort(self) -> None:
        if self.is_finished:
            return

        self.state = MatchState.ABORTED

        self.ended_at = dt.datetime.now(dt.UTC)
        self.expires_at = None

        self.potato.clear_holder()
        self.holder_id = None

        self.winner_id = None
        self.loser_id = None

    def timeout(self) -> None:
        if not self.is_active:
            raise InvalidRoomStateError(
                message=f"Can timeout only in {MatchState.ACTIVE} state",
                details={"current_state": self.state.value},
            )

        self.state = MatchState.ABORTED

        self.ended_at = dt.datetime.now(dt.UTC)
        self.expires_at = None

        self.potato.clear_holder()
        self.holder_id = None

    def __repr__(self) -> str:
        return (
            f"Match(id={self.match_id!r}, "
            f"room={self.room_code!r}, "
            f"state={self.state.value!r}, "
            f"players={len(self.players)})"
        )
