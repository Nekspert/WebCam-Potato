"""Invariants of the realtime adapters: the four traps as executable rules.

Every test goes through the PUBLIC port surface only (``build_realtime_ports``
+ the port methods) — the private store is never touched directly, so these
tests would survive a store rewrite unchanged.
"""

import datetime as dt

import pytest

from app.application.dto.realtime import (
    CloseReason,
    RealtimeEvent,
    RealtimeEventType,
    RoomCloseReason,
)
from app.domain.value_objects import PlayerId, RoomCode
from app.infrastructure.realtime import (
    WebSocketConnectionRegistry,
    WebSocketRealtimeGateway,
    WsHandle,
    build_realtime_ports,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
CODE = RoomCode("A7K2")


class FakeWebSocket:
    """Starlette stand-in: records frames and close codes; ``dead`` mimics
    a transport that is gone (send raises, like a real closed socket)."""

    def __init__(self, *, dead: bool = False) -> None:
        self.sent: list[dict] = []
        self.closed: list[int] = []
        self.dead = dead

    async def send_json(self, payload: dict) -> None:
        if self.dead:
            raise RuntimeError("send on a closed transport")
        self.sent.append(payload)

    async def close(self, code: int = 1000) -> None:
        self.closed.append(code)


def _handle(*, dead: bool = False) -> WsHandle:
    return WsHandle(FakeWebSocket(dead=dead))


def _event(data: dict | None = None) -> RealtimeEvent:
    return RealtimeEvent(type=RealtimeEventType.GAME_STATE, data=data or {})


@pytest.fixture()
def pair() -> tuple[WebSocketConnectionRegistry, WebSocketRealtimeGateway]:
    return build_realtime_ports()


def test_add_returns_the_previous_handle(pair) -> None:
    registry, _ = pair
    first = _handle()
    second = _handle()

    superseded = registry.add(CODE, PlayerId.generate(), first, now=NOW)
    assert superseded is None  # the slot was empty

    superseded = registry.add(CODE, PlayerId.generate(), second, now=NOW)
    assert superseded is None  # different player — still nothing evicted

    player = PlayerId.generate()
    registry.add(CODE, player, first, now=NOW)
    superseded = registry.add(CODE, player, second, now=NOW)

    assert superseded is first  # the FIRST window came back out


def test_touch_on_a_missing_slot_is_false(pair) -> None:
    registry, _ = pair
    assert registry.touch(CODE, PlayerId.generate(), now=NOW) is False


def test_remove_is_identity_guarded(pair) -> None:
    registry, _ = pair
    player = PlayerId.generate()
    live = _handle()
    stale = _handle()  # a superseded socket's late close callback
    registry.add(CODE, player, live, now=NOW)

    assert registry.remove(CODE, player, connection=stale) is False  # not the slot's
    assert registry.remove(CODE, player, connection=live) is True
    assert registry.remove(CODE, player, connection=live) is False  # already gone


@pytest.mark.asyncio
async def test_send_to_without_a_slot_is_a_noop(pair) -> None:
    _, gateway = pair
    # must neither raise nor deliver anything
    await gateway.send_to(CODE, PlayerId.generate(), _event())


@pytest.mark.asyncio
async def test_send_to_delivers_the_envelope(pair) -> None:
    registry, gateway = pair
    player = PlayerId.generate()
    handle = _handle()
    registry.add(CODE, player, handle, now=NOW)

    await gateway.send_to(CODE, player, _event({"seq": 1}))

    assert handle.websocket.sent == [{"type": "game_state", "data": {"seq": 1}}]


@pytest.mark.asyncio
async def test_broadcast_survives_dead_socket_and_disconnect_can_claim_it(pair) -> None:
    registry, gateway = pair
    alice, bob = PlayerId.generate(), PlayerId.generate()
    dead = _handle(dead=True)
    live = _handle()
    registry.add(CODE, alice, dead, now=NOW)
    registry.add(CODE, bob, live, now=NOW)

    await gateway.broadcast(CODE, _event({"t": 1}))

    assert live.websocket.sent == [{"type": "game_state", "data": {"t": 1}}]
    assert registry.remove(
        CODE, alice, connection=dead
    )  # disconnect must still run lobby/grace cleanup
    assert [ref.player_id for ref in registry.list_room(CODE)] == [bob]


@pytest.mark.asyncio
async def test_close_by_connection_closes_exactly_that_socket(pair) -> None:
    """The heartbeat race, made impossible: the snapshot's socket is closed
    even if the slot already belongs to a fresh reconnection (KC-D3)."""
    registry, gateway = pair
    player = PlayerId.generate()
    old = _handle()
    fresh = _handle()
    registry.add(CODE, player, old, now=NOW)
    registry.add(CODE, player, fresh, now=NOW)  # reconnect replaced the slot

    await gateway.close(CODE, player, reason=CloseReason.IDLE, connection=old)

    assert old.websocket.closed == [4001]  # CloseReason.IDLE → 4001
    assert fresh.websocket.closed == []  # the LIVE socket is untouched
    # and the slot still holds the live reconnection
    assert registry.list_room(CODE)[0].handle is fresh


@pytest.mark.asyncio
async def test_close_without_connection_uses_the_current_slot_and_keeps_it(
    pair,
) -> None:
    """The slot is NOT removed by close: HandleDisconnectUseCase owns the
    slot, or player_left/grace/forfeit would never fire."""
    registry, gateway = pair
    player = PlayerId.generate()
    handle = _handle()
    registry.add(CODE, player, handle, now=NOW)

    await gateway.close(CODE, player, reason=CloseReason.NORMAL)

    assert handle.websocket.closed == [1000]
    assert registry.list_room(CODE)[0].handle is handle  # slot survives


@pytest.mark.asyncio
async def test_close_room_broadcasts_first_then_closes_then_clears(pair) -> None:
    registry, gateway = pair
    alice, bob = PlayerId.generate(), PlayerId.generate()
    handle_a, handle_b = _handle(), _handle()
    registry.add(CODE, alice, handle_a, now=NOW)
    registry.add(CODE, bob, handle_b, now=NOW)

    await gateway.close_room(CODE, reason=RoomCloseReason.SERVER)

    for handle in (handle_a, handle_b):
        # everyone received room_closed BEFORE the close frame order matters
        assert handle.websocket.sent[-1]["type"] == "room_closed"
        assert handle.websocket.sent[-1]["data"] == {"reason": "server"}
        assert handle.websocket.closed == [1000]
    assert registry.list_room(CODE) == []  # the room is gone — slots cleared


@pytest.mark.asyncio
async def test_registry_and_gateway_share_one_store(pair) -> None:
    """The design's reason to exist: what the registry writes, the gateway
    finds — addressed delivery can never silently miss."""
    registry, gateway = pair
    player = PlayerId.generate()
    handle = _handle()

    registry.add(CODE, player, handle, now=NOW)
    await gateway.send_to(CODE, player, _event())

    assert handle.websocket.sent != []
