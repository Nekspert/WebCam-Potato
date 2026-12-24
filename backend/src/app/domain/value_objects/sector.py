from dataclasses import dataclass
from typing import final

from .basket import Basket
from .player_id import PlayerId


@final
@dataclass(frozen=True, slots=True)
class Sector:
    """Value object: a player's slice of the arena plus their basket.

    Angles are degrees clockwise from +x with ``y`` pointing down (screen
    convention); see ``docs/game-rules.md`` §2.
    """

    player_id: PlayerId
    start_angle_deg: float
    end_angle_deg: float
    basket: Basket

    def __post_init__(self) -> None:
        if isinstance(self.player_id, str):
            object.__setattr__(self, "player_id", PlayerId(self.player_id))

    def __repr__(self) -> str:
        return (
            f"Sector(player_id={self.player_id!r}, "
            f"angles=({self.start_angle_deg}, {self.end_angle_deg}))"
        )
