from datetime import UTC, datetime

import pytest

from app.application.dto.read_models import PlayerRecord
from app.application.use_cases import CreateGuestPlayerUseCase
from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import FakePlayerRepository, FakeTokenService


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
def existing_player_record() -> PlayerRecord:
    """Сценарий KC-A2: игрок с таким ником уже зарегистрирован."""
    return PlayerRecord(
        player_id=PlayerId.generate(),
        username=Username("guest01"),
        wins=7,
        losses=3,
        created_at=datetime(2023, 5, 6, 7, 8, 9, tzinfo=UTC),
        # 7 wins + 3 losses + 2 draws: matches_played != wins + losses (contract §1.3).
        matches_played=12,
    )
