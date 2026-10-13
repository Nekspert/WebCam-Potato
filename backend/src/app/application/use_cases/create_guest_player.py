from dataclasses import dataclass

from app.application.dto.commands import CreateGuestPlayerCommand
from app.application.dto.results import GuestPlayerResult
from app.application.ports import PlayerRepository, TokenService
from app.domain.entities import Player
from app.domain.value_objects import Username


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateGuestPlayerUseCase:
    """Guest login: reuse by nickname or create, then issue a token."""

    _players: PlayerRepository
    _tokens: TokenService

    async def execute(self, command: CreateGuestPlayerCommand) -> GuestPlayerResult:
        username = Username(command.username)

        existing = await self._players.find_by_username(username)
        is_new = existing is None

        if existing is None:
            record = await self._players.create(Player(username=username))
        else:
            record = existing

        token = self._tokens.issue(player_id=record.player_id, username=record.username)
        return GuestPlayerResult(
            player_id=record.player_id.value,
            username=record.username.value,
            token=token,
            created_at=record.created_at,
            is_new=is_new,
        )
