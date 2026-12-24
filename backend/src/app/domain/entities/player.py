from __future__ import annotations

from dataclasses import dataclass, field
from typing import final

from ..value_objects import PlayerId, Username


@final
@dataclass(slots=True)
class Player:
    """Entity: player."""

    username: Username
    id: PlayerId = field(default_factory=PlayerId.generate)

    def __post_init__(self) -> None:
        if isinstance(self.username, str):
            object.__setattr__(self, "username", Username(self.username))
        if isinstance(self.id, str):
            object.__setattr__(self, "id", PlayerId(self.id))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Player):
            return False
        return other.id == self.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Player(id={self.id!r}, username={self.username!r})"
