from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class Velocity:
    """Value object: 2D velocity."""

    vx: float
    vy: float

    def __repr__(self) -> str:
        return f"Velocity(vx={self.vx}, vy={self.vy})"
