from collections.abc import Callable
from datetime import timedelta

import pytest

from app.application.dto.commands import DeleteRoomCommand, FinishMatchCommand
from app.application.dto.read_models import PlayerRecord, RoomRecord
from app.application.dto.realtime import RoomCloseReason
from app.application.exceptions import (
    ForbiddenError,
    RoomNotFoundError,
    UnauthenticatedError,
)
from app.application.use_cases import DeleteRoomUseCase
from app.domain.enums import FinishReason
from app.domain.exceptions import InvalidRoomCodeError
from app.domain.value_objects import PlayerId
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


async def _pending_deadline() -> None:
    return None


def _command(
    player_id: str,
    room_code: str = "A7K2",
) -> DeleteRoomCommand:
    return DeleteRoomCommand(room_code=room_code, player_id=player_id)


@pytest.mark.asyncio
async def test_room_not_found(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    waiting_room_record: RoomRecord,
    finish_match: StubFinishMatchUseCase,
) -> None:
    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(
            _command(existing_player.player_id.value, waiting_room_record.code.value)
        )

    assert room_repository.code_lookups == [waiting_room_record.code]

    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_raise_not_found_when_room_in_finish_state(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    finished_room_record: RoomRecord,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room_repository.seed_room(finished_room_record)

    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(
            _command(existing_player.player_id.value, finished_room_record.code.value)
        )

    assert room_repository.code_lookups == [finished_room_record.code]

    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_expired_waiting_room_is_not_found_on_read_path(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
    existing_player: PlayerRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    clock: FakeClock,
) -> None:
    room_repository.seed_room(waiting_room_record)
    clock.set(waiting_room_record.expires_at)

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
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    waiting_room_record: RoomRecord,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    intruder = make_player_record("guest02")

    room_repository.seed_room(waiting_room_record)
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
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room_repository.seed_room(waiting_room_record)

    await delete_room.execute(
        _command(existing_player.player_id.value, waiting_room_record.code.value)
    )

    assert room_repository.deleted == [waiting_room_record.code]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=waiting_room_record.code, reason=RoomCloseReason.HOST_DELETED)
    ]
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_waiting_delete_cancels_pending_autostart_deadline(
    delete_room: DeleteRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> None:
    room_repository.seed_room(waiting_room_record)
    # the all-ready moment had already scheduled an autostart deadline
    start_scheduler.pending[waiting_room_record.code.value] = (
        1.0,
        _pending_deadline,
    )

    await delete_room.execute(
        _command(existing_player.player_id.value, waiting_room_record.code.value)
    )

    # §7: the deadline dies with the room, before anything is torn down
    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == [waiting_room_record.code.value]
    assert room_repository.deleted == [waiting_room_record.code]


@pytest.mark.asyncio
async def test_failed_delete_keeps_autostart_deadline_pending(
    delete_room: DeleteRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
    make_player_record: Callable[..., PlayerRecord],
    start_scheduler: FakeStartScheduler,
) -> None:
    intruder = make_player_record("guest02")
    room_repository.seed_room(waiting_room_record)
    player_repository.seed(intruder)
    start_scheduler.pending[waiting_room_record.code.value] = (
        1.0,
        _pending_deadline,
    )

    with pytest.raises(ForbiddenError):
        await delete_room.execute(_command(intruder.player_id.value))

    # cancellation is part of the success path: a failed delete leaves the
    # deadline alone (its fire would be a no-op anyway — loser trigger silent)
    assert start_scheduler.pending == {
        waiting_room_record.code.value: (1.0, _pending_deadline)
    }
    assert start_scheduler.canceled == []
    assert room_repository.deleted == []


@pytest.mark.asyncio
async def test_host_deletes_running_room_and_closes_realtime(
    delete_room: DeleteRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    running_room_record: RoomRecord,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room_repository.seed_room(running_room_record)

    await delete_room.execute(
        _command(existing_player.player_id.value, running_room_record.code.value)
    )

    assert room_repository.deleted == [running_room_record.code]
    assert realtime_gateway.closed_rooms == [
        ClosedRoom(code=running_room_record.code, reason=RoomCloseReason.HOST_DELETED)
    ]
    assert finish_match.finished == [
        FinishMatchCommand(
            room_code=running_room_record.code.value, reason=FinishReason.ABORTED
        )
    ]


@pytest.mark.asyncio
async def test_running_room_can_be_deleted_after_ttl(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    running_room_record: RoomRecord,
    existing_player: PlayerRecord,
) -> None:
    room_repository.seed_room(running_room_record)
    clock.set(running_room_record.expires_at + timedelta(hours=1))

    await delete_room.execute(_command(existing_player.player_id.value))

    assert room_repository.deleted == [running_room_record.code]


@pytest.mark.asyncio
async def test_second_delete_is_room_not_found(
    delete_room: DeleteRoomUseCase,
    room_repository: FakeRoomRepository,
    existing_player: PlayerRecord,
    waiting_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(waiting_room_record)
    command = _command(existing_player.player_id.value, waiting_room_record.code.value)

    await delete_room.execute(command)

    with pytest.raises(RoomNotFoundError):
        await delete_room.execute(command)

    assert room_repository.deleted == [waiting_room_record.code]


@pytest.mark.asyncio
async def test_anonymous_caller_is_rejected_before_room_lookup(
    delete_room: DeleteRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
) -> None:
    caller_id = PlayerId.generate()
    room_repository.seed_room(waiting_room_record)

    with pytest.raises(UnauthenticatedError):
        await delete_room.execute(
            _command(caller_id.value, waiting_room_record.code.value)
        )

    assert player_repository.id_lookups == [caller_id]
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
    assert room_repository.code_lookups == []
