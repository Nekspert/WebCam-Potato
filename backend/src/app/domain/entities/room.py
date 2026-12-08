from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, final

from ..enums import AvatarMode, RoomState
from ..exceptions import (
    InvalidRoomStateError,
    NotInRoomError,
    RoomClosedError,
    RoomFullError,
    UsernameTakenError,
)
from ..value_objects import PlayerId, RoomCode, RoomMember, Username
from .player import Player

if TYPE_CHECKING:
    from .match import Match


@final
@dataclass(slots=True)
class Room:
    """Entity: room."""

    host_player_id: PlayerId
    code: RoomCode = field(default_factory=RoomCode.generate)
    members: list[RoomMember] = field(default_factory=list)
    state: RoomState = field(default_factory=lambda: RoomState.WAITING)
    max_players: int = 2
    created_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))
    expires_at: dt.datetime = field(kw_only=True)
    current_match_id: str | None = None
    revision: int = field(default=0, compare=False, repr=False, kw_only=True)

    @classmethod
    def create(
        cls,
        player: Player,
        *,
        avatar_mode: AvatarMode,
        ttl: dt.timedelta,
        code: RoomCode | None = None,
        created_at: dt.datetime | None = None,
        max_players: int = 2,
    ) -> Room:
        created = created_at if created_at is not None else dt.datetime.now(dt.UTC)

        return cls(
            host_player_id=player.id,
            code=code if code is not None else RoomCode.generate(),
            members=[RoomMember(player=player, ready=False, avatar_mode=avatar_mode)],
            max_players=max_players,
            created_at=created,
            expires_at=created + ttl,
        )

    def __post_init__(self) -> None:
        if self.max_players < 2:
            raise ValueError("max_players must be >= 2")
        if self.expires_at < self.created_at:
            raise ValueError("expires_at must not precede created_at")
        if isinstance(self.code, str):
            self.code = RoomCode(self.code)
        if isinstance(self.host_player_id, str):
            self.host_player_id = PlayerId(self.host_player_id)

    @property
    def players(self) -> list[Player]:
        return [m.player for m in self.members]

    @property
    def is_waiting(self) -> bool:
        return self.state == RoomState.WAITING

    @property
    def is_running(self) -> bool:
        return self.state == RoomState.RUNNING

    @property
    def is_finished(self) -> bool:
        return self.state == RoomState.FINISHED

    @property
    def is_full(self) -> bool:
        return len(self.members) >= self.max_players

    @property
    def all_ready(self) -> bool:
        """Full composition with every member ready (the KC-S1 start gate)."""
        return self.is_full and all(member.ready for member in self.members)

    def member_ready(self, player_id: PlayerId) -> bool | None:
        """Readiness of a member; ``None`` when the player is not a member."""
        member = next(
            (m for m in self.members if m.player.id == player_id),
            None,
        )
        return member.ready if member is not None else None

    @property
    def player_count(self) -> int:
        return len(self.members)

    def is_host(self, player_id: PlayerId) -> bool:
        return self.host_player_id == player_id

    def mark_ready(self, player_id: PlayerId, ready: bool) -> None:
        if not self.is_waiting:
            raise InvalidRoomStateError(
                message="Can change readiness only in WAITING state",
                details={
                    "room_code": str(self.code),
                    "current_state": self.state.value,
                },
            )
        member = next(
            (m for m in self.members if m.player.id == player_id),
            None,
        )
        if member is None:
            raise NotInRoomError(
                message="Cannot change readiness of a player who is not in the room",
                details={"room_code": str(self.code), "player_id": player_id.value},
            )
        member.ready = ready

    def has_player_by_username(self, username: Username | str) -> bool:
        normalized = username if isinstance(username, Username) else Username(username)
        return any(member.player.username == normalized for member in self.members)

    def get_player_by_username(self, username: Username | str) -> Player | None:
        normalized = username if isinstance(username, Username) else Username(username)
        for member in self.members:
            if member.player.username == normalized:
                return member.player
        return None

    def add_player(self, player: Player, *, avatar_mode: AvatarMode) -> None:
        if self.is_finished:
            raise RoomClosedError(
                message="Cannot join a closed room",
                details={"room_code": str(self.code)},
            )
        if self.is_running:
            raise InvalidRoomStateError(
                message="Cannot join room while match is in progress",
                details={"room_code": str(self.code), "state": self.state.value},
            )
        if self.has_player_by_username(player.username):
            raise UsernameTakenError(
                message=f"Username '{player.username.value}' is already taken in this room",
                details={
                    "room_code": str(self.code),
                    "username": player.username.value,
                },
            )
        if self.is_full:
            raise RoomFullError(
                message=f"Room is full ({self.max_players}/{self.max_players})",
                details={"room_code": str(self.code), "max_players": self.max_players},
            )
        self.members.append(
            RoomMember(player=player, ready=False, avatar_mode=avatar_mode)
        )

    def start_match(self, *, now: dt.datetime) -> Match:
        from app.domain.entities.match import Match

        if not self.is_waiting:
            raise InvalidRoomStateError(
                message="Can start match only from WAITING state",
                details={
                    "room_code": str(self.code),
                    "current_state": self.state.value,
                },
            )
        if self.player_count < self.max_players:
            raise InvalidRoomStateError(
                message=f"Need exactly {self.max_players} players to start match",
                details={
                    "room_code": str(self.code),
                    "player_count": self.player_count,
                    "required": self.max_players,
                },
            )
        not_ready = [
            member.player.id.value for member in self.members if not member.ready
        ]
        if not_ready:
            raise InvalidRoomStateError(
                message="Cannot start match until all players are ready",
                details={
                    "room_code": str(self.code),
                    "not_ready_player_ids": not_ready,
                },
            )

        match = Match.create_from_room(self, now=now)
        self.state = RoomState.RUNNING
        self.current_match_id = match.match_id.value

        return match

    def close(self) -> None:
        if self.is_finished:
            return
        self.state = RoomState.FINISHED
        self.current_match_id = None

    def remove_player(self, player: Player) -> None:
        if not self.is_waiting:
            raise InvalidRoomStateError(
                message="Can remove a player only in WAITING state",
                details={
                    "room_code": str(self.code),
                    "current_state": self.state.value,
                },
            )
        self.members = [p for p in self.members if p.player.id != player.id]

    def remove_member(self, player_id: PlayerId) -> None:
        """Remove a member by id (WAITING only); a stranger raises."""
        member = next(
            (m for m in self.members if m.player.id == player_id),
            None,
        )
        if member is None:
            raise NotInRoomError(
                message="Cannot remove a player who is not in the room",
                details={"room_code": str(self.code), "player_id": player_id.value},
            )
        self.remove_player(member.player)

    def __repr__(self) -> str:
        return (
            f"Room(code={self.code}, "
            f"player_count={self.player_count}, "
            f"state={self.state}, "
            f"max_players={self.max_players})"
        )
