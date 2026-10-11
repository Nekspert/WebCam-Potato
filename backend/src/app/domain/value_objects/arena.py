from dataclasses import dataclass
from typing import final

from .position import Position


@final
@dataclass(frozen=True, slots=True)
class Arena:
    """Value object: circular arena in normalized [0,1] coordinates."""

    center: Position
    radius: float

    def contains(self, point: Position, margin: float = 0.0) -> bool:
        return self.center.distance_to(point) <= self.radius - margin

    def __repr__(self) -> str:
        return f"Arena(center={self.center!r}, radius={self.radius})"
