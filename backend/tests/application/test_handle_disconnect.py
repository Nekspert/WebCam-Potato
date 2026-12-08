import datetime as dt

import pytest

from app.application.dto.commands import HandleDisconnectCommand
from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RealtimeEventType, RoomCloseReason
from app.application.use_cases import HandleDisconnectUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, FinishReason
from app.domain.exceptions import InvalidPlayerIdError, InvalidRoomCodeError
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import (
    FakeClock,
    FakeConnectionRegistry,
    FakeGraceScheduler,
    FakeMatchRepository,
    FakeMatchStore,
    FakePlayerRepository,
    FakeRealtimeGateway,
    FakeRoomRepository,
    FakeStartScheduler,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


async def _pending_action() -> None:
    return None


def _room(*, ready: bool = False, players: int = 2) -> Room:
    """Alice (webcam, host) vs Bob (avatar) joined; nobody ready unless asked."""
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    if players > 1:
        room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    if ready:
        for player in room.players:
            room.mark_ready(player.id, True)
    return room


def _socket(room: Room, player_id: str) -> str:
    """Stable handle of the player's socket in the room (fake connection)."""
    return f"socket:{room.code}:{player_id}"


def _command(
    room: Room, player_id: str, *, reason: str = "left"
) -> HandleDisconnectCommand:
    return HandleDisconnectCommand(
        room_code=str(room.code),
        player_id=player_id,
        reason=reason,
        connection=_socket(room, player_id),
    )


def _connect(registry: FakeConnectionRegistry, room: Room) -> None:
    """Every member holds a live connection slot."""
    for player in room.players:
        registry.add(room.code, player.id, _socket(room, player.id.value), now=NOW)


def _frame_types(realtime_gateway: FakeRealtimeGateway) -> list[RealtimeEventType]:
    return [event.type for _code, event in realtime_gateway.broadcasts]


def _last_payload(realtime_gateway: FakeRealtimeGateway) -> dict:
    return realtime_gateway.broadcasts[-1][1].data


@pytest.mark.asyncio
async def test_old_grace_does_not_forfeit_new_match_under_reused_code(
    handle_disconnect_use_case,
    running_room,
    room_repository,
    match_store,
    connection_registry,
    grace_scheduler,
    match_rules,
) -> None:
    alice = running_room.players[0]
    _connect(connection_registry, running_room)
    await handle_disconnect_use_case.execute(_command(running_room, alice.id.value))
    _, action = grace_scheduler.pending[str(running_room.code)]
    match_store.remove(running_room.code)
    replacement = Room.create(
        alice,
        code=running_room.code,
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    replacement.add_player(running_room.players[1], avatar_mode=AvatarMode.AVATAR)
    for player in replacement.players:
        replacement.mark_ready(player.id, True)
    new_match = replacement.start_match(now=NOW)
    new_match.start(match_rules, now=NOW)
    room_repository.seed_aggregate(replacement)
    match_store.put(new_match)

    await action()

    assert match_store.get(replacement.code) is new_match
    assert new_match.is_active


@pytest.mark.asyncio
async def test_failed_disconnect_delivery_still_starts_grace(
    handle_disconnect_use_case,
    running_room,
    connection_registry,
    realtime_gateway,
    grace_scheduler,
) -> None:
    _connect(connection_registry, running_room)
    realtime_gateway.broadcast_error = RuntimeError("transport failed")
    with pytest.raises(RuntimeError):
        await handle_disconnect_use_case.execute(
            _command(running_room, running_room.host_player_id.value)
        )
    assert str(running_room.code) in grace_scheduler.pending


@pytest.mark.asyncio
async def test_lobby_disconnect_cancels_deadline_even_if_delivery_fails(
    handle_disconnect_use_case,
    joined_room,
    connection_registry,
    realtime_gateway,
    start_scheduler,
) -> None:
    _connect(connection_registry, joined_room)
    start_scheduler.schedule(joined_room.code, delay_seconds=3, action=_pending_action)
    realtime_gateway.broadcast_error = RuntimeError("transport failed")
    with pytest.raises(RuntimeError):
        await handle_disconnect_use_case.execute(
            _command(joined_room, joined_room.host_player_id.value)
        )
    assert start_scheduler.pending == {}


@pytest.fixture()
def joined_room(room_repository: FakeRoomRepository) -> Room:
    """Waiting room with both players joined, nobody ready yet."""
    room = _room()
    room_repository.seed_aggregate(room)
    return room


@pytest.fixture()
def running_room(
    room_repository: FakeRoomRepository,
    match_rules: GameRulesConfig,
    match_store: FakeMatchStore,
    player_repository: FakePlayerRepository,
) -> Room:
    """Running match for a fully ready room; players seeded for stats."""
    room = _room(ready=True)
    room_repository.seed_aggregate(room)
    match = room.start_match(now=NOW)
    match.start(match_rules, now=NOW)
    match_store.put(match)
    for player in room.players:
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
    return room


@pytest.mark.asyncio
async def test_waiting_disconnect_removes_member_and_broadcasts_player_left(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice, bob = joined_room.players
    _connect(connection_registry, joined_room)

    await handle_disconnect_use_case.execute(_command(joined_room, alice.id.value))

    assert len(room_repository.saved_rooms) == 1
    saved = room_repository.saved_rooms[0]
    assert saved.member_ready(alice.id) is None  # alice is gone
    assert saved.member_ready(bob.id) is False  # bob stays in the roster

    assert _frame_types(realtime_gateway) == [RealtimeEventType.PLAYER_LEFT]
    (code, event) = realtime_gateway.broadcasts[0]
    assert code == joined_room.code
    assert set(event.data.keys()) == {"player_id", "reason"}
    assert event.data["player_id"] == alice.id.value
    assert event.data["reason"] == "left"

    assert [
        ref.player_id for ref in connection_registry.list_room(joined_room.code)
    ] == [bob.id]
    assert grace_scheduler.pending == {}
    assert start_scheduler.canceled == []
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []


@pytest.mark.asyncio
async def test_waiting_disconnect_cancels_pending_autostart_deadline(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    joined_room: Room,
    connection_registry: FakeConnectionRegistry,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice, _bob = joined_room.players
    _connect(connection_registry, joined_room)
    # the all-ready moment had already scheduled an autostart deadline
    start_scheduler.pending[str(joined_room.code)] = (1.0, _pending_action)

    await handle_disconnect_use_case.execute(_command(joined_room, alice.id.value))

    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == [str(joined_room.code)]


@pytest.mark.asyncio
async def test_waiting_room_survives_when_a_member_leaves(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _alice, bob = joined_room.players
    _connect(connection_registry, joined_room)

    await handle_disconnect_use_case.execute(_command(joined_room, bob.id.value))

    # KC-R4: a disconnect never deletes the room — TTL sweeps waiting rooms
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert room_repository.room_aggregates[str(joined_room.code)] is joined_room


@pytest.mark.asyncio
async def test_waiting_room_survives_when_the_last_member_leaves(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    solo = _room(players=1)
    room_repository.seed_aggregate(solo)
    _connect(connection_registry, solo)

    await handle_disconnect_use_case.execute(_command(solo, solo.players[0].id.value))

    assert solo.player_count == 0
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []


@pytest.mark.asyncio
async def test_stranger_disconnect_is_a_silent_no_op(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _connect(connection_registry, joined_room)

    await handle_disconnect_use_case.execute(
        _command(joined_room, PlayerId.generate().value)
    )

    assert realtime_gateway.broadcasts == []
    assert room_repository.saved_rooms == []
    assert len(connection_registry.entries) == 2


@pytest.mark.asyncio
async def test_duplicate_disconnect_is_a_silent_no_op(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, _bob = joined_room.players
    _connect(connection_registry, joined_room)

    await handle_disconnect_use_case.execute(_command(joined_room, alice.id.value))
    await handle_disconnect_use_case.execute(_command(joined_room, alice.id.value))

    assert _frame_types(realtime_gateway) == [RealtimeEventType.PLAYER_LEFT]
    assert len(room_repository.saved_rooms) == 1


@pytest.mark.asyncio
async def test_running_disconnect_broadcasts_and_schedules_grace(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    running_room: Room,
    match_rules: GameRulesConfig,
    match_store: FakeMatchStore,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    alice, _bob = running_room.players
    _connect(connection_registry, running_room)

    await handle_disconnect_use_case.execute(_command(running_room, alice.id.value))

    assert _frame_types(realtime_gateway) == [RealtimeEventType.PLAYER_DISCONNECTED]
    (code, event) = realtime_gateway.broadcasts[0]
    assert code == running_room.code
    assert set(event.data.keys()) == {"player_id", "reason", "grace_sec"}
    assert event.data["player_id"] == alice.id.value
    assert event.data["reason"] == "left"
    assert event.data["grace_sec"] == match_rules.grace_reconnect

    (delay, action) = grace_scheduler.pending[str(running_room.code)]
    assert delay == float(match_rules.grace_reconnect)
    assert callable(action)

    assert match_store.get(running_room.code) is not None  # not finalized yet
    assert room_repository.saved_rooms == []
    assert room_repository.deleted == []


@pytest.mark.asyncio
async def test_grace_deadline_fires_forfeit(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    running_room: Room,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    alice_id, bob_id = (p.id for p in running_room.players)
    _connect(connection_registry, running_room)
    await handle_disconnect_use_case.execute(_command(running_room, alice_id.value))
    (_delay, action) = grace_scheduler.pending[str(running_room.code)]

    await action()

    match = match_repository.saved[0]
    assert match.finish_reason is FinishReason.FORFEIT
    assert match_store.get(running_room.code) is None  # claimed by the forfeit
    assert player_repository.stats_calls == [(bob_id, 1, 0), (alice_id, 0, 1)]

    assert _frame_types(realtime_gateway) == [
        RealtimeEventType.PLAYER_DISCONNECTED,
        RealtimeEventType.MATCH_FINISHED,
    ]
    payload = _last_payload(realtime_gateway)
    assert payload["reason"] == "forfeit"
    assert payload["winner_id"] == bob_id.value
    assert payload["draw"] is False

    # the room record survives the forfeit (open contract: final-state sweep)
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []


@pytest.mark.asyncio
async def test_grace_refuses_forfeit_when_leaver_reregistered(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    running_room: Room,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    alice, _bob = running_room.players
    _connect(connection_registry, running_room)
    await handle_disconnect_use_case.execute(_command(running_room, alice.id.value))
    (_delay, action) = grace_scheduler.pending[str(running_room.code)]

    # the player re-registered within the grace window (KC-D3 reconnect)
    connection_registry.add(running_room.code, alice.id, object(), now=NOW)

    await action()

    assert _frame_types(realtime_gateway) == [RealtimeEventType.PLAYER_DISCONNECTED]
    assert match_store.get(running_room.code) is not None  # the match goes on
    assert match_repository.saved == []
    assert player_repository.stats_calls == []


@pytest.mark.asyncio
async def test_stale_grace_deadline_after_finalized_match_is_silent(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    running_room: Room,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    alice, _bob = running_room.players
    _connect(connection_registry, running_room)
    await handle_disconnect_use_case.execute(_command(running_room, alice.id.value))
    (_delay, action) = grace_scheduler.pending[str(running_room.code)]

    # the run loop already finalized and claimed the match by timer
    match = match_store.get(running_room.code)
    assert match is not None
    match.finish_by_timer(now=NOW + dt.timedelta(seconds=90))
    match_store.remove(running_room.code)

    await action()

    # the loser trigger stays silent: no frame, no save, no stats
    assert _frame_types(realtime_gateway) == [RealtimeEventType.PLAYER_DISCONNECTED]
    assert match_repository.saved == []
    assert player_repository.stats_calls == []


@pytest.mark.asyncio
async def test_both_left_finalizes_aborted_and_closes_room(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    running_room: Room,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    alice, bob = running_room.players
    _connect(connection_registry, running_room)

    await handle_disconnect_use_case.execute(_command(running_room, alice.id.value))
    await handle_disconnect_use_case.execute(_command(running_room, bob.id.value))

    assert _frame_types(realtime_gateway) == [
        RealtimeEventType.PLAYER_DISCONNECTED,
        RealtimeEventType.MATCH_FINISHED,
    ]
    payload = _last_payload(realtime_gateway)
    assert payload["reason"] == "aborted"
    assert payload["winner_id"] is None
    assert payload["draw"] is False

    # KC-D4: aborted is never persisted, no stats — nobody left to credit
    assert match_repository.saved == []
    assert player_repository.stats_calls == []
    assert match_store.get(running_room.code) is None

    assert room_repository.deleted == [running_room.code]
    assert [
        (closed.code, closed.reason) for closed in realtime_gateway.closed_rooms
    ] == [(running_room.code, RoomCloseReason.SERVER)]
    assert connection_registry.list_room(running_room.code) == []
    assert grace_scheduler.pending == {}


@pytest.mark.asyncio
async def test_unknown_room_is_silent_and_the_dead_slot_is_released(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    player_id = PlayerId.generate()
    code = RoomCode("A7K2")
    connection_registry.add(code, player_id, "socket", now=NOW)

    await handle_disconnect_use_case.execute(
        HandleDisconnectCommand(
            room_code=code.value,
            player_id=player_id.value,
            reason="left",
            connection="socket",
        )
    )

    assert connection_registry.list_room(code) == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_expired_waiting_room_is_left_to_the_sweeper(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    connection_registry: FakeConnectionRegistry,
    room_repository: FakeRoomRepository,
    joined_room: Room,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _connect(connection_registry, joined_room)
    clock.set(joined_room.expires_at)
    alice = joined_room.players[0]

    await handle_disconnect_use_case.execute(_command(joined_room, alice.id.value))

    # the slot is released, but the expired lobby is the sweeper's to close
    assert len(connection_registry.list_room(joined_room.code)) == 1
    assert room_repository.saved_rooms == []
    assert room_repository.deleted == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_last_socket_leaving_a_finished_room_deletes_the_tombstone(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    connection_registry: FakeConnectionRegistry,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room.close()
    room_repository.seed_aggregate(room)
    _connect(connection_registry, room)
    alice, bob = room.players

    await handle_disconnect_use_case.execute(_command(room, alice.id.value))
    assert room_repository.deleted == []  # bob's socket is still attached

    await handle_disconnect_use_case.execute(_command(room, bob.id.value))

    assert room_repository.deleted == [room.code]
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_registry(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await handle_disconnect_use_case.execute(
            HandleDisconnectCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
                reason="left",
                connection="socket",
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await handle_disconnect_use_case.execute(
            HandleDisconnectCommand(
                room_code="A7K2",
                player_id="not-a-uuid",
                reason="left",
                connection="socket",
            )
        )

    assert connection_registry.entries == {}
    assert room_repository.for_update_lookups == []


@pytest.mark.asyncio
async def test_superseded_socket_close_does_not_evict_the_reconnection(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    connection_registry: FakeConnectionRegistry,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _connect(connection_registry, joined_room)
    alice = joined_room.players[0]
    live = object()
    connection_registry.add(joined_room.code, alice.id, live, now=NOW)  # KC-D3

    await handle_disconnect_use_case.execute(_command(joined_room, alice.id.value))

    # the late close of the old socket must not touch the live reconnection
    assert [ref.handle for ref in connection_registry.list_room(joined_room.code)] == [
        live,
        _socket(joined_room, joined_room.players[1].id.value),
    ]
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_superseded_socket_close_during_match_does_not_start_grace(
    handle_disconnect_use_case: HandleDisconnectUseCase,
    connection_registry: FakeConnectionRegistry,
    running_room: Room,
    grace_scheduler: FakeGraceScheduler,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _connect(connection_registry, running_room)
    alice = running_room.players[0]
    live = object()
    connection_registry.add(running_room.code, alice.id, live, now=NOW)  # KC-D3

    await handle_disconnect_use_case.execute(_command(running_room, alice.id.value))

    assert realtime_gateway.broadcasts == []
    assert grace_scheduler.pending == {}
    live_ref = next(
        ref
        for ref in connection_registry.list_room(running_room.code)
        if ref.player_id == alice.id
    )
    assert live_ref.handle is live
