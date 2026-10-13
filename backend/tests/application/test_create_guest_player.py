import pytest

from app.application.dto.commands import CreateGuestPlayerCommand
from app.application.dto.read_models import PlayerRecord
from app.application.use_cases import CreateGuestPlayerUseCase
from app.domain.exceptions import InvalidUsernameError
from app.domain.value_objects import Username
from tests.application.fakes import FakePlayerRepository, FakeTokenService

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_creates_new_player_when_username_is_unknown(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
) -> None:
    result = await create_guest_player.execute(
        CreateGuestPlayerCommand(username="guest01"),
    )

    assert result.is_new is True
    assert len(player_repository.created_players) == 1
    assert player_repository.created_players[0].username == Username("guest01")


@pytest.mark.asyncio
async def test_reuses_existing_player_without_creating(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
    existing_player_record: PlayerRecord,
) -> None:
    player_repository.existing = existing_player_record

    result = await create_guest_player.execute(
        CreateGuestPlayerCommand(username="guest01"),
    )

    assert result.is_new is False
    assert result.player_id == existing_player_record.player_id.value
    assert result.created_at == existing_player_record.created_at
    assert player_repository.created_players == []


@pytest.mark.asyncio
async def test_looks_up_player_by_normalized_username(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
) -> None:
    await create_guest_player.execute(
        CreateGuestPlayerCommand(username="  guest01  "),
    )

    assert player_repository.lookups == [Username("guest01")]


@pytest.mark.asyncio
async def test_issued_token_with_resolved_player_identity(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
    token_service: FakeTokenService,
    existing_player_record: PlayerRecord,
) -> None:
    player_repository.existing = existing_player_record

    result = await create_guest_player.execute(
        CreateGuestPlayerCommand(username="guest01"),
    )

    assert token_service.issued == [
        (existing_player_record.player_id, Username("guest01")),
    ]
    assert result.token == f"token:{existing_player_record.player_id}"


@pytest.mark.asyncio
async def test_maps_created_record_fields_to_result(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
) -> None:
    result = await create_guest_player.execute(
        CreateGuestPlayerCommand(username="guest01"),
    )

    created = player_repository.created_records[0]

    assert isinstance(result.player_id, str)
    assert isinstance(result.username, str)
    assert result.player_id == created.player_id.value
    assert result.username == created.username.value
    assert result.created_at == created.created_at


@pytest.mark.asyncio
async def test_new_player_token_uses_created_record_identity(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
    token_service: FakeTokenService,
) -> None:
    result = await create_guest_player.execute(
        CreateGuestPlayerCommand(username="guest01"),
    )

    created = player_repository.created_records[0]

    assert token_service.issued == [(created.player_id, created.username)]
    assert result.player_id == created.player_id.value


@pytest.mark.asyncio
async def test_invalid_username_raises_before_touching_repository(
    create_guest_player: CreateGuestPlayerUseCase,
    player_repository: FakePlayerRepository,
    token_service: FakeTokenService,
) -> None:
    with pytest.raises(InvalidUsernameError):
        await create_guest_player.execute(
            CreateGuestPlayerCommand(username="ab"),
        )

    assert player_repository.lookups == []
    assert player_repository.created_players == []
    assert token_service.issued == []
