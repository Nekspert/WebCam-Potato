"""Transport-driver handle for one live WebSocket connection.

The endpoint (presentation) creates this wrapper around the raw Starlette
``WebSocket``; the realtime adapters (this package) are its only consumers.
``eq=False`` keeps identity semantics: the connection registry compares
handles with ``is``, and a dataclass with field equality would defeat the
identity guard.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from starlette.websockets import WebSocket, WebSocketDisconnect


class ConnectionClosed(RuntimeError):
    """Local fact for the gateway: this handle is no longer sendable."""


def as_handle(connection: object) -> "WsHandle":
    """The WebSocket adapters store ``WsHandle`` sockets, nothing else.

    An honest driver-type assertion — like an asyncpg adapter asserting it
    received an asyncpg connection — instead of silently accepting any
    object and failing later at send time.
    """

    if not isinstance(connection, WsHandle):
        raise TypeError(
            f"WebSocket adapters handle WsHandle sockets, got {type(connection).__name__}"
        )
    return connection


@dataclass(eq=False)
class WsHandle:
    websocket: WebSocket
    closed: bool = False

    async def send_json(self, payload: Mapping[str, Any]) -> None:
        if self.closed:
            raise ConnectionClosed
        await self.websocket.send_json(dict(payload))

    async def close(self, code: int) -> None:
        if self.closed:
            return  # idempotent: the gateway may close a socket it believes alive
        self.closed = True
        try:
            await self.websocket.close(code=code)
        except (RuntimeError, WebSocketDisconnect, OSError):
            pass  # transport already gone — the goal is achieved
