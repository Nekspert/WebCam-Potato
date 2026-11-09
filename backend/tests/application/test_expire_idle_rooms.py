import datetime as dt

import pytest

from app.application.dto.read_models import RoomRecord
from app.application.dto.realtime import RoomCloseReason
from app.application.use_cases import ExpireIdleRoomsUseCase
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode
from app.domain.value_objects import RoomCode, Username
from tests.application.fakes import (
    ClosedRoom,
    FakeClock,
    FakeRealtimeGateway,
    FakeRoomRepository,
    FakeStartScheduler,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)
CODE = RoomCode("A7K2")
OTHER_CODE = RoomCode("B3QZ")


def _lobby(
    *,
    code: RoomCode = CODE,
    created_at: dt.datetime = NOW,
    ttl: dt.timedelta = TTL,
) -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=ttl,
        code=code,
        created_at=created_at,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


def _start(room: Room, *, now: dt.datetime) -> Match:
    for player in room.players:
        room.mark_ready(player.id, True)
    return room.start_match(now=now)


class _SnapshotRoomRepository(FakeRoomRepository):
    """``find_expired`` returns what was frozen, not the live aggregates."""

    def __init__(self) -> None:
        super().__init__()
        self.snapshot: list[RoomRecord] = []

    def freeze(self, room: Room) -> None:
        self.snapshot.append(self._to_record(room))

    async def find_expired(self, now: dt.datetime) -> list[RoomRecord]:
        return list(self.snapshot)


class _OrderRecordingGateway(FakeRealtimeGateway):
    """Records how many rooms were already deleted when each close_room ran."""

    def __init__(self, rooms: FakeRoomRepository) -> None:
        super().__init__()
        self._rooms = rooms
        self.deleted_before_close: list[int] = []

    async def close_room(self, room_code: RoomCode, *, reason: RoomCloseReason) -> None:
        self.deleted_before_close.append(len(self._rooms.deleted))
        await super().close_room(room_code, reason=reason)


def _sweep(
    rooms: FakeRoomRepository,
    clock: FakeClock,
    gateway: FakeRealtimeGateway,
    scheduler: FakeStartScheduler,
) -> ExpireIdleRoomsUseCase:
    return ExpireIdleRoomsUseCase(
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
        _autostart=scheduler,
    )


@pytest.mark.asyncio
async def test_expired_lobby_is_deleted_closed_with_timeout_and_loses_autostart(
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    room = _lobby()
    room_repository.seed_aggregate(room)
    start_scheduler.pending[CODE.value] = (3.0, _pending_deadline)
    clock.set(room.expires_at)

    await expire_idle_rooms.execute()

    assert room_repository.deleted == [CODE]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=CODE, reason=RoomCloseReason.TIMEOUT)
    ]
    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == [CODE.value]


@pytest.mark.asyncio
async def test_expiry_boundary_is_inclusive_and_earlier_lobbies_survive(
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    expired = _lobby(code=CODE)
    alive = _lobby(code=OTHER_CODE, created_at=NOW + dt.timedelta(seconds=1))
    room_repository.seed_aggregate(expired)
    room_repository.seed_aggregate(alive)
    clock.set(expired.expires_at)  # exactly at expires_at: swept

    await expire_idle_rooms.execute()

    assert room_repository.deleted == [CODE]
    assert [closed.code for closed in realtime_gateway.closed_rooms] == [CODE]
    assert alive.is_waiting
    assert room_repository.saved_rooms == []


@pytest.mark.asyncio
async def test_running_and_finished_rooms_are_never_swept_by_ttl(
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    running = _lobby(code=CODE)
    _start(running, now=NOW)
    finished = _lobby(code=OTHER_CODE)
    finished.close()
    room_repository.seed_aggregate(running)
    room_repository.seed_aggregate(finished)
    clock.set(NOW + dt.timedelta(hours=1))  # long past both TTLs

    await expire_idle_rooms.execute()

    # KC-R6: the match owns the lifetime of a running room
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []


@pytest.mark.asyncio
async def test_room_started_after_the_snapshot_is_not_deleted(
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    rooms = _SnapshotRoomRepository()
    room = _lobby()
    rooms.seed_aggregate(room)
    rooms.freeze(room)  # snapshot: waiting and expired by the time of the sweep
    _start(room, now=NOW)  # the host starts the match right after the snapshot
    clock.set(room.expires_at)

    await _sweep(rooms, clock, realtime_gateway, start_scheduler).execute()

    assert rooms.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert start_scheduler.canceled == []


@pytest.mark.asyncio
async def test_lobby_recreated_under_the_same_code_is_not_deleted(
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    rooms = _SnapshotRoomRepository()
    stale = _lobby(code=CODE)
    rooms.freeze(stale)  # the snapshot still holds the expired lobby
    clock.set(stale.expires_at)
    fresh = _lobby(code=CODE, created_at=stale.expires_at)  # same code, new TTL
    rooms.seed_aggregate(fresh)

    await _sweep(rooms, clock, realtime_gateway, start_scheduler).execute()

    assert rooms.deleted == []
    assert realtime_gateway.closed_rooms == []


@pytest.mark.asyncio
async def test_all_expired_lobbies_are_swept_in_one_pass(
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    first = _lobby(code=CODE)
    second = _lobby(code=OTHER_CODE)
    room_repository.seed_aggregate(first)
    room_repository.seed_aggregate(second)
    start_scheduler.pending[OTHER_CODE.value] = (3.0, _pending_deadline)
    clock.set(second.expires_at)

    await expire_idle_rooms.execute()

    assert room_repository.deleted == [CODE, OTHER_CODE]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=CODE, reason=RoomCloseReason.TIMEOUT),
        ClosedRoom(code=OTHER_CODE, reason=RoomCloseReason.TIMEOUT),
    ]
    assert start_scheduler.canceled == [OTHER_CODE.value]


@pytest.mark.asyncio
async def test_record_is_deleted_before_sockets_are_closed(
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    start_scheduler: FakeStartScheduler,
) -> None:
    gateway = _OrderRecordingGateway(room_repository)
    room_repository.seed_aggregate(_lobby())
    clock.set(NOW + TTL)

    await _sweep(room_repository, clock, gateway, start_scheduler).execute()

    # a reconnect racing with the close must not find the room still alive
    assert gateway.deleted_before_close == [1]


@pytest.mark.asyncio
async def test_zero_ttl_lobby_expires_at_creation_tests_only(
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _lobby(ttl=dt.timedelta(0))
    room_repository.seed_aggregate(room)
    clock.set(NOW)

    await expire_idle_rooms.execute()

    assert room_repository.deleted == [CODE]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=CODE, reason=RoomCloseReason.TIMEOUT)
    ]


@pytest.mark.asyncio
async def test_nothing_expired_is_a_silent_no_op(
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    room = _lobby()
    room_repository.seed_aggregate(room)
    clock.set(room.expires_at - dt.timedelta(seconds=1))

    await expire_idle_rooms.execute()

    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert start_scheduler.canceled == []


async def _pending_deadline() -> None:
    raise AssertionError("the cancelled autostart deadline must not fire")
