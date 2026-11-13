from datetime import UTC, datetime, timedelta

import pytest

from app.application.dto.commands import CreateRoomCommand
from app.application.dto.read_models import PlayerRecord, RoomRecord
from app.application.dto.results import RoomPlayerResult
from app.application.exceptions import (
    ActiveRoomConflictError,
    AlreadyInRoomError,
    RoomCodeConflictError,
    TooManyRequestsError,
    UnauthenticatedError,
)
from app.application.use_cases import CreateRoomUseCase
from app.core.config import GameRulesConfig
from app.domain.enums import AvatarMode, RoomState
from app.domain.value_objects import PlayerId, RoomCode
from tests.application.fakes import (
    FakeClock,
    FakeCodeGenerator,
    FakePlayerRepository,
    FakeRateLimiter,
    FakeRoomRepository,
    RateLimitCall,
)

pytestmark = pytest.mark.unit


def _command(player: PlayerRecord) -> CreateRoomCommand:
    return CreateRoomCommand(player_id=player.player_id.value)


@pytest.mark.asyncio
async def test_returns_created_room_with_contract_fields(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    clock: FakeClock,
    game_rules: GameRulesConfig,
) -> None:
    result = await create_room.execute(_command(existing_player))

    assert result.room_code == "A7K2"
    assert result.host_player_id == existing_player.player_id.value
    assert result.status == RoomState.WAITING.value
    assert result.max_players == game_rules.max_players
    assert result.players == [
        RoomPlayerResult(
            player_id=existing_player.player_id.value,
            username=existing_player.username.value,
            ready=False,
        )
    ]
    assert result.created_at == clock.now()
    assert result.expires_at == clock.now() + timedelta(
        seconds=game_rules.room_existing_timeout
    )


@pytest.mark.asyncio
async def test_persists_room_with_host_config_and_expiry(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    game_rules: GameRulesConfig,
) -> None:
    await create_room.execute(_command(existing_player))

    assert len(room_repository.created) == 1
    room = room_repository.created[0]
    assert room.code == RoomCode("A7K2")
    assert room.host_player_id == existing_player.player_id
    assert room.max_players == game_rules.max_players
    assert room.created_at == clock.now()
    assert room.expires_at == clock.now() + timedelta(
        seconds=game_rules.room_existing_timeout
    )
    assert room.members[0].ready is False


@pytest.mark.asyncio
async def test_creates_host_in_webcam_mode_until_join_room(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
) -> None:
    await create_room.execute(_command(existing_player))

    assert room_repository.created[0].members[0].avatar_mode is AvatarMode.WEBCAM


@pytest.mark.asyncio
async def test_uses_clock_time_for_created_at_and_expiry(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    clock: FakeClock,
    game_rules: GameRulesConfig,
) -> None:
    now = datetime(2030, 5, 6, 7, 8, 9, tzinfo=UTC)
    clock.set(now)

    result = await create_room.execute(_command(existing_player))

    assert result.created_at == now
    assert result.expires_at == now + timedelta(
        seconds=game_rules.room_existing_timeout
    )


@pytest.mark.asyncio
async def test_builds_share_url_from_frontend_config(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
) -> None:
    result = await create_room.execute(_command(existing_player))

    assert result.share_url == "https://play.example/join/A7K2"


@pytest.mark.asyncio
async def test_checks_rate_limit_with_player_scoped_policy(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> None:
    await create_room.execute(_command(existing_player))

    assert rate_limiter.calls == [
        RateLimitCall(
            key=f"rooms:{existing_player.player_id.value}",
            limit=game_rules.rooms_per_minute,
            window_sec=60,
        )
    ]


@pytest.mark.asyncio
async def test_rejects_rate_limited_request_after_identity_check(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> None:
    rate_limiter.allowed = False

    with pytest.raises(TooManyRequestsError) as raised:
        await create_room.execute(_command(existing_player))

    assert raised.value.details["limit"] == game_rules.rooms_per_minute
    assert raised.value.details["window_sec"] == 60
    assert raised.value.details["retry_after_sec"] == 60
    assert player_repository.id_lookups == [existing_player.player_id]
    assert room_repository.active_lookups == []
    assert room_repository.created == []


@pytest.mark.asyncio
async def test_unknown_player_is_unauthenticated_even_when_rate_limited(
    create_room: CreateRoomUseCase,
    player_repository: FakePlayerRepository,
    rate_limiter: FakeRateLimiter,
) -> None:
    rate_limiter.allowed = False
    player_id = PlayerId.generate()

    with pytest.raises(UnauthenticatedError):
        await create_room.execute(CreateRoomCommand(player_id=player_id.value))

    assert player_repository.id_lookups == [player_id]
    assert rate_limiter.calls == []


@pytest.mark.asyncio
async def test_unknown_player_is_unauthenticated_without_room_side_effects(
    create_room: CreateRoomUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
) -> None:
    player_id = PlayerId.generate()

    with pytest.raises(UnauthenticatedError):
        await create_room.execute(CreateRoomCommand(player_id=player_id.value))

    assert player_repository.id_lookups == [player_id]
    assert room_repository.active_lookups == []
    assert room_repository.created == []


@pytest.mark.asyncio
async def test_rejects_player_already_in_active_room(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
    code_generator: FakeCodeGenerator,
) -> None:
    room_repository.seed_active(waiting_room_record)

    with pytest.raises(AlreadyInRoomError) as raised:
        await create_room.execute(_command(existing_player))

    assert raised.value.details["room_code"] == waiting_room_record.code.value
    assert room_repository.active_lookups == [existing_player.player_id]
    assert room_repository.created == []
    assert code_generator.calls == 0


@pytest.mark.asyncio
async def test_uses_first_generated_code(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    code_generator: FakeCodeGenerator,
) -> None:
    result = await create_room.execute(_command(existing_player))

    assert code_generator.issued == [RoomCode("A7K2")]
    assert result.room_code == "A7K2"


@pytest.mark.asyncio
async def test_retries_when_generated_code_is_taken(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    code_generator: FakeCodeGenerator,
    waiting_room_record: RoomRecord,
) -> None:
    room_repository.seed_room(waiting_room_record)

    result = await create_room.execute(_command(existing_player))

    assert code_generator.issued == [RoomCode("A7K2"), RoomCode("B8L3")]
    assert result.room_code == "B8L3"
    assert [room.code for room in room_repository.created] == [RoomCode("B8L3")]


@pytest.mark.asyncio
async def test_retries_when_storage_rejects_code_race(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    code_generator: FakeCodeGenerator,
) -> None:
    room_repository.create_errors.append(RoomCodeConflictError("code taken"))

    result = await create_room.execute(_command(existing_player))

    assert code_generator.issued == [RoomCode("A7K2"), RoomCode("B8L3")]
    assert result.room_code == "B8L3"
    assert [room.code for room in room_repository.created] == [RoomCode("B8L3")]


@pytest.mark.asyncio
async def test_translates_storage_active_room_conflict(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
) -> None:
    room_repository.create_errors.append(
        ActiveRoomConflictError(
            "Player already has an active room",
            {"room_code": "Z9Y8"},
        )
    )

    with pytest.raises(AlreadyInRoomError) as raised:
        await create_room.execute(_command(existing_player))

    assert raised.value.details == {"room_code": "Z9Y8"}


@pytest.mark.asyncio
async def test_active_room_conflict_falls_back_to_repository_lookup(
    create_room: CreateRoomUseCase,
    existing_player: PlayerRecord,
    room_repository: FakeRoomRepository,
    waiting_room_record: RoomRecord,
) -> None:
    room_repository.create_errors.append(ActiveRoomConflictError("conflict"))
    room_repository.active_room_on_create_error = waiting_room_record

    with pytest.raises(AlreadyInRoomError) as raised:
        await create_room.execute(_command(existing_player))

    assert raised.value.details == {"room_code": waiting_room_record.code.value}
