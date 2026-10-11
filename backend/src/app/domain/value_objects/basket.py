from dataclasses import dataclass
from typing import final

from .player_id import PlayerId
from .position import Position


@final
@dataclass(frozen=True, slots=True)
class Basket:
    """Value object: a player's goal zone on the arena perimeter.

    Entering a basket means its ``owner_id`` conceded a goal (see
    ``docs/game-rules.md`` §6, §8).
    """

    owner_id: PlayerId
    center: Position
    radius: float

    def __post_init__(self) -> None:
        if isinstance(self.owner_id, str):
            object.__setattr__(self, "owner_id", PlayerId(self.owner_id))

    def contains(self, point: Position) -> bool:
        return self.center.distance_to(point) <= self.radius

    def __repr__(self) -> str:
        return f"Basket(owner_id={self.owner_id!r}, center={self.center!r}, radius={self.radius})"
