from enum import Enum


class MatchState(str, Enum):
    """Possible match states."""

    WAITING = "waiting"
    ACTIVE = "active"
    ENDED = "ended"
    ABORTED = "aborted"

    def __str__(self) -> str:
        return self.value
