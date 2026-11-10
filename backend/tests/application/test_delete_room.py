import datetime as dt
from collections.abc import Callable

import pytest

from app.application.dto.commands import DeleteRoomCommand, FinishMatchCommand
from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RoomCloseReason
from app.application.exceptions import (
    ForbiddenError,
    RoomNotFoundError,
    UnauthenticatedError,
)
from app.application.use_cases import DeleteRoomUseCase
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, FinishReason
from app.domain.exceptions import InvalidRoomCodeError
from app.domain.value_objects import PlayerId, RoomCode
from tests.application.fakes import (
    ClosedRoom,
    FakeClock,
    FakePlayerRepository,
    FakeRealtimeGateway,
    FakeRoomRepository,
    FakeStartScheduler,
    StubFinishMatchUseCase,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)
CODE = RoomCode("A7K2")


async def _pending_deadline() -> None:
    return None


def _command(player_id: str, room_code: str = CODE.value) -> DeleteRoomCommand:
    return DeleteRoomCommand(room_code=room_code, player_id=player_id)


def _waiting(host: PlayerRecord) -> Room:
    return Room.create(
        Player(id=host.player_id, username=host.username),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        code=CODE,
        created_at=NOW,
    )


def _running(host: PlayerRecord, guest: PlayerRecord) -> Room:
    room = _waiting(host)
    room.add_player(
        Player(id=guest.player_id, username=guest.username),
        avatar_mode=AvatarMode.AVATAR,
    )
    for player in room.players:
        room.mark_ready(player.id, True)
    room.start_match(now=NOW)
    return room


@pytest.mark.asyncio
async def test_unknown_room_is_not_found(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(_command(existing_player.player_id.value))

    assert room_repository.for_update_lookups == [CODE]
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_finished_room_is_not_found(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _waiting(existing_player)
    room.close()
    room_repository.seed_aggregate(room)

    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(_command(existing_player.player_id.value))

    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_expired_waiting_room_is_not_found_on_read_path(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    clock: FakeClock,
) -> None:
    room = _waiting(existing_player)
    room_repository.seed_aggregate(room)
    clock.set(room.expires_at)

    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(_command(existing_player.player_id.value))

    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_non_host_cannot_delete_room(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    intruder = make_player_record("guest02")
    room_repository.seed_aggregate(_waiting(existing_player))
    player_repository.seed(intruder)

    with pytest.raises(ForbiddenError) as raised:
        await delete_room.execute(_command(intruder.player_id.value))

    assert raised.value.code == "FORBIDDEN"
    assert raised.value.details == {"player_id": intruder.player_id.value}
    assert player_repository.id_lookups == [intruder.player_id]
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_host_deletes_waiting_room_and_closes_realtime(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    clock: FakeClock,
) -> None:
    room_repository.seed_aggregate(_waiting(existing_player))
    clock.set(NOW)

    await delete_room.execute(_command(existing_player.player_id.value))

    assert room_repository.deleted == [CODE]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=CODE, reason=RoomCloseReason.HOST_DELETED)
    ]
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_waiting_delete_cancels_pending_autostart_deadline(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    start_scheduler: FakeStartScheduler,
    clock: FakeClock,
) -> None:
    room_repository.seed_aggregate(_waiting(existing_player))
    clock.set(NOW)
    # the all-ready moment had already scheduled an autostart deadline
    start_scheduler.pending[CODE.value] = (1.0, _pending_deadline)

    await delete_room.execute(_command(existing_player.player_id.value))

    # §7: the deadline dies with the room, before anything is torn down
    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == [CODE.value]
    assert room_repository.deleted == [CODE]


@pytest.mark.asyncio
async def test_failed_delete_keeps_autostart_deadline_pending(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    existing_player: PlayerRecord,
    make_player_record: Callable[..., PlayerRecord],
    start_scheduler: FakeStartScheduler,
    clock: FakeClock,
) -> None:
    intruder = make_player_record("guest02")
    room_repository.seed_aggregate(_waiting(existing_player))
    player_repository.seed(intruder)
    clock.set(NOW)
    start_scheduler.pending[CODE.value] = (1.0, _pending_deadline)

    with pytest.raises(ForbiddenError):
        await delete_room.execute(_command(intruder.player_id.value))

    # cancellation is part of the success path: a rejected delete leaves the
    # deadline alone
    assert start_scheduler.pending == {CODE.value: (1.0, _pending_deadline)}
    assert start_scheduler.canceled == []
    assert room_repository.deleted == []


@pytest.mark.asyncio
async def test_host_deletes_running_room_and_closes_realtime(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    existing_player: PlayerRecord,
    make_player_record: Callable[..., PlayerRecord],
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    clock: FakeClock,
) -> None:
    guest = make_player_record("guest02")
    player_repository.seed(guest)
    room_repository.seed_aggregate(_running(existing_player, guest))
    clock.set(NOW)

    await delete_room.execute(_command(existing_player.player_id.value))

    assert finish_match.finished == [
        FinishMatchCommand(room_code=CODE.value, reason=FinishReason.ABORTED)
    ]
    assert room_repository.deleted == [CODE]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=CODE, reason=RoomCloseReason.HOST_DELETED)
    ]


@pytest.mark.asyncio
async def test_running_room_can_be_deleted_after_ttl(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    existing_player: PlayerRecord,
    make_player_record: Callable[..., PlayerRecord],
    clock: FakeClock,
) -> None:
    guest = make_player_record("guest02")
    player_repository.seed(guest)
    running = _running(existing_player, guest)
    room_repository.seed_aggregate(running)
    clock.set(running.expires_at + dt.timedelta(hours=1))

    await delete_room.execute(_command(existing_player.player_id.value))

    # TTL does not own a running match (KC-R6): the host may still delete it
    assert room_repository.deleted == [CODE]


@pytest.mark.asyncio
async def test_second_delete_is_room_not_found(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    clock: FakeClock,
) -> None:
    room_repository.seed_aggregate(_waiting(existing_player))
    clock.set(NOW)
    command = _command(existing_player.player_id.value)

    await delete_room.execute(command)

    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(command)

    assert room_repository.deleted == [CODE]


@pytest.mark.asyncio
async def test_decision_is_made_on_the_locked_aggregate_only(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    existing_player: PlayerRecord,
    make_player_record: Callable[..., PlayerRecord],
    finish_match: StubFinishMatchUseCase,
) -> None:
    guest = make_player_record("guest02")
    player_repository.seed(guest)
    # no plain read record exists: a match that started under the lock must
    # still be seen as running and aborted, never deleted as a lobby
    room_repository.seed_aggregate(_running(existing_player, guest))

    await delete_room.execute(_command(existing_player.player_id.value))

    assert room_repository.code_lookups == []
    assert room_repository.for_update_lookups == [CODE]
    assert finish_match.finished == [
        FinishMatchCommand(room_code=CODE.value, reason=FinishReason.ABORTED)
    ]


@pytest.mark.asyncio
async def test_anonymous_caller_is_rejected_before_room_lookup(
    delete_room: DeleteRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
) -> None:
    caller_id = PlayerId.generate()
    room_repository.seed_aggregate(_waiting(existing_player))

    with pytest.raises(UnauthenticatedError):
        await delete_room.execute(_command(caller_id.value))

    assert player_repository.id_lookups == [caller_id]
    assert room_repository.for_update_lookups == []
    assert room_repository.code_lookups == []


@pytest.mark.asyncio
async def test_malformed_room_code_is_rejected_before_ports(
    delete_room: DeleteRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await delete_room.execute(_command(PlayerId.generate().value, room_code="AB01"))

    assert player_repository.id_lookups == []
    assert room_repository.for_update_lookups == []
