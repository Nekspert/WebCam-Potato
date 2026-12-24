from datetime import datetime
from typing import Protocol

from app.application.dto.read_models.room_record import RoomRecord
from app.domain.entities import Room
from app.domain.value_objects import PlayerId, RoomCode


class RoomRepository(Protocol):
    """Port: persistence of rooms (identity for writes, records for reads).

    ``create`` is atomic and must not rely on a preceding read: storage
    enforces a unique active room code and at most one active room per player.
    On conflict it persists nothing and raises ``RoomCodeConflictError`` or
    ``ActiveRoomConflictError``. An expired waiting room releases its
    membership even when the next sweep has not removed the record yet.

    ``find_by_code_for_update`` hands out the mutable ``Room`` aggregate for
    state transitions (ready, start); ``find_by_code`` returns the frozen
    ``RoomRecord`` read model. ``save`` persists the edited revision or raises
    ``InvalidRoomStateError`` on a stale update and ``ActiveRoomConflictError``
    if a player already belongs to a different active room.

    ``find_expired(now)`` lists ``waiting`` rooms with ``expires_at <= now``
    (KC-R6). ``running`` and ``finished`` rooms are never returned: their
    lifetime belongs to the match. The result is a snapshot, not a lease:
    the sweeper re-checks each room under ``find_by_code_for_update``.

    ``mark_finished(code)`` is the end of a match: one conditional write
    ``running -> finished`` (KC-R3/KC-R7 then answer GET/join with
    ``ROOM_NOT_FOUND``/``ROOM_CLOSED``). It is idempotent, a missing or
    non-running room is a no-op, and it takes no aggregate: callers may hold
    the room lock already (LeaveRoom, HandleDisconnect, DeleteRoom) without
    nesting a second lock.

    ``delete`` is idempotent.
    """

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None: ...

    async def find_by_code_for_update(self, code: RoomCode) -> Room | None: ...

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None: ...

    async def create(self, room: Room) -> RoomRecord: ...

    async def save(self, room: Room) -> RoomRecord: ...

    async def find_expired(self, now: datetime) -> list[RoomRecord]: ...

    async def mark_finished(self, code: RoomCode) -> None: ...

    async def delete(self, code: RoomCode) -> None: ...
