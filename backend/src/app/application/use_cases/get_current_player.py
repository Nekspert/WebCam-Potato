from dataclasses import dataclass

from app.application.dto.commands import GetCurrentPlayerQuery
from app.application.dto.results import PlayerProfileResult
from app.application.exceptions import UnauthenticatedError
from app.application.ports import PlayerRepository
from app.application.ports.room_repository import RoomRepository
from app.domain.value_objects import PlayerId


@dataclass(frozen=True, slots=True, kw_only=True)
class GetCurrentPlayerUseCase:
    """Current player: get current player by player_id."""

    _players: PlayerRepository
    _rooms: RoomRepository

    async def execute(self, command: GetCurrentPlayerQuery) -> PlayerProfileResult:
        player_id = PlayerId(command.player_id)

        existing = await self._players.find_by_id(player_id)

        if existing is not None:
            record = existing
        else:
            raise UnauthenticatedError(message="Unknown player identity")

        current_room = await self._rooms.find_active_by_player(player_id)

        return PlayerProfileResult(
            player_id=record.player_id.value,
            username=record.username.value,
            wins=record.wins,
            losses=record.losses,
            matches_played=record.matches_played,
            created_at=record.created_at,
            current_room_code=current_room.code.value if current_room else None,
        )
