from enum import Enum


class RoomState(str, Enum):
    """Possible room states."""

    WAITING = "waiting"
    RUNNING = "running"
    FINISHED = "finished"

    def __str__(self) -> str:
        return self.value
