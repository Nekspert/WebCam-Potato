import datetime as dt

import pytest

from app.application.dto.commands import SetReadyCommand
from app.application.dto.realtime import RealtimeEventType
from app.application.exceptions import RoomNotFoundError
from app.application.use_cases import SetReadyUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import (
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidRoomStateError,
    NotInRoomError,
)
from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import (
    FakeClock,
    FakeMatchStore,
    FakeRealtimeGateway,
    FakeRoomRepository,
    FakeStartScheduler,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _room(*, ready: bool = False) -> Room:
    """Alice (webcam, host) vs Bob (avatar); nobody ready unless asked."""
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    if ready:
        for player in room.players:
            room.mark_ready(player.id, True)
    return room


def _command(room: Room, player_id: str, *, ready: bool) -> SetReadyCommand:
    return SetReadyCommand(room_code=str(room.code), player_id=player_id, ready=ready)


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
) -> Room:
    room = _room(ready=True)
    room_repository.seed_aggregate(room)
    match = room.start_match(now=NOW)
    match.start(match_rules, now=NOW)
    match_store.put(match)
    return room


def _ready_changed_events(
    realtime_gateway: FakeRealtimeGateway,
) -> list[tuple[PlayerId, bool]]:
    return [
        (event.data["player_id"], event.data["ready"])
        for _code, event in realtime_gateway.broadcasts
        if event.type is RealtimeEventType.READY_CHANGED
    ]


@pytest.mark.asyncio
async def test_first_ready_broadcasts_saves_and_schedules_nothing(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice = joined_room.players[0]

    await set_ready_use_case.execute(_command(joined_room, alice.id.value, ready=True))

    assert len(realtime_gateway.broadcasts) == 1
    (code, event) = realtime_gateway.broadcasts[0]
    assert code == joined_room.code
    assert event.type == RealtimeEventType.READY_CHANGED
    assert set(event.data.keys()) == {"player_id", "ready"}
    assert event.data["player_id"] == alice.id.value
    assert event.data["ready"] is True

    assert len(room_repository.saved_rooms) == 1
    saved = room_repository.saved_rooms[0]
    assert saved.member_ready(alice.id) is True
    assert saved.member_ready(joined_room.players[1].id) is False

    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == []


@pytest.mark.asyncio
async def test_second_ready_schedules_autostart_deadline(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    match_rules: GameRulesConfig,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice, bob = joined_room.players
    joined_room.mark_ready(alice.id, True)

    await set_ready_use_case.execute(_command(joined_room, bob.id.value, ready=True))

    assert list(start_scheduler.pending) == [str(joined_room.code)]
    (delay, action) = start_scheduler.pending[str(joined_room.code)]
    assert delay == float(match_rules.autostart)
    assert callable(action)


@pytest.mark.asyncio
async def test_duplicate_ready_and_duplicate_unready_are_silent_no_ops(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    all_ready_room = _room(ready=True)
    room_repository.seed_aggregate(all_ready_room)
    ready_alice, ready_bob = all_ready_room.players
    idle_alice = joined_room.players[0]

    # both are already ready: repeat "ready" frames are duplicates
    await set_ready_use_case.execute(
        _command(all_ready_room, ready_bob.id.value, ready=True)
    )
    await set_ready_use_case.execute(
        _command(all_ready_room, ready_alice.id.value, ready=True)
    )
    # nobody is ready yet: a repeat "unready" frame is a duplicate
    await set_ready_use_case.execute(
        _command(joined_room, idle_alice.id.value, ready=False)
    )

    assert realtime_gateway.broadcasts == []
    assert room_repository.saved_rooms == []
    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == []


@pytest.mark.asyncio
async def test_unready_cancels_pending_deadline(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice, bob = joined_room.players
    joined_room.mark_ready(alice.id, True)
    await set_ready_use_case.execute(_command(joined_room, bob.id.value, ready=True))
    assert start_scheduler.pending != {}

    await set_ready_use_case.execute(_command(joined_room, bob.id.value, ready=False))

    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == [str(joined_room.code)]
    assert len(room_repository.saved_rooms) == 2
    assert room_repository.saved_rooms[-1].member_ready(bob.id) is False
    assert _ready_changed_events(realtime_gateway) == [
        (bob.id.value, True),
        (bob.id.value, False),
    ]


@pytest.mark.asyncio
async def test_deadline_fires_and_starts_the_match(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice, bob = joined_room.players
    joined_room.mark_ready(alice.id, True)
    await set_ready_use_case.execute(_command(joined_room, bob.id.value, ready=True))
    (_delay, action) = start_scheduler.pending[str(joined_room.code)]

    await action()

    match = match_store.get(joined_room.code)
    assert match is not None
    assert match.is_active
    assert room_repository.saved_rooms[-1].state is RoomState.RUNNING
    assert realtime_gateway.broadcasts[-1][1].type is RealtimeEventType.GAME_STARTED


@pytest.mark.asyncio
async def test_stale_deadline_after_unready_starts_nothing(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice, bob = joined_room.players
    joined_room.mark_ready(alice.id, True)
    await set_ready_use_case.execute(_command(joined_room, bob.id.value, ready=True))
    (_delay, action) = start_scheduler.pending[str(joined_room.code)]

    # the roster changed before the deadline: bob unreadied through the domain
    joined_room.mark_ready(bob.id, False)

    await action()

    assert match_store.get(joined_room.code) is None
    assert realtime_gateway.broadcasts[-1][1].type is RealtimeEventType.READY_CHANGED


@pytest.mark.asyncio
async def test_stranger_is_not_in_room(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    realtime_gateway: FakeRealtimeGateway,
    room_repository: FakeRoomRepository,
    start_scheduler: FakeStartScheduler,
) -> None:
    with pytest.raises(NotInRoomError):
        await set_ready_use_case.execute(
            _command(joined_room, PlayerId.generate().value, ready=True)
        )

    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []
    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == []


@pytest.mark.asyncio
async def test_ready_after_the_match_started_is_rejected(
    set_ready_use_case: SetReadyUseCase,
    running_room: Room,
    realtime_gateway: FakeRealtimeGateway,
    room_repository: FakeRoomRepository,
    start_scheduler: FakeStartScheduler,
) -> None:
    alice = running_room.players[0]

    with pytest.raises(InvalidRoomStateError):
        await set_ready_use_case.execute(
            _command(running_room, alice.id.value, ready=True)
        )

    assert realtime_gateway.broadcasts == []
    assert room_repository.saved_rooms == []
    assert start_scheduler.pending == {}


@pytest.mark.asyncio
async def test_expired_waiting_room_is_not_found(
    set_ready_use_case: SetReadyUseCase,
    joined_room: Room,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
) -> None:
    clock.set(joined_room.expires_at)

    with pytest.raises(RoomNotFoundError) as raised:
        await set_ready_use_case.execute(
            _command(joined_room, joined_room.players[0].id.value, ready=True)
        )

    assert raised.value.code == "ROOM_NOT_FOUND"
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_finished_room_is_not_found(
    set_ready_use_case: SetReadyUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room(ready=True)
    room.close()
    room_repository.seed_aggregate(room)

    with pytest.raises(RoomNotFoundError) as raised:
        await set_ready_use_case.execute(
            _command(room, room.players[0].id.value, ready=True)
        )

    assert raised.value.code == "ROOM_NOT_FOUND"
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_storage(
    set_ready_use_case: SetReadyUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await set_ready_use_case.execute(
            SetReadyCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
                ready=True,
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await set_ready_use_case.execute(
            SetReadyCommand(room_code="A7K2", player_id="not-a-uuid", ready=True)
        )

    assert room_repository.for_update_lookups == []
