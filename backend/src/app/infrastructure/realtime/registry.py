"""Adapter: ``ConnectionRegistry`` port over the shared connection store.

The book, not the postman: one slot per ``(room_code, player_id)`` with
``last_seen``; it sends no frames and closes no sockets (that is the
gateway's half). ``remove`` is identity-guarded through the store — a late
close of a superseded socket returns ``False`` and never evicts the live
reconnection (KC-D3).
"""

import datetime as dt

from app.application.ports import ConnectionRef
from app.domain.value_objects import PlayerId, RoomCode

from .handle import as_handle
from .store import _ConnectionStore, _Entry


class WebSocketConnectionRegistry:
    """One half of the realtime pair; see :func:`build_realtime_ports`."""

    def __init__(self, store: _ConnectionStore) -> None:
        self._store = store

    def add(
        self,
        room_code: RoomCode,
        player_id: PlayerId,
        connection: object,
        *,
        now: dt.datetime,
    ) -> object | None:
        """Install the socket, evict and RETURN the previous handle.

        The caller (use case / endpoint) decides what to do with the
        superseded handle — normally close it with ``1000``.
        """
        new_handle = as_handle(connection)
        previous = self._store.set_slot(
            room_code, player_id, _Entry(handle=new_handle, last_seen=now)
        )
        return (
            previous.handle
            if previous is not None and previous.handle != new_handle
            else None
        )

    def touch(
        self, room_code: RoomCode, player_id: PlayerId, *, now: dt.datetime
    ) -> bool:
        return self._store.touch_slot(room_code, player_id, now=now)

    def remove(
        self, room_code: RoomCode, player_id: PlayerId, *, connection: object
    ) -> bool:
        return self._store.drop_if(room_code, player_id, as_handle(connection))

    def find_idle(self, *, now: dt.datetime, timeout_sec: float) -> list[ConnectionRef]:
        cutoff = now - dt.timedelta(seconds=timeout_sec)
        return [
            ConnectionRef(room_code=code, player_id=player_id, handle=entry.handle)
            for code, player_id, entry in self._store.all_slots()
            if entry.last_seen <= cutoff
        ]

    def list_room(self, room_code: RoomCode) -> list[ConnectionRef]:
        return [
            ConnectionRef(room_code=room_code, player_id=player_id, handle=entry.handle)
            for player_id, entry in self._store.room_slots(room_code)
        ]
