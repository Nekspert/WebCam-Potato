from dataclasses import replace
from datetime import timedelta

import pytest

from app.application.dto.commands import GetRoomQuery
from app.application.dto.read_models import RoomPlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.application.dto.results import RoomPlayerResult
from app.application.exceptions import RoomNotFoundError, TooManyRequestsError
from app.application.use_cases import GetRoomUseCase
from app.core.config import GameRulesConfig
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import InvalidRoomCodeError
from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import (
    FakeClock,
    FakeRateLimiter,
    FakeRoomRepository,
    RateLimitCall,
)

pytestmark = pytest.mark.unit

CLIENT_IP = "203.0.113.7"


def _query(room_code: str = "A7K2") -> GetRoomQuery:
    return GetRoomQuery(room_code=room_code, client_ip=CLIENT_IP)


@pytest.mark.asyncio
async def test_returns_room_details_for_anonymous_viewer(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    active_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(active_room_record)

    result = await get_room.execute(_query())

    assert result.room_code == active_room_record.code.value
    assert result.host_player_id == active_room_record.host_player_id.value
    assert result.status == RoomState.WAITING.value
    assert result.max_players == active_room_record.max_players
    assert result.created_at == active_room_record.created_at
    assert result.expires_at == active_room_record.expires_at


@pytest.mark.asyncio
async def test_maps_room_members_to_result_players(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    active_room_record: RoomRecord,
) -> None:
    member = RoomPlayerRecord(
        player_id=PlayerId.generate(),
        username=Username("guest01"),
        avatar_mode=AvatarMode.AVATAR,
        ready=True,
    )
    room_repository.seed_room(replace(active_room_record, players=[member]))

    result = await get_room.execute(_query())

    assert result.players == [
        RoomPlayerResult(
            player_id=member.player_id.value,
            username=member.username.value,
            ready=True,
        )
    ]


@pytest.mark.asyncio
async def test_malformed_code_is_validation_error(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(InvalidRoomCodeError) as raised:
        await get_room.execute(_query("AB01"))

    assert raised.value.code == "VALIDATION_ERROR"
    assert room_repository.code_lookups == []


@pytest.mark.asyncio
async def test_missing_room_is_not_found(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(RoomNotFoundError) as raised:
        await get_room.execute(_query())

    assert raised.value.code == "ROOM_NOT_FOUND"
    assert raised.value.details == {"room_code": "A7K2"}
    assert room_repository.code_lookups


@pytest.mark.asyncio
async def test_finished_room_is_not_found(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    active_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(replace(active_room_record, status=RoomState.FINISHED))

    with pytest.raises(RoomNotFoundError):
        await get_room.execute(_query())


@pytest.mark.asyncio
async def test_expired_waiting_room_is_not_found_on_read_path(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    active_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(active_room_record)
    clock.set(active_room_record.expires_at)

    with pytest.raises(RoomNotFoundError):
        await get_room.execute(_query())


@pytest.mark.asyncio
async def test_waiting_room_is_visible_before_expiry(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    active_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(active_room_record)
    clock.set(active_room_record.expires_at - timedelta(seconds=1))

    result = await get_room.execute(_query())

    assert result.room_code == active_room_record.code.value


@pytest.mark.asyncio
async def test_running_room_outlives_ttl(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    active_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(replace(active_room_record, status=RoomState.RUNNING))
    clock.set(active_room_record.expires_at + timedelta(hours=1))

    result = await get_room.execute(_query())

    assert result.status == RoomState.RUNNING.value


@pytest.mark.asyncio
async def test_checks_ip_rate_limit(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
    active_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(active_room_record)

    await get_room.execute(_query())

    assert rate_limiter.calls == [
        RateLimitCall(
            key=f"room_lookup:{CLIENT_IP}",
            limit=game_rules.room_lookup_per_minute,
            window_sec=60,
        )
    ]


@pytest.mark.asyncio
async def test_rate_limited_request_does_not_touch_room_registry(
    get_room: GetRoomUseCase,
    room_repository: FakeRoomRepository,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> None:
    rate_limiter.allowed = False

    with pytest.raises(TooManyRequestsError) as raised:
        await get_room.execute(_query())

    assert raised.value.details["limit"] == game_rules.room_lookup_per_minute
    assert raised.value.details["window_sec"] == 60
    assert raised.value.details["retry_after_sec"] == 60
    assert room_repository.code_lookups == []
