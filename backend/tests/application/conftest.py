from datetime import UTC, datetime

import pytest

from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.application.use_cases import CreateGuestPlayerUseCase, GetCurrentPlayerUseCase
from app.domain.enums import RoomState
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import (
    FakePlayerRepository,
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
) -> CreateGuestPlayerUseCase:
    return CreateGuestPlayerUseCase(_players=player_repository, _tokens=token_service)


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
