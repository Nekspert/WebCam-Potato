import datetime as dt

import pytest

from app.application.dto.commands import ReconnectCommand
from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RealtimeEventType
from app.application.exceptions import RoomNotFoundError, UnauthenticatedError
from app.application.use_cases import HandleReconnectUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode
from app.domain.exceptions import (
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidRoomStateError,
    NotInRoomError,
)
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import (
    FakeClock,
    FakeConnectionRegistry,
    FakeGraceScheduler,
    FakeMatchStore,
    FakePlayerRepository,
    FakeRealtimeGateway,
    FakeRoomRepository,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)
CODE = RoomCode("A7K2")
GRACE_SEC = 10.0


async def _pending_deadline() -> None:
    return None


def _lobby() -> Room:
    """Alice (webcam, host) and Bob (avatar), nobody ready yet."""
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        code=CODE,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


def _seed_players(player_repository: FakePlayerRepository, room: Room) -> None:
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


def _command(player_id: PlayerId | str, connection: str) -> ReconnectCommand:
    value = player_id.value if isinstance(player_id, PlayerId) else player_id
    return ReconnectCommand(
        room_code=CODE.value, player_id=value, connection=connection
    )


@pytest.fixture()
def running(
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    match_rules: GameRulesConfig,
    clock: FakeClock,
) -> Room:
    room = _lobby()
    _seed_players(player_repository, room)
    for player in room.players:
        room.mark_ready(player.id, True)
    match = room.start_match(now=NOW)
    match.start(match_rules, now=NOW)
    match_store.put(match)
    room_repository.seed_aggregate(room)
    room_repository.seed_room(room_repository.record_of(room))
    clock.set(NOW)
    return room


@pytest.mark.asyncio
async def test_return_registers_the_socket_and_resumes_the_match(
    handle_reconnect: HandleReconnectUseCase,
    running: Room,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
    realtime_gateway: FakeRealtimeGateway,
    room_repository: FakeRoomRepository,
) -> None:
    alice, bob = running.players
    connection_registry.add(CODE, bob.id, "bob-socket", now=NOW)
    grace_scheduler.schedule(CODE, delay_seconds=GRACE_SEC, action=_pending_deadline)

    superseded = await handle_reconnect.execute(_command(alice.id, "alice-new"))

    assert superseded is None
    assert {
        ref.player_id: ref.handle for ref in connection_registry.list_room(CODE)
    } == {
        alice.id: "alice-new",
        bob.id: "bob-socket",
    }
    assert grace_scheduler.pending == {}
    assert grace_scheduler.canceled == [CODE.value]
    assert room_repository.saved_rooms == []
    assert room_repository.deleted == []
    assert realtime_gateway.closed_sockets == []

    # the opponent learns the player is back: broadcast, not only to the returning socket
    assert [(code, event.type) for code, event in realtime_gateway.broadcasts] == [
        (CODE, RealtimeEventType.MATCH_RESUMED)
    ]
    resumed = realtime_gateway.broadcasts[0][1].data
    assert set(resumed.keys()) == {"players"}
    assert resumed["players"] == [
        {
            "player_id": alice.id.value,
            "username": "alice",
            "avatar_mode": "webcam",
        },
        {
            "player_id": bob.id.value,
            "username": "bob",
            "avatar_mode": "avatar",
        },
    ]

    # the returning socket gets the layout and a fresh snapshot, addressed
    assert [
        (code, player, event.type) for code, player, event in realtime_gateway.sent
    ] == [
        (CODE, alice.id, RealtimeEventType.GAME_STARTED),
        (CODE, alice.id, RealtimeEventType.GAME_STATE),
    ]
    layout = realtime_gateway.sent[0][2].data
    assert "geometry" in layout
    assert layout["match_id"] == running.current_match_id


@pytest.mark.asyncio
async def test_return_supersedes_the_live_socket_and_hands_it_back(
    handle_reconnect: HandleReconnectUseCase,
    running: Room,
    connection_registry: FakeConnectionRegistry,
) -> None:
    alice, _bob = running.players
    connection_registry.add(CODE, alice.id, "alice-old", now=NOW)

    superseded = await handle_reconnect.execute(_command(alice.id, "alice-new"))

    # KC-D3: the new socket owns the slot; presentation closes the returned one
    assert superseded == "alice-old"
    handles = {ref.player_id: ref.handle for ref in connection_registry.list_room(CODE)}
    assert handles[alice.id] == "alice-new"


@pytest.mark.asyncio
async def test_connection_is_registered_before_the_grace_is_cancelled(
    running: Room,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    connection_registry: FakeConnectionRegistry,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    class _RegistrySeenAtCancel(FakeGraceScheduler):
        """Records who the registry holds at the moment the deadline is cancelled."""

        def __init__(self) -> None:
            super().__init__()
            self.seen_at_cancel: list[set[PlayerId]] = []

        def cancel(self, room_code: RoomCode) -> None:
            self.seen_at_cancel.append(
                {ref.player_id for ref in connection_registry.list_room(room_code)}
            )
            super().cancel(room_code)

    grace = _RegistrySeenAtCancel()
    use_case = HandleReconnectUseCase(
        _rooms=room_repository,
        _players=player_repository,
        _match_store=match_store,
        _connections=connection_registry,
        _grace=grace,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
    )
    alice, _bob = running.players

    await use_case.execute(_command(alice.id, "alice-new"))

    # a deadline firing in the gap would see alice back and do nothing
    assert grace.seen_at_cancel == [{alice.id}]


@pytest.mark.asyncio
async def test_lobby_is_not_a_match_so_reconnect_is_rejected(
    handle_reconnect: HandleReconnectUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    lobby = _lobby()
    _seed_players(player_repository, lobby)
    room_repository.seed_aggregate(lobby)
    room_repository.seed_room(room_repository.record_of(lobby))
    alice, _bob = lobby.players

    with pytest.raises(InvalidRoomStateError) as raised:
        await handle_reconnect.execute(_command(alice.id, "alice-new"))

    assert raised.value.code == "INVALID_ROOM_STATE"
    assert connection_registry.list_room(CODE) == []
    assert grace_scheduler.canceled == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_finished_room_is_not_found(
    handle_reconnect: HandleReconnectUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    room = _lobby()
    _seed_players(player_repository, room)
    room.close()
    room_repository.seed_aggregate(room)
    room_repository.seed_room(room_repository.record_of(room))
    alice, _bob = room.players

    with pytest.raises(RoomNotFoundError) as raised:
        await handle_reconnect.execute(_command(alice.id, "alice-new"))

    assert raised.value.code == "ROOM_NOT_FOUND"
    assert connection_registry.list_room(CODE) == []
    assert grace_scheduler.canceled == []


@pytest.mark.asyncio
async def test_expired_lobby_is_not_found_on_the_read_path(
    handle_reconnect: HandleReconnectUseCase,
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    clock: FakeClock,
) -> None:
    lobby = _lobby()
    _seed_players(player_repository, lobby)
    room_repository.seed_room(room_repository.record_of(lobby))
    clock.set(lobby.expires_at)
    alice, _bob = lobby.players

    with pytest.raises(RoomNotFoundError):
        await handle_reconnect.execute(_command(alice.id, "alice-new"))

    assert connection_registry.list_room(CODE) == []


@pytest.mark.asyncio
async def test_stranger_is_not_in_room_and_changes_nothing(
    handle_reconnect: HandleReconnectUseCase,
    running: Room,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    stranger = Player(username=Username("carol"))
    player_repository.seed(
        PlayerRecord(
            player_id=stranger.id,
            username=stranger.username,
            wins=0,
            losses=0,
            matches_played=0,
            created_at=NOW,
        )
    )
    grace_scheduler.schedule(CODE, delay_seconds=GRACE_SEC, action=_pending_deadline)

    with pytest.raises(NotInRoomError) as raised:
        await handle_reconnect.execute(_command(stranger.id, "carol-socket"))

    assert raised.value.code == "NOT_IN_ROOM"
    assert connection_registry.list_room(CODE) == []
    assert grace_scheduler.canceled == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_running_room_without_a_live_match_is_not_found(
    handle_reconnect: HandleReconnectUseCase,
    running: Room,
    match_store: FakeMatchStore,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
) -> None:
    match_store.remove(CODE)
    alice, _bob = running.players
    grace_scheduler.schedule(CODE, delay_seconds=GRACE_SEC, action=_pending_deadline)

    with pytest.raises(RoomNotFoundError):
        await handle_reconnect.execute(_command(alice.id, "alice-new"))

    assert connection_registry.list_room(CODE) == []
    assert grace_scheduler.canceled == []


@pytest.mark.asyncio
async def test_unknown_player_is_unauthenticated_before_the_room_lookup(
    handle_reconnect: HandleReconnectUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    caller = PlayerId.generate()

    with pytest.raises(UnauthenticatedError):
        await handle_reconnect.execute(_command(caller, "socket"))

    assert room_repository.code_lookups == []


@pytest.mark.asyncio
async def test_unknown_room_is_not_found(
    handle_reconnect: HandleReconnectUseCase,
    player_repository: FakePlayerRepository,
    connection_registry: FakeConnectionRegistry,
) -> None:
    lobby = _lobby()
    _seed_players(player_repository, lobby)
    alice, _bob = lobby.players

    with pytest.raises(RoomNotFoundError):
        await handle_reconnect.execute(_command(alice.id, "alice-new"))

    assert connection_registry.list_room(CODE) == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_io(
    handle_reconnect: HandleReconnectUseCase,
    player_repository: FakePlayerRepository,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await handle_reconnect.execute(
            ReconnectCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
                connection="socket",
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await handle_reconnect.execute(
            ReconnectCommand(
                room_code=CODE.value, player_id="not-a-uuid", connection="s"
            )
        )

    assert player_repository.id_lookups == []
