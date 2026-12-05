import datetime as dt

import pytest

from app.application.dto.commands import HandleDisconnectCommand
from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import CloseReason, RealtimeEventType, RoomCloseReason
from app.application.use_cases import HandleDisconnectUseCase, HandleHeartbeatUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import (
    ClosedSocket,
    FakeClock,
    FakeConnectionRegistry,
    FakeGraceScheduler,
    FakeMatchRepository,
    FakeMatchStore,
    FakePlayerRepository,
    FakeRealtimeGateway,
    FakeRoomRepository,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _socket(room: Room, player_id: PlayerId) -> str:
    return f"socket:{room.code}:{player_id.value}"


def _waiting_room() -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


def _running_room(match_store: FakeMatchStore, match_rules: GameRulesConfig) -> Room:
    room = _waiting_room()
    for player in room.players:
        room.mark_ready(player.id, True)
    match = room.start_match(now=NOW)
    match.start(match_rules, now=NOW)
    match_store.put(match)
    return room


def _connect(
    registry: FakeConnectionRegistry,
    room: Room,
    *,
    last_seen: dt.datetime,
) -> None:
    for player in room.players:
        registry.add(room.code, player.id, _socket(room, player.id), now=last_seen)


@pytest.mark.asyncio
async def test_silent_waiting_member_is_closed_idle_and_removed(
    handle_heartbeat: HandleHeartbeatUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    alice, bob = room.players
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    # alice is silent for exactly heartbeat_timeout: the boundary is inclusive
    connection_registry.add(
        room.code, alice.id, _socket(room, alice.id), now=NOW - timeout
    )
    connection_registry.add(room.code, bob.id, _socket(room, bob.id), now=NOW)
    clock.set(NOW)

    await handle_heartbeat.execute()

    assert realtime_gateway.closed_sockets == [
        ClosedSocket(
            code=room.code,
            player_id=alice.id,
            reason=CloseReason.IDLE,
            connection=_socket(room, alice.id),
        )
    ]
    assert [ref.player_id for ref in connection_registry.list_room(room.code)] == [
        bob.id
    ]
    assert room_repository.saved_rooms == [room]
    assert room.member_ready(alice.id) is None
    assert room.member_ready(bob.id) is False
    assert room_repository.deleted == []

    assert len(realtime_gateway.broadcasts) == 1
    _code, event = realtime_gateway.broadcasts[0]
    assert event.type == RealtimeEventType.PLAYER_LEFT
    assert event.data == {"player_id": alice.id.value, "reason": "timeout"}


@pytest.mark.asyncio
async def test_connection_within_timeout_is_untouched(
    handle_heartbeat: HandleHeartbeatUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    _connect(connection_registry, room, last_seen=NOW)
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    clock.set(NOW + timeout - dt.timedelta(seconds=1))

    await handle_heartbeat.execute()

    assert realtime_gateway.closed_sockets == []
    assert realtime_gateway.broadcasts == []
    assert room_repository.saved_rooms == []
    assert len(connection_registry.list_room(room.code)) == 2


@pytest.mark.asyncio
async def test_touch_postpones_idle_close(
    handle_heartbeat: HandleHeartbeatUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    alice, bob = room.players
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    connection_registry.add(
        room.code, alice.id, _socket(room, alice.id), now=NOW - timeout
    )
    connection_registry.add(room.code, bob.id, _socket(room, bob.id), now=NOW)
    # any inbound frame from alice (a ping) refreshes last_seen (presentation)
    connection_registry.touch(room.code, alice.id, now=NOW - dt.timedelta(seconds=1))
    clock.set(NOW)

    await handle_heartbeat.execute()

    assert realtime_gateway.closed_sockets == []
    assert len(connection_registry.list_room(room.code)) == 2


@pytest.mark.asyncio
async def test_silent_running_player_gets_timeout_disconnect_and_grace(
    handle_heartbeat: HandleHeartbeatUseCase,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    match_rules: GameRulesConfig,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
    clock: FakeClock,
) -> None:
    room = _running_room(match_store, match_rules)
    room_repository.seed_aggregate(room)
    alice, bob = room.players
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    connection_registry.add(room.code, alice.id, _socket(room, alice.id), now=NOW)
    connection_registry.add(room.code, bob.id, _socket(room, bob.id), now=NOW + timeout)
    clock.set(NOW + timeout)

    await handle_heartbeat.execute()

    assert realtime_gateway.closed_sockets == [
        ClosedSocket(
            code=room.code,
            player_id=alice.id,
            reason=CloseReason.IDLE,
            connection=_socket(room, alice.id),
        )
    ]
    assert len(realtime_gateway.broadcasts) == 1
    _code, event = realtime_gateway.broadcasts[0]
    assert event.type == RealtimeEventType.PLAYER_DISCONNECTED
    assert event.data == {
        "player_id": alice.id.value,
        "reason": "timeout",
        "grace_sec": match_rules.grace_reconnect,
    }
    assert match_store.get(room.code) is not None  # the match is not finalized
    assert str(room.code) in grace_scheduler.pending
    assert room_repository.deleted == []


@pytest.mark.asyncio
async def test_both_players_idle_abort_the_match_and_close_the_room(
    handle_heartbeat: HandleHeartbeatUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    match_rules: GameRulesConfig,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
    clock: FakeClock,
) -> None:
    room = _running_room(match_store, match_rules)
    room_repository.seed_aggregate(room)
    alice, bob = room.players
    for player in room.players:
        # match_finished maps every participant's record, even for an abort
        player_repository.seed(
            PlayerRecord(
                player_id=player.id,
                username=player.username,
                wins=0,
                losses=0,
                matches_played=0,
                created_at=NOW,
            )
        )
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    _connect(connection_registry, room, last_seen=NOW)
    clock.set(NOW + timeout)

    await handle_heartbeat.execute()

    # KC-D4: both sides went silent — the second sweep step sees an empty room
    assert [(s.player_id, s.reason) for s in realtime_gateway.closed_sockets] == [
        (alice.id, CloseReason.IDLE),
        (bob.id, CloseReason.IDLE),
    ]
    assert match_store.get(room.code) is None
    assert match_repository.saved == []  # aborted is never persisted
    assert room_repository.deleted == [room.code]
    assert [
        (closed.code, closed.reason) for closed in realtime_gateway.closed_rooms
    ] == [(room.code, RoomCloseReason.SERVER)]
    assert connection_registry.list_room(room.code) == []
    assert str(room.code) in grace_scheduler.canceled


@pytest.mark.asyncio
async def test_idle_socket_of_a_vanished_room_is_still_closed(
    handle_heartbeat: HandleHeartbeatUseCase,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    code = RoomCode("A7K2")
    player_id = PlayerId.generate()
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    connection_registry.add(code, player_id, "socket", now=NOW)
    clock.set(NOW + timeout)

    await handle_heartbeat.execute()

    assert realtime_gateway.closed_sockets == [
        ClosedSocket(
            code=code, player_id=player_id, reason=CloseReason.IDLE, connection="socket"
        )
    ]
    assert connection_registry.list_room(code) == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_socket_close_callback_after_sweep_keeps_the_timeout_reason(
    handle_heartbeat: HandleHeartbeatUseCase,
    handle_disconnect_use_case: HandleDisconnectUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    alice, bob = room.players
    timeout = dt.timedelta(seconds=match_rules.heartbeat_timeout)
    connection_registry.add(room.code, alice.id, _socket(room, alice.id), now=NOW)
    connection_registry.add(room.code, bob.id, _socket(room, bob.id), now=NOW + timeout)
    clock.set(NOW + timeout)

    await handle_heartbeat.execute()
    # the transport's close callback for the same socket arrives afterwards
    await handle_disconnect_use_case.execute(
        HandleDisconnectCommand(
            room_code=room.code.value,
            player_id=alice.id.value,
            reason="left",
            connection=_socket(room, alice.id),
        )
    )

    assert len(realtime_gateway.broadcasts) == 1
    assert realtime_gateway.broadcasts[0][1].data["reason"] == "timeout"
    assert len(room_repository.saved_rooms) == 1


@pytest.mark.asyncio
async def test_no_connections_is_a_silent_no_op(
    handle_heartbeat: HandleHeartbeatUseCase,
    realtime_gateway: FakeRealtimeGateway,
    room_repository: FakeRoomRepository,
) -> None:
    await handle_heartbeat.execute()

    assert realtime_gateway.closed_sockets == []
    assert realtime_gateway.broadcasts == []
    assert room_repository.saved_rooms == []
