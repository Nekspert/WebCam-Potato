from typing import Protocol

from app.application.dto.read_models.room_record import RoomRecord
from app.domain.entities import Room
from app.domain.value_objects import PlayerId, RoomCode


class RoomRepository(Protocol):
    """Port: persistence of rooms (identity for writes, records for reads).

    ``create`` is atomic and must not rely on a preceding read: storage
    enforces a unique active room code and at most one active room per player.
    On conflict it persists nothing and raises ``RoomCodeConflictError`` or
    ``ActiveRoomConflictError``; the adapter translates database constraint
    violations into those errors.
    """

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None: ...

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None: ...

    async def create(self, room: Room) -> RoomRecord: ...

    async def delete(self, code: RoomCode) -> None: ...
