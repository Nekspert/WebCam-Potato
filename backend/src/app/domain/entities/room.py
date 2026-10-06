from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import final

from .player import Player
from ..enums import RoomState
from ..exceptions import InvalidRoomStateError, RoomClosedError, RoomFullError, UsernameTakenError
from ..value_objects import RoomCode, Username


@final
@dataclass(slots=True)
class Room:
    """Entity: room."""

    code: RoomCode = field(default_factory=RoomCode.generate)
    players: list[Player] = field(default_factory=list)
    state: RoomState = field(default_factory=lambda: RoomState.WAITING)
    max_players: int = 2
    created_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))
    current_match_id: str | None = None

    def __post_init__(self) -> None:
        if self.max_players < 2:
            raise ValueError("max_players must be >= 2")
        if isinstance(self.code, str):
            self.code = RoomCode(self.code)

    @property
    def is_waiting(self) -> bool:
        return self.state == RoomState.WAITING

    @property
    def is_in_match(self) -> bool:
        return self.state == RoomState.IN_MATCH

    @property
    def is_closed(self) -> bool:
        return self.state == RoomState.CLOSED

    @property
    def is_full(self) -> bool:
        return len(self.players) >= self.max_players

    @property
    def player_count(self) -> int:
        return len(self.players)

    def has_player_by_username(self, username: Username | str) -> bool:
        normalized = username if isinstance(username, Username) else Username(username)
        return any(player.username == normalized for player in self.players)

    def get_player_by_username(self, username: Username | str) -> Player | None:
        normalized = username if isinstance(username, Username) else Username(username)
        for player in self.players:
            if player.username == normalized:
                return player
        return None

    def add_player(self, player: Player) -> None:
        if self.is_closed:
            raise RoomClosedError(
                message="Cannot join a closed room",
                details={"room_code": str(self.code)},
            )
        if self.is_in_match:
            raise InvalidRoomStateError(
                message="Cannot join room while match is in progress",
                details={"room_code": str(self.code), "state": self.state.value},
            )
        if self.has_player_by_username(player.username):
            raise UsernameTakenError(
                message=f"Username '{player.username.value}' is already taken in this room",
                details={"room_code": str(self.code), "username": player.username.value},
            )
        if self.is_full:
            raise RoomFullError(
                message=f"Room is full ({self.max_players}/{self.max_players})",
                details={"room_code": str(self.code), "max_players": self.max_players},
            )
        self.players.append(player)

    def start_match(self) -> "Match":
        from app.domain.entities.match import Match

        if not self.is_waiting:
            raise InvalidRoomStateError(
                message="Can start match only from WAITING state",
                details={"room_code": str(self.code), "current_state": self.state.value},
            )
        if self.player_count < self.max_players:
            raise InvalidRoomStateError(
                message=f"Need exactly {self.max_players} players to start match",
                details={"room_code": str(self.code), "player_count": self.player_count, "required": self.max_players},
            )

        match = Match.create_from_room(self)
        self.state = RoomState.IN_MATCH
        self.current_match_id = match.match_id.value

        return match

    def close(self) -> None:
        if self.is_closed:
            return
        self.state = RoomState.CLOSED
        self.current_match_id = None

    def remove_player(self, player: Player) -> None:
        self.players = [p for p in self.players if p.id != player.id]
        if self.is_in_match:
            self.close()

    def __repr__(self) -> str:
        return (
            f"Room(code={self.code}, "
            f"player_count={self.player_count}, "
            f"state={self.state}, "
            f"max_players={self.max_players})"
        )
