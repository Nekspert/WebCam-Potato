"""Private shared state for the two realtime adapters.

NOT a port and NOT public: ``build_realtime_ports`` in ``__init__`` is the
only supported way to construct the registry/gateway pair, so the two
adapters can never end up backed by two different stores (the failure mode
where ``send_to`` resolves handles through a book the registry never wrote
to — addressed frames would silently vanish).

No lock, deliberately: the event loop is single-threaded and every store
method is synchronous without a single ``await`` inside, so each call is
atomic by construction — no other coroutine can interleave. The only
awaiting code (the gateway's send/close) runs on snapshots taken by these
methods, never inside a critical section.
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain.value_objects import PlayerId, RoomCode

from .handle import WsHandle


@dataclass(frozen=True, slots=True)
class _Entry:
    handle: WsHandle
    last_seen: datetime


class _ConnectionStore:
    """One slot per ``(room_code, player_id)`` plus ``last_seen``."""

    def __init__(self) -> None:
        self._rooms: dict[RoomCode, dict[PlayerId, _Entry]] = {}

    def set_slot(
        self, room_code: RoomCode, player_id: PlayerId, entry: _Entry
    ) -> _Entry | None:
        """Install ``entry``; return the evicted previous entry, if any."""

        room = self._rooms.setdefault(room_code, {})
        previous = room.get(player_id)
        room[player_id] = entry
        return previous

    def touch_slot(
        self, room_code: RoomCode, player_id: PlayerId, *, now: datetime
    ) -> bool:
        """Refresh ``last_seen`` only while the slot exists."""

        room = self._rooms.get(room_code)
        if room is None:
            return False
        entry = room.get(player_id)
        if entry is None:
            return False
        room[player_id] = _Entry(handle=entry.handle, last_seen=now)
        return True

    def drop_if(
        self, room_code: RoomCode, player_id: PlayerId, handle: WsHandle
    ) -> bool:
        """Identity-guarded removal: only while the slot still holds ``handle``.

        ``is``, never ``==``: a late close of a superseded socket must be a
        no-op even when two handles compare equal by fields (KC-D3).
        """

        room = self._rooms.get(room_code)
        if room is None:
            return False
        entry = room.get(player_id)
        if entry is None or entry.handle is not handle:
            return False
        del room[player_id]
        if not room:
            del self._rooms[room_code]
        return True

    def slot(self, room_code: RoomCode, player_id: PlayerId) -> _Entry | None:
        room = self._rooms.get(room_code)
        if room is None:
            return None
        return room.get(player_id)

    def room_slots(self, room_code: RoomCode) -> list[tuple[PlayerId, _Entry]]:
        return list(self._rooms.get(room_code, {}).items())

    def all_slots(self) -> list[tuple[RoomCode, PlayerId, _Entry]]:
        return [
            (code, player_id, entry)
            for code, room in self._rooms.items()
            for player_id, entry in room.items()
        ]
