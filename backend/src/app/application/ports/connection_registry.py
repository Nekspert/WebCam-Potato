import datetime as dt
from dataclasses import dataclass
from typing import Protocol

from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True)
class ConnectionRef:
    """Live-connection reference visible to application."""

    room_code: RoomCode
    player_id: PlayerId
    handle: object


class ConnectionRegistry(Protocol):
    """Port: live connections with their ``last_seen``.

    One slot per ``(room_code, player_id)``: ``add`` evicts and returns the
    previous handle, so presentation can close the superseded socket.
    Re-adding the connection already stored in the slot is a heartbeat
    refresh, not a supersede: it returns ``None`` and the live socket stays
    open. The ``connection`` argument and the handle return values are opaque
    adapter values (the doc's ``ConnectionHandle``) — application never
    dereferences them. ``touch`` refreshes ``last_seen`` on any inbound frame
    (presentation's job). The registry sends no frames and closes no
    sockets: ``realtime_gateway`` does.

    ``remove`` is identity-guarded: it drops the slot only while it still
    holds ``connection``. A late close of an already superseded socket
    returns ``False`` and never evicts the live reconnection (KC-D3).
    ``find_idle`` returns connections silent for at least ``timeout_sec``.
    """

    def add(
        self,
        room_code: RoomCode,
        player_id: PlayerId,
        connection: object,
        *,
        now: dt.datetime,
    ) -> object | None: ...

    def touch(
        self, room_code: RoomCode, player_id: PlayerId, *, now: dt.datetime
    ) -> bool: ...

    def remove(
        self, room_code: RoomCode, player_id: PlayerId, *, connection: object
    ) -> bool: ...

    def find_idle(
        self, *, now: dt.datetime, timeout_sec: float
    ) -> list[ConnectionRef]: ...

    def list_room(self, room_code: RoomCode) -> list[ConnectionRef]: ...
