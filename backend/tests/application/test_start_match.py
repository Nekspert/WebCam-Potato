import asyncio
import datetime as dt

import pytest

from app.application.dto.commands import StartMatchCommand
from app.application.dto.realtime import RealtimeEventType
from app.application.exceptions import RoomNotFoundError
from app.application.use_cases import StartMatchUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import RoomCode, Username
from tests.application.fakes import (
    FakeClock,
    FakeMatchStore,
    FakeRealtimeGateway,
    FakeRoomRepository,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _room(*, all_ready: bool = True) -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    if all_ready:
        for player in room.players:
            room.mark_ready(player.id, True)
    return room


def _command(room: Room) -> StartMatchCommand:
    return StartMatchCommand(room_code=str(room.code))


@pytest.fixture()
def ready_room(room_repository: FakeRoomRepository) -> Room:
    room = _room()
    room_repository.seed_aggregate(room)
    return room


@pytest.fixture()
def started_room(
    ready_room: Room,
    match_rules: GameRulesConfig,
    match_store: FakeMatchStore,
) -> Room:
    match = ready_room.start_match(now=NOW)
    match.start(match_rules, now=NOW)
    match_store.put(match)
    return ready_room


def _payload(realtime_gateway: FakeRealtimeGateway, room: Room) -> dict:
    (code, event) = realtime_gateway.broadcasts[0]
    assert code == room.code
    assert event.type == RealtimeEventType.GAME_STARTED
    return event.data


@pytest.mark.asyncio
async def test_start_puts_active_match_and_saves_running_room(
    start_match_use_case: StartMatchUseCase,
    ready_room: Room,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await start_match_use_case.execute(_command(ready_room))

    match = match_store.get(ready_room.code)
    assert match is not None
    assert match.is_active
    assert len(match_store.list()) == 1

    assert len(room_repository.saved_rooms) == 1
    assert room_repository.saved_rooms[0].state == RoomState.RUNNING
    record = room_repository.room_records[str(ready_room.code)]
    assert record.status == RoomState.RUNNING

    assert len(realtime_gateway.broadcasts) == 1


@pytest.mark.asyncio
async def test_saved_room_links_the_live_match(
    start_match_use_case: StartMatchUseCase,
    ready_room: Room,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
) -> None:
    await start_match_use_case.execute(_command(ready_room))

    match = match_store.get(ready_room.code)
    assert match is not None
    assert room_repository.saved_rooms[0].current_match_id == match.match_id.value


@pytest.mark.asyncio
async def test_game_started_payload_matches_contract(
    start_match_use_case: StartMatchUseCase,
    ready_room: Room,
    match_rules: GameRulesConfig,
    realtime_gateway: FakeRealtimeGateway,
    match_store: FakeMatchStore,
) -> None:
    await start_match_use_case.execute(_command(ready_room))

    payload = _payload(realtime_gateway, ready_room)
    assert set(payload.keys()) == {"match_id", "duration_sec", "tick_rate", "geometry"}
    assert payload["duration_sec"] == match_rules.match_duration
    assert payload["tick_rate"] == match_rules.tick_rate

    geometry = payload["geometry"]
    assert set(geometry.keys()) == {
        "players",
        "arena",
        "sectors",
        "ball_radius",
        "cursor_radius",
    }
    assert geometry["players"] == 2
    sector_ids = {sector["player_id"] for sector in geometry["sectors"]}
    match = match_store.get(ready_room.code)
    assert sector_ids == {str(pid) for pid in match.player_ids}


@pytest.mark.asyncio
async def test_not_ready_players_reject_before_store(
    start_match_use_case: StartMatchUseCase,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room(all_ready=False)
    room_repository.seed_aggregate(room)

    with pytest.raises(InvalidRoomStateError):
        await start_match_use_case.execute(_command(room))

    assert match_store.get(room.code) is None
    assert room_repository.saved_rooms == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_unknown_room_is_not_found(
    start_match_use_case: StartMatchUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(RoomNotFoundError) as raised:
        await start_match_use_case.execute(StartMatchCommand(room_code="A7K2"))

    assert raised.value.code == "ROOM_NOT_FOUND"
    assert room_repository.for_update_lookups == [RoomCode("A7K2")]


@pytest.mark.asyncio
async def test_finished_room_is_not_found(
    start_match_use_case: StartMatchUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    room = _room()
    room.close()
    room_repository.seed_aggregate(room)

    with pytest.raises(RoomNotFoundError) as raised:
        await start_match_use_case.execute(_command(room))

    assert raised.value.code == "ROOM_NOT_FOUND"


@pytest.mark.asyncio
async def test_expired_waiting_room_is_not_found(
    start_match_use_case: StartMatchUseCase,
    ready_room: Room,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
) -> None:
    clock.set(ready_room.expires_at)

    with pytest.raises(RoomNotFoundError) as raised:
        await start_match_use_case.execute(_command(ready_room))

    assert raised.value.code == "ROOM_NOT_FOUND"
    assert room_repository.saved_rooms == []


@pytest.mark.asyncio
async def test_live_match_makes_repeat_execute_a_no_op(
    start_match_use_case: StartMatchUseCase,
    started_room: Room,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    saved_before = len(room_repository.saved_rooms)
    broadcast_before = len(realtime_gateway.broadcasts)

    await start_match_use_case.execute(_command(started_room))

    assert len(match_store.list()) == 1
    assert len(room_repository.saved_rooms) == saved_before
    assert len(realtime_gateway.broadcasts) == broadcast_before


@pytest.mark.asyncio
async def test_parallel_executes_start_the_match_once(
    start_match_use_case: StartMatchUseCase,
    ready_room: Room,
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await asyncio.gather(
        start_match_use_case.execute(_command(ready_room)),
        start_match_use_case.execute(_command(ready_room)),
    )

    assert len(match_store.list()) == 1
    assert len(realtime_gateway.broadcasts) == 1
    assert len(room_repository.saved_rooms) == 1


@pytest.mark.asyncio
async def test_failed_room_commit_does_not_publish_a_live_match(
    start_match_use_case,
    ready_room,
    room_repository,
    match_store,
) -> None:
    room_repository.save_error = InvalidRoomStateError()
    with pytest.raises(InvalidRoomStateError):
        await start_match_use_case.execute(_command(ready_room))
    assert match_store.get(ready_room.code) is None
