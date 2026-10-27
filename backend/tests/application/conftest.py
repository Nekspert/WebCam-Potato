from datetime import UTC, datetime

import pytest

from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.application.use_cases import (
    CreateGuestPlayerUseCase,
    CreateRoomUseCase,
    GetCurrentPlayerUseCase,
    GetRoomUseCase,
)
from app.core.config import FrontendConfig, GameRulesConfig
from app.domain.enums import RoomState
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import (
    FakeClock,
    FakeCodeGenerator,
    FakePlayerRepository,
    FakeRateLimiter,
    FakeRoomRepository,
    FakeTokenService,
)


@pytest.fixture()
def player_repository() -> FakePlayerRepository:
    return FakePlayerRepository()


@pytest.fixture()
def token_service() -> FakeTokenService:
    return FakeTokenService()


@pytest.fixture()
def create_guest_player(
    player_repository: FakePlayerRepository,
    token_service: FakeTokenService,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> CreateGuestPlayerUseCase:
    return CreateGuestPlayerUseCase(
        _players=player_repository,
        _tokens=token_service,
        _limiter=rate_limiter,
        _rules=game_rules,
    )


@pytest.fixture()
def room_repository() -> FakeRoomRepository:
    return FakeRoomRepository()


@pytest.fixture()
def get_current_player(
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
) -> GetCurrentPlayerUseCase:
    return GetCurrentPlayerUseCase(_players=player_repository, _rooms=room_repository)


@pytest.fixture()
def get_room(
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> GetRoomUseCase:
    return GetRoomUseCase(
        _rooms=room_repository,
        _clock=clock,
        _limiter=rate_limiter,
        _rules=game_rules,
    )


@pytest.fixture()
def existing_player_record() -> PlayerRecord:
    return PlayerRecord(
        player_id=PlayerId.generate(),
        username=Username("guest01"),
        wins=7,
        losses=3,
        created_at=datetime(2023, 5, 6, 7, 8, 9, tzinfo=UTC),
        matches_played=12,
    )


@pytest.fixture()
def existing_player(
    player_repository: FakePlayerRepository,
    existing_player_record: PlayerRecord,
) -> PlayerRecord:
    player_repository.seed(existing_player_record)
    return existing_player_record


@pytest.fixture()
def active_room_record(existing_player_record: PlayerRecord) -> RoomRecord:
    return RoomRecord(
        code=RoomCode("A7K2"),
        host_player_id=existing_player_record.player_id,
        status=RoomState.WAITING,
        max_players=2,
        players=[],
        created_at=datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC),
        expires_at=datetime(2024, 1, 2, 3, 10, 5, tzinfo=UTC),
    )


@pytest.fixture()
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture()
def code_generator() -> FakeCodeGenerator:
    return FakeCodeGenerator(codes=["A7K2", "B8L3"])


@pytest.fixture()
def rate_limiter() -> FakeRateLimiter:
    return FakeRateLimiter()


@pytest.fixture()
def game_rules() -> GameRulesConfig:
    return GameRulesConfig(
        room_existing_timeout=90,
        rooms_per_minute=3,
        guest_auth_per_minute=4,
        room_lookup_per_minute=5,
        max_players=4,
    )


@pytest.fixture()
def frontend_config() -> FrontendConfig:
    return FrontendConfig(frontend_url="https://play.example")


@pytest.fixture()
def create_room(
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    clock: FakeClock,
    code_generator: FakeCodeGenerator,
    rate_limiter: FakeRateLimiter,
    frontend_config: FrontendConfig,
    game_rules: GameRulesConfig,
) -> CreateRoomUseCase:
    return CreateRoomUseCase(
        _rooms=room_repository,
        _players=player_repository,
        _clock=clock,
        _generator=code_generator,
        _limiter=rate_limiter,
        _frontend=frontend_config,
        _rules=game_rules,
    )
