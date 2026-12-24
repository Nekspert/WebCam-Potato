"""Adapter: ``RealtimeGateway`` port over the shared connection store.

The postman, not the book: it resolves handles through the same store the
registry writes to, sends frames, closes sockets and synthesizes
``room_closed``. Numeric WS codes come from the presentation-owned
dictionary (contract §0.3: numbers are wire literals, ``CloseReason`` is
application vocabulary); both packages are outer rings, so the import
direction is legal — the forbidden direction is inward (domain/application
importing presentation).

Invariants carried here:
* ``close`` closes the SOCKET, never the slot — ``HandleDisconnectUseCase``
  owns the slot, or ``player_left``/grace/forfeit would never fire;
* ``close(connection=...)`` closes exactly that handle — the heartbeat
  snapshot's socket or the superseded window (KC-D3), never "whoever is in
  the slot right now";
* ``close_room`` broadcasts ``room_closed`` BEFORE closing, then clears
  the room's slots;
* no I/O while holding the store lock — snapshots first, sends after.
"""

from starlette.websockets import WebSocketDisconnect

from app.application.dto.realtime import (
    CloseReason,
    RealtimeEvent,
    RealtimeEventType,
    RoomCloseReason,
)
from app.domain.value_objects import PlayerId, RoomCode
from app.presentation.errors import WS_CLOSE_CODE_FOR_REASON
from app.presentation.protocol import WsCloseCode

from .handle import WsHandle, as_handle
from .store import _ConnectionStore


class WebSocketRealtimeGateway:
    """One half of the realtime pair; see :func:`build_realtime_ports`."""

    def __init__(self, store: _ConnectionStore) -> None:
        self._store = store

    async def send_to(
        self, room_code: RoomCode, player_id: PlayerId, event: RealtimeEvent
    ) -> None:
        """Addressed delivery; a missing slot is a no-op, not an error."""

        entry = self._store.slot(room_code, player_id)
        if entry is None:
            return
        await self._send(entry.handle, event)

    async def broadcast(self, room_code: RoomCode, event: RealtimeEvent) -> None:
        """Snapshot first (no I/O under the lock), then deliver to each."""

        for _, entry in self._store.room_slots(room_code):
            await self._send(entry.handle, event)

    async def close(
        self,
        room_code: RoomCode,
        player_id: PlayerId,
        *,
        reason: CloseReason,
        connection: object | None = None,
    ) -> None:
        code = int(WS_CLOSE_CODE_FOR_REASON[reason])
        if connection is not None:
            handle = as_handle(
                connection
            )  # exactly this socket: snapshot's or superseded
        else:
            entry = self._store.slot(room_code, player_id)
            if entry is None:
                return
            handle = entry.handle
        await handle.close(code)  # the slot stays: disconnect owns it

    async def close_room(self, room_code: RoomCode, *, reason: RoomCloseReason) -> None:
        slots = self._store.room_slots(room_code)
        event = RealtimeEvent(
            type=RealtimeEventType.ROOM_CLOSED, data={"reason": reason.value}
        )
        for _, entry in slots:
            await self._send(entry.handle, event)
        for player_id, entry in slots:
            await entry.handle.close(int(WsCloseCode.NORMAL))
            self._store.drop_if(room_code, player_id, entry.handle)

    @staticmethod
    async def _send(handle: WsHandle, event: RealtimeEvent) -> None:
        try:
            await handle.send_json({"type": event.type.value, "data": event.data})
        except (WebSocketDisconnect, OSError, RuntimeError):
            # Leave ownership with HandleDisconnect: it removes membership or
            # starts the reconnect deadline after the receive loop ends.
            handle.closed = True
