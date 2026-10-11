import math
from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class Velocity:
    """Value object: 2D velocity."""

    vx: float
    vy: float

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    def __add__(self, other: "Velocity") -> "Velocity":
        if not isinstance(other, Velocity):
            return NotImplemented
        return Velocity(self.vx + other.vx, self.vy + other.vy)

    def __mul__(self, scalar: float) -> "Velocity":
        if not isinstance(scalar, (int, float)):
            return NotImplemented
        return Velocity(self.vx * scalar, self.vy * scalar)

    __rmul__ = __mul__

    def __repr__(self) -> str:
        return f"Velocity(vx={self.vx}, vy={self.vy})"
