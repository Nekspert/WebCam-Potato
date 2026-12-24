from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.domain.enums import AvatarMode

if TYPE_CHECKING:
    from app.domain.entities import Player


@dataclass(slots=True)
class RoomMember:
    """Value object: room_member (hold player and game-ready state)."""

    player: Player
    ready: bool = False
    avatar_mode: AvatarMode = AvatarMode.WEBCAM

    def __post_init__(self) -> None:
        if not isinstance(self.ready, bool):
            self.ready = bool(self.ready)
        if isinstance(self.avatar_mode, str):
            self.avatar_mode = AvatarMode(self.avatar_mode)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RoomMember):
            return False
        return self.player == other.player

    def __str__(self) -> str:
        return self.player.id.value

    def __repr__(self) -> str:
        return f"RoomMember({self.player.id.value})"
