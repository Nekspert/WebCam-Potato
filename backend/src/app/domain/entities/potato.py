from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import final

from ..value_objects import Position, Velocity


@final
@dataclass(slots=True)
class Potato:
    """Entity: the single shared potato (authoritative physics on the server)."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    position: Position = field(default_factory=lambda: Position(0.5, 0.5))
    velocity: Velocity = field(default_factory=lambda: Velocity(0.0, 0.0))
    created_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def __post_init__(self) -> None:
        if isinstance(self.position, tuple):
            x, y = self.position
            object.__setattr__(self, "position", Position(float(x), float(y)))
        if isinstance(self.velocity, tuple):
            vx, vy = self.velocity
            object.__setattr__(self, "velocity", Velocity(float(vx), float(vy)))

    def update_position(self, position: Position) -> None:
        self.position = position

    def update_velocity(self, velocity: Velocity) -> None:
        self.velocity = velocity

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Potato):
            return False
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"Potato(id={self.id!r}, pos={self.position!r}, vel={self.velocity!r})"
