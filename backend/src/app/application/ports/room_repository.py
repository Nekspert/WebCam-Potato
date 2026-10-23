from typing import Protocol

from app.application.dto.read_models.room_record import RoomRecord
from app.domain.entities import Room
from app.domain.value_objects import PlayerId, RoomCode


class RoomRepository(Protocol):
    """Port: persistence of rooms (identity for writes, records for reads)."""

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None: ...

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None: ...

    async def create(self, room: Room) -> RoomRecord: ...

    async def delete(self, code: RoomCode) -> None: ...
