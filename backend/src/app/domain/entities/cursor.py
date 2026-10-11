from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import final

from ..value_objects import PlayerId, Position, Velocity


@final
@dataclass(slots=True)
class Cursor:
    """Entity: a player's cursor (authoritative position lives on the server).

    The client only reports where its cursor is; the server validates the
    sample and owns the resulting position/velocity (``docs/game-rules.md`` §10).
    """

    player_id: PlayerId
    position: Position
    velocity: Velocity = field(default_factory=lambda: Velocity(0.0, 0.0))
    last_input_at: dt.datetime | None = None

    def __post_init__(self) -> None:
        if isinstance(self.player_id, str):
            self.player_id = PlayerId(self.player_id)
        if isinstance(self.position, tuple):
            x, y = self.position
            self.position = Position(float(x), float(y))

    def move_to(self, position: Position, *, elapsed: float, now: dt.datetime) -> None:
        if elapsed > 0:
            self.velocity = Velocity(
                (position.x - self.position.x) / elapsed,
                (position.y - self.position.y) / elapsed,
            )
        else:
            self.velocity = Velocity(0.0, 0.0)
        self.position = position
        self.last_input_at = now

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Cursor):
            return False
        return other.player_id == self.player_id

    def __hash__(self) -> int:
        return hash(self.player_id)

    def __repr__(self) -> str:
        return f"Cursor(player_id={self.player_id!r}, position={self.position!r})"
