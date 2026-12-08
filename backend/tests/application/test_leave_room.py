import datetime as dt

import pytest

from app.application.dto.commands import FinishMatchCommand, LeaveRoomCommand
from app.application.dto.realtime import RealtimeEventType
from app.application.use_cases import LeaveRoomUseCase
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, FinishReason
from app.domain.exceptions import InvalidPlayerIdError, InvalidRoomCodeError
from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import (
    FakeClock,
    FakeRealtimeGateway,
    FakeRoomRepository,
    FakeStartScheduler,
    StubFinishMatchUseCase,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _waiting_room() -> Room:
    """Waiting lobby: alice (host) and bob."""
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


def _single_member_room() -> Room:
    return Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )


def _running_room() -> Room:
    room = _waiting_room()
    for player in room.players:
        room.mark_ready(player.id, True)
    room.start_match(now=NOW)
    return room


def _command(room: Room, player_id: PlayerId | str) -> LeaveRoomCommand:
    value = player_id.value if isinstance(player_id, PlayerId) else player_id
    return LeaveRoomCommand(room_code=room.code.value, player_id=value)


@pytest.mark.asyncio
async def test_waiting_member_leave_cancels_deadline_even_if_delivery_fails(
    leave_room,
    room_repository,
    realtime_gateway,
    start_scheduler,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)

    async def pending() -> None:
        pass

    start_scheduler.schedule(room.code, delay_seconds=3, action=pending)
    realtime_gateway.broadcast_error = RuntimeError("transport failed")
    with pytest.raises(RuntimeError):
        await leave_room.execute(_command(room, room.host_player_id))
    assert start_scheduler.pending == {}


@pytest.mark.asyncio
async def test_waiting_member_leave_removes_member_saves_and_broadcasts(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    alice, bob = room.players

    await leave_room.execute(_command(room, alice.id))

    assert room.member_ready(alice.id) is None
    assert room.member_ready(bob.id) is False
    assert room_repository.saved_rooms == [room]
    assert room_repository.for_update_lookups == [room.code]
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []
    assert realtime_gateway.sent == []

    assert len(realtime_gateway.broadcasts) == 1
    (code, event) = realtime_gateway.broadcasts[0]
    assert code == room.code
    assert event.type == RealtimeEventType.PLAYER_LEFT
    assert event.data == {"player_id": alice.id.value, "reason": "left"}
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_waiting_leave_cancels_pending_autostart_deadline(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    start_scheduler: FakeStartScheduler,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    start_scheduler.pending[room.code.value] = (1.5, _pending_deadline)

    await leave_room.execute(_command(room, room.players[1].id))

    assert start_scheduler.pending == {}
    assert start_scheduler.canceled == [room.code.value]


@pytest.mark.asyncio
async def test_last_member_leave_keeps_the_room_for_the_ttl_sweeper(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _single_member_room()
    room_repository.seed_aggregate(room)

    await leave_room.execute(_command(room, room.players[0].id))

    # KC-R4/R6: an explicit leave never deletes the record instantly;
    # an empty waiting room is reaped by the TTL sweeper.
    assert room.player_count == 0
    assert room_repository.saved_rooms == [room]
    assert room_repository.deleted == []
    assert realtime_gateway.closed_rooms == []


@pytest.mark.asyncio
async def test_repeated_leave_is_a_silent_no_op(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    alice = room.players[0]

    await leave_room.execute(_command(room, alice.id))
    saved_after_first = list(room_repository.saved_rooms)
    broadcasts_after_first = list(realtime_gateway.broadcasts)

    await leave_room.execute(_command(room, alice.id))

    assert room_repository.saved_rooms == saved_after_first
    assert realtime_gateway.broadcasts == broadcasts_after_first
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_unknown_room_is_a_silent_no_op(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    await leave_room.execute(
        LeaveRoomCommand(room_code="A7K2", player_id=PlayerId.generate().value)
    )

    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_finished_room_leave_is_a_silent_no_op(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _waiting_room()
    room.close()
    room_repository.seed_aggregate(room)

    await leave_room.execute(_command(room, room.players[0].id))

    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_expired_waiting_room_leave_is_a_silent_no_op(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    clock.set(room.expires_at)

    await leave_room.execute(_command(room, room.players[0].id))

    assert room.member_ready(room.players[0].id) is False  # untouched
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_stranger_leave_is_a_silent_no_op(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _waiting_room()
    room_repository.seed_aggregate(room)
    stranger = PlayerId.generate()

    await leave_room.execute(_command(room, stranger))

    assert room.player_count == 2
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []
    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_running_member_leave_forfeits_immediately_without_grace(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    start_scheduler: FakeStartScheduler,
) -> None:
    room = _running_room()
    room_repository.seed_aggregate(room)
    bob = room.players[1]

    await leave_room.execute(_command(room, bob.id))

    # explicit exit during a match = refusal to continue: no grace, no lobby
    # frame — FinishMatch is the single owner of match_finished{forfeit}
    assert finish_match.finished == [
        FinishMatchCommand(
            room_code=room.code.value,
            reason=FinishReason.FORFEIT,
            player_id=bob.id.value,
        )
    ]
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []
    assert realtime_gateway.closed_rooms == []
    assert start_scheduler.canceled == []


@pytest.mark.asyncio
async def test_running_stranger_leave_does_not_forfeit(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
    finish_match: StubFinishMatchUseCase,
) -> None:
    room = _running_room()
    room_repository.seed_aggregate(room)

    await leave_room.execute(_command(room, PlayerId.generate()))

    assert finish_match.finished == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_io(
    leave_room: LeaveRoomUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await leave_room.execute(
            LeaveRoomCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await leave_room.execute(
            LeaveRoomCommand(room_code="A7K2", player_id="not-a-uuid")
        )

    assert room_repository.for_update_lookups == []


async def _pending_deadline() -> None:
    raise AssertionError("the cancelled autostart deadline must not fire")
