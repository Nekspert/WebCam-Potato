from enum import Enum

from app.domain.enums import RoomState


class RoomStatus(str, Enum):
    WAITING = "waiting"
    RUNNING = "running"
    FINISHED = "finished"

    @classmethod
    def from_state(cls, state: RoomState) -> "RoomStatus":
        return cls(state.value)

    def __str__(self) -> str:
        return self.value
