import datetime as dt
from collections.abc import Callable

import pytest

from app.application.dto.commands import JoinRoomCommand
from app.application.dto.read_models import PlayerRecord, RoomRecord
from app.application.dto.realtime import RealtimeEventType
from app.application.exceptions import (
    ActiveRoomConflictError,
    AlreadyInRoomError,
    RoomNotFoundError,
    TooManyRequestsError,
    UnauthenticatedError,
)
from app.application.use_cases import JoinRoomUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import (
    InvalidAvatarModeError,
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidRoomStateError,
    RoomClosedError,
    RoomFullError,
    UsernameTakenError,
)
from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import (
    FakeClock,
    FakeConnectionRegistry,
    FakePlayerRepository,
    FakeRateLimiter,
    FakeRealtimeGateway,
    FakeRoomRepository,
    RateLimitCall,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)
WINDOW_SEC = 60


def _room(*, max_players: int = 2) -> Room:
    """Waiting lobby: alice (webcam, host) is the only member."""
    return Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
        max_players=max_players,
    )


def _started_room() -> Room:
    """Running match: alice vs bob, both ready."""
    room = _room()
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    for player in room.players:
        room.mark_ready(player.id, True)
    room.start_match(now=NOW)
    return room


def _command(
    room: Room,
    player_id: str,
    *,
    avatar_mode: str = "avatar",
    connection: object = object(),
) -> JoinRoomCommand:
    return JoinRoomCommand(
        room_code=room.code.value,
        player_id=player_id,
        avatar_mode=avatar_mode,
        connection=connection,
    )


def _record(room: Room) -> RoomRecord:
    return RoomRecord(
        code=room.code,
        host_player_id=room.host_player_id,
        status=room.state,
        max_players=room.max_players,
        players=[],
        created_at=room.created_at,
        expires_at=room.expires_at,
    )


def _seed_joiner(
    player_repository: FakePlayerRepository,
    make_player_record: Callable[..., PlayerRecord],
    *,
    username: str = "bob",
) -> PlayerRecord:
    record = make_player_record(username)
    player_repository.seed(record)
    return record


@pytest.mark.asyncio
async def test_join_adds_player_saves_and_sends_both_frames(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    rate_limiter: FakeRateLimiter,
    realtime_gateway: FakeRealtimeGateway,
    match_rules: GameRulesConfig,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)

    await join_room.execute(_command(room, bob.player_id.value))

    assert room.player_count == 2
    added = room.members[1]
    assert added.player.id == bob.player_id
    assert added.ready is False
    assert added.avatar_mode is AvatarMode.AVATAR
    assert room_repository.saved_rooms == [room]
    assert room_repository.for_update_lookups == [room.code]
    assert room_repository.active_lookups == [bob.player_id]

    assert rate_limiter.calls == [
        RateLimitCall(
            key=f"join_room:{bob.player_id.value}",
            limit=match_rules.join_room_per_minute,
            window_sec=WINDOW_SEC,
        )
    ]
    assert len(rate_limiter.decisions) == 1

    assert len(realtime_gateway.sent) == 1
    (code, player_id, joined_event) = realtime_gateway.sent[0]
    assert code == room.code
    assert player_id == bob.player_id
    assert joined_event.type == RealtimeEventType.ROOM_JOINED
    assert set(joined_event.data.keys()) == {
        "room_code",
        "self",
        "players",
        "status",
        "host_player_id",
    }
    assert joined_event.data["room_code"] == room.code.value
    assert joined_event.data["status"] == "waiting"
    assert joined_event.data["host_player_id"] == room.host_player_id.value
    assert joined_event.data["self"] == {
        "player_id": bob.player_id.value,
        "username": "bob",
        "avatar_mode": "avatar",
    }
    assert joined_event.data["players"] == [
        {
            "player_id": room.players[0].id.value,
            "username": "alice",
            "avatar_mode": "webcam",
        },
        {
            "player_id": bob.player_id.value,
            "username": "bob",
            "avatar_mode": "avatar",
        },
    ]

    assert len(realtime_gateway.broadcasts) == 1
    (broadcast_code, broadcast_event) = realtime_gateway.broadcasts[0]
    assert broadcast_code == room.code
    assert broadcast_event.type == RealtimeEventType.PLAYER_JOINED
    assert broadcast_event.data == {
        "player_id": bob.player_id.value,
        "username": "bob",
        "avatar_mode": "avatar",
    }


@pytest.mark.asyncio
async def test_duplicate_join_is_idempotent(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    bob = _seed_joiner(player_repository, make_player_record)
    room.add_player(
        Player(id=bob.player_id, username=bob.username),
        avatar_mode=AvatarMode.AVATAR,
    )
    room_repository.seed_aggregate(room)

    await join_room.execute(_command(room, bob.player_id.value))

    # KC-J2: current state returned, no save, no repeated player_joined,
    # and no ALREADY_IN_ROOM (the active-room lookup is never reached)
    assert room_repository.saved_rooms == []
    assert room_repository.active_lookups == []
    assert realtime_gateway.broadcasts == []
    assert len(realtime_gateway.sent) == 1
    (code, player_id, event) = realtime_gateway.sent[0]
    assert code == room.code
    assert player_id == bob.player_id
    assert event.type == RealtimeEventType.ROOM_JOINED
    assert [p["player_id"] for p in event.data["players"]] == [
        room.host_player_id.value,
        bob.player_id.value,
    ]


@pytest.mark.asyncio
async def test_member_rejoin_into_running_room_is_invalid_state(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _started_room()
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(InvalidRoomStateError):
        await join_room.execute(_command(room, bob.player_id.value))

    # KC-R7: reconnection into a running match belongs to HandleReconnect
    assert room_repository.saved_rooms == []
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_stranger_join_into_running_room_is_invalid_state(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _started_room()
    room_repository.seed_aggregate(room)
    carol = _seed_joiner(player_repository, make_player_record, username="carol")

    with pytest.raises(InvalidRoomStateError) as raised:
        await join_room.execute(_command(room, carol.player_id.value))

    assert raised.value.details["state"] == "running"
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_join_finished_room_is_closed_error(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room.close()
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(RoomClosedError) as raised:
        await join_room.execute(_command(room, bob.player_id.value))

    assert raised.value.code == "ROOM_CLOSED"
    assert room_repository.saved_rooms == []
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_third_player_gets_room_full(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    room_repository.seed_aggregate(room)
    carol = _seed_joiner(player_repository, make_player_record, username="carol")

    with pytest.raises(RoomFullError) as raised:
        await join_room.execute(_command(room, carol.player_id.value))

    assert raised.value.code == "ROOM_FULL"
    assert room.player_count == 2
    assert room_repository.saved_rooms == []
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_duplicate_username_is_rejected(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    impostor = _seed_joiner(player_repository, make_player_record, username="alice")

    with pytest.raises(UsernameTakenError) as raised:
        await join_room.execute(_command(room, impostor.player_id.value))

    assert raised.value.code == "USERNAME_TAKEN"
    assert room_repository.saved_rooms == []
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_player_in_another_active_room_gets_already_in_room(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    other = _room()
    room_repository.seed_active(_record(other))
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(AlreadyInRoomError) as raised:
        await join_room.execute(_command(room, bob.player_id.value))

    assert raised.value.details == {"room_code": other.code.value}
    assert room_repository.active_lookups == [bob.player_id]
    assert room.player_count == 1
    assert room_repository.saved_rooms == []
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_active_record_pointing_to_the_same_room_does_not_block_join(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    room_repository.seed_active(_record(room))
    bob = _seed_joiner(player_repository, make_player_record)

    await join_room.execute(_command(room, bob.player_id.value))

    # the aggregate is the source of truth; a same-room read model is not
    # ALREADY_IN_ROOM (defensive against stale reads / join races)
    assert room.player_count == 2
    assert len(realtime_gateway.sent) == 1


@pytest.mark.asyncio
async def test_unknown_room_is_not_found(
    join_room: JoinRoomUseCase,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(RoomNotFoundError):
        await join_room.execute(
            JoinRoomCommand(
                room_code="A7K2",
                player_id=bob.player_id.value,
                avatar_mode="avatar",
                connection=object(),
            )
        )

    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_expired_waiting_room_is_not_found(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    clock.set(room.expires_at)
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(RoomNotFoundError) as raised:
        await join_room.execute(_command(room, bob.player_id.value))

    # KC-R6: read-path TTL fires before the sweeper does
    assert raised.value.code == "ROOM_NOT_FOUND"
    assert room_repository.saved_rooms == []
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_unknown_player_identity_is_unauthenticated(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    rate_limiter: FakeRateLimiter,
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    unknown = PlayerId.generate()

    with pytest.raises(UnauthenticatedError):
        await join_room.execute(_command(room, unknown.value))

    # §0.6 order: identity before the rate limit and room rules
    assert rate_limiter.calls == []
    assert room_repository.for_update_lookups == []


@pytest.mark.asyncio
async def test_rate_limited_join_reports_exact_retry_after(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    rate_limiter: FakeRateLimiter,
    match_rules: GameRulesConfig,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)
    rate_limiter.allowed = False

    with pytest.raises(TooManyRequestsError) as raised:
        await join_room.execute(_command(room, bob.player_id.value))

    assert raised.value.details == {
        "limit": match_rules.join_room_per_minute,
        "window_sec": WINDOW_SEC,
        "retry_after_sec": WINDOW_SEC,
    }
    # consume gave the exact window remainder; the room was never touched
    assert rate_limiter.decisions[0].allowed is False
    assert room_repository.for_update_lookups == []
    assert room_repository.saved_rooms == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_io(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    rate_limiter: FakeRateLimiter,
) -> None:
    room = _room()

    with pytest.raises(InvalidRoomCodeError):
        await join_room.execute(
            JoinRoomCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
                avatar_mode="avatar",
                connection=object(),
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await join_room.execute(
            JoinRoomCommand(
                room_code=room.code.value,
                player_id="not-a-uuid",
                avatar_mode="avatar",
                connection=object(),
            )
        )

    with pytest.raises(InvalidAvatarModeError) as raised:
        await join_room.execute(
            JoinRoomCommand(
                room_code=room.code.value,
                player_id=PlayerId.generate().value,
                avatar_mode="vr",
                connection=object(),
            )
        )

    assert raised.value.code == "VALIDATION_ERROR"
    assert rate_limiter.calls == []
    assert room_repository.for_update_lookups == []


@pytest.mark.asyncio
async def test_empty_conn_registry_after_invalid_room_state(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    player_repository: FakePlayerRepository,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room.state = RoomState.FINISHED
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(RoomClosedError):
        await join_room.execute(_command(room, bob.player_id.value))

    room.state = RoomState.RUNNING
    with pytest.raises(InvalidRoomStateError):
        await join_room.execute(_command(room, bob.player_id.value))

    other = _room()
    room_repository.seed_active(_record(other))
    bob = _seed_joiner(player_repository, make_player_record)
    room.state = RoomState.WAITING

    with pytest.raises(AlreadyInRoomError):
        await join_room.execute(_command(room, bob.player_id.value))

    assert len(connection_registry.entries) == 0


@pytest.mark.asyncio
async def test_same_connection_rejoin_is_not_superseded(
    join_room: JoinRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    """KC-J2: repeating ``join_room`` on the same socket is idempotent.

    The registry must not report the live handle as superseded: presentation
    would close the socket that is currently serving the player.
    """

    room = _room()
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)
    connection = object()

    await join_room.execute(_command(room, bob.player_id.value, connection=connection))
    superseded = await join_room.execute(
        _command(room, bob.player_id.value, connection=connection)
    )

    assert superseded is None
    assert len(connection_registry.entries) == 1
    assert (
        connection_registry.entries[(room.code.value, bob.player_id.value)][0]
        is connection
    )


@pytest.mark.asyncio
async def test_second_window_supersedes_the_first_socket(
    join_room: JoinRoomUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    """KC-J2 + KC-D3: the same member opens a SECOND WebSocket — a new
    browser tab while the first is still open.

    A "second window" means a second connection from the same player. The registry slot
    is associated with a (room, player) pair, not a socket: the second tab displaces
    the first, and the use case returns the handle of the FIRST tab as ``superseded``,
    so that the presentation layer can close it with a ``1000`` status code—otherwise,
    it would remain active "for no one": the slot no longer belongs to it, yet the
    socket remains open.
    """
    room = _room()
    room_repository.seed_aggregate(room)
    bob = _seed_joiner(player_repository, make_player_record)
    first = object()

    await join_room.execute(_command(room, bob.player_id.value, connection=first))

    second = object()
    superseded = await join_room.execute(
        _command(room, bob.player_id.value, connection=second)
    )

    assert superseded is first
    slot = connection_registry.entries[(room.code.value, bob.player_id.value)]
    assert slot[0] is second


@pytest.mark.asyncio
async def test_removed_conn_registry_after_room_error(
    join_room: JoinRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    make_player_record: Callable[..., PlayerRecord],
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    room_repository.save_error = InvalidRoomStateError()
    bob = _seed_joiner(player_repository, make_player_record)

    with pytest.raises(InvalidRoomStateError):
        await join_room.execute(_command(room, bob.player_id.value))

    assert len(connection_registry.entries) == 0


@pytest.mark.asyncio
async def test_membership_conflict_at_commit_reports_the_active_room(
    join_room,
    player_repository,
    room_repository,
    connection_registry,
    make_player_record,
) -> None:
    room = _room()
    room_repository.seed_aggregate(room)
    room_repository.save_error = ActiveRoomConflictError(details={"room_code": "WXYZ"})
    bob = _seed_joiner(player_repository, make_player_record)
    with pytest.raises(AlreadyInRoomError) as raised:
        await join_room.execute(_command(room, bob.player_id.value))
    assert raised.value.details == {"room_code": "WXYZ"}
    assert connection_registry.entries == {}
