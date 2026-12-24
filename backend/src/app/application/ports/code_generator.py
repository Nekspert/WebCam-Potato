from typing import Protocol

from app.domain.value_objects import RoomCode


class CodeGenerator(Protocol):
    """Port: generation of room codes."""

    def next_code(self) -> RoomCode: ...
