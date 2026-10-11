from enum import Enum


class CursorInputResult(str, Enum):
    """Outcome of ``Match.apply_cursor_input`` (see ``docs/game-rules.md`` §10)."""

    ACCEPTED = "accepted"
    NOT_IN_MATCH = "not_in_match"
    UNKNOWN_PLAYER = "unknown_player"
    OUT_OF_RANGE = "out_of_range"
    RATE_LIMITED = "rate_limited"
    TELEPORT = "teleport"

    def __str__(self) -> str:
        return self.value
