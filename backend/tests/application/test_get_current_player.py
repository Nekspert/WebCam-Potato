import pytest

from app.application.dto.commands import GetCurrentPlayerQuery
from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.application.exceptions import UnauthenticatedError
from app.application.use_cases import GetCurrentPlayerUseCase
from app.domain.value_objects import PlayerId
from tests.application.fakes import FakePlayerRepository, FakeRoomRepository

pytestmark = pytest.mark.unit


def _query(record: PlayerRecord) -> GetCurrentPlayerQuery:
    return GetCurrentPlayerQuery(player_id=record.player_id.value)


@pytest.mark.asyncio
async def test_returns_profile_for_existing_player(
    get_current_player: GetCurrentPlayerUseCase,
    player_repository: FakePlayerRepository,
    existing_player_record: PlayerRecord,
) -> None:
    player_repository.existing = existing_player_record

    result = await get_current_player.execute(_query(existing_player_record))

    assert result.player_id == existing_player_record.player_id.value
    assert result.username == existing_player_record.username.value
    assert result.wins == existing_player_record.wins
    assert result.losses == existing_player_record.losses
    assert result.matches_played == existing_player_record.matches_played
    assert result.created_at == existing_player_record.created_at


@pytest.mark.asyncio
async def test_raises_unauthenticated_when_player_unknown(
    get_current_player: GetCurrentPlayerUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
) -> None:
    player_repository.existing = None

    with pytest.raises(UnauthenticatedError):
        await get_current_player.execute(
            GetCurrentPlayerQuery(player_id=PlayerId.generate().value),
        )

    assert room_repository.active_lookups == []


@pytest.mark.asyncio
async def test_returns_current_room_code_when_in_active_room(
    get_current_player: GetCurrentPlayerUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    existing_player_record: PlayerRecord,
    active_room_record: RoomRecord,
) -> None:
    player_repository.existing = existing_player_record
    room_repository.active_room = active_room_record

    result = await get_current_player.execute(_query(existing_player_record))

    assert result.current_room_code == active_room_record.code.value


@pytest.mark.asyncio
async def test_returns_none_current_room_code_when_no_active_room(
    get_current_player: GetCurrentPlayerUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    existing_player_record: PlayerRecord,
) -> None:
    player_repository.existing = existing_player_record
    room_repository.active_room = None

    result = await get_current_player.execute(_query(existing_player_record))

    assert result.current_room_code is None


@pytest.mark.asyncio
async def test_looks_up_player_and_active_room_by_player_id(
    get_current_player: GetCurrentPlayerUseCase,
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
    existing_player_record: PlayerRecord,
) -> None:
    player_repository.existing = existing_player_record

    await get_current_player.execute(_query(existing_player_record))

    assert player_repository.id_lookups == [existing_player_record.player_id]
    assert room_repository.active_lookups == [existing_player_record.player_id]
