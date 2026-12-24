from typing import Protocol

from app.application.dto.realtime import CloseReason, RealtimeEvent, RoomCloseReason
from app.domain.value_objects import PlayerId, RoomCode


class RealtimeGateway(Protocol):
    """Port: outbound realtime transport "send a frame / close a socket".

    It is an output port, not a connection manager: it does not track
    ``last_seen``, heartbeats or idle connections (that is
    ``ConnectionRegistry``'s job). Sending to a room or player without an
    open connection is a no-op, dead sockets are skipped on broadcast,
    and repeated closes are idempotent. ``RealtimeEvent``,
    ``CloseReason`` and ``RoomCloseReason`` are application DTOs/enums;
    numeric WS codes and mapping stay in the presentation adapter.
    """

    async def send_to(
        self, room_code: RoomCode, player_id: PlayerId, event: RealtimeEvent
    ) -> None: ...

    async def broadcast(self, room_code: RoomCode, event: RealtimeEvent) -> None: ...

    async def close(
        self,
        room_code: RoomCode,
        player_id: PlayerId,
        *,
        reason: CloseReason,
        connection: object,
    ) -> None: ...

    async def close_room(
        self, room_code: RoomCode, *, reason: RoomCloseReason
    ) -> None: ...
