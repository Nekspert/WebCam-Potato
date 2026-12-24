"""Realtime adapters: production implementations of the two live-socket ports.

``build_realtime_ports`` is the only supported construction path. It creates
ONE private store and hands the same store to both adapters, so the pair can
never be mismatched — the historical failure mode being two separate
"connection managers" where ``send_to`` resolves handles through a book the
registry never wrote to (addressed frames silently vanish, screens stay
empty, logs stay clean).

Why two classes instead of one manager: interface segregation — the use cases
see exactly the methods their port declares. Why one store anyway: both
halves operate on the same truth (who is connected right now). The factory
reconciles the two requirements and keeps the door shut.
"""

from typing import TYPE_CHECKING

from .gateway import WebSocketRealtimeGateway
from .handle import ConnectionClosed, WsHandle
from .registry import WebSocketConnectionRegistry
from .store import _ConnectionStore

__all__ = [
    "ConnectionClosed",
    "WebSocketConnectionRegistry",
    "WebSocketRealtimeGateway",
    "WsHandle",
    "build_realtime_ports",
]


def build_realtime_ports() -> tuple[
    WebSocketConnectionRegistry, WebSocketRealtimeGateway
]:
    """Create the matched registry/gateway pair over one shared store.

    Bootstrap wiring (Phase 4) is exactly::

        registry, gateway = build_realtime_ports()
        AppContainer(connections=registry, gateway=gateway, ...)

    Constructing the adapters separately is possible but unsupported: the
    store is private for a reason.
    """
    conn_store = _ConnectionStore()
    return WebSocketConnectionRegistry(conn_store), WebSocketRealtimeGateway(conn_store)


if TYPE_CHECKING:
    # Conformance lock: mypy verifies HERE, at type-check time, that the
    # adapters satisfy the application ports — before any production wiring
    # exists to do it implicitly.
    from app.application.ports import ConnectionRegistry, RealtimeGateway

    _registry_conforms: ConnectionRegistry = WebSocketConnectionRegistry(
        _ConnectionStore()
    )
    _gateway_conforms: RealtimeGateway = WebSocketRealtimeGateway(_ConnectionStore())
