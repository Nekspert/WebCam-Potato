from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class Position:
    """Value object: 2D position."""

    x: float
    y: float

    def __add__(self, other: "Position") -> "Position":
        if not isinstance(other, Position):
            return NotImplemented
        return Position(self.x + other.x, self.y + other.y)

    def __repr__(self) -> str:
        return f"Position(x={self.x}, y={self.y})"
