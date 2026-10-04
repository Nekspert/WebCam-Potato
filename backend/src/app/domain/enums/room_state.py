from enum import Enum


class RoomState(str, Enum):
    """Possible room states."""

    WAITING = "waiting"
    IN_MATCH = "in_match"
    CLOSED = "closed"

    def __str__(self) -> str:
        return self.value
