from __future__ import annotations

from dataclasses import dataclass

from .enums import FinishReason
from .value_objects import MatchId, PlayerId, Position


@dataclass(frozen=True, slots=True)
class GoalScored:
    """Potato entered ``conceded_by``'s basket; ``scored_by`` is the opponent."""

    scored_by: PlayerId
    conceded_by: PlayerId
    score: dict[PlayerId, int]
    potato_owner_reset: bool = True


@dataclass(frozen=True, slots=True)
class Respawn:
    """Potato returns to the arena center after ``delay_ms``."""

    potato: Position
    delay_ms: int


@dataclass(frozen=True, slots=True)
class MatchFinished:
    """Terminal event; ``reason`` distinguishes timer / forfeit / aborted."""

    match_id: MatchId
    reason: FinishReason
    score: dict[PlayerId, int]
    winner_id: PlayerId | None = None
    loser_id: PlayerId | None = None
    draw: bool = False


__all__ = ["GoalScored", "MatchFinished", "Respawn"]
