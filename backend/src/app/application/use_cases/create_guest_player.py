from dataclasses import dataclass

from app.application.dto.commands import CreateGuestPlayerCommand
from app.application.dto.results import GuestPlayerResult
from app.application.exceptions import TooManyRequestsError
from app.application.ports import PlayerRepository, RateLimiter, TokenService
from app.core.config import GameRulesConfig
from app.domain.entities import Player
from app.domain.value_objects import Username


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateGuestPlayerUseCase:
    """Guest login: rate-limit by IP, reuse by nickname or create, issue a token."""

    _players: PlayerRepository
    _tokens: TokenService
    _limiter: RateLimiter
    _rules: GameRulesConfig

    async def execute(self, command: CreateGuestPlayerCommand) -> GuestPlayerResult:
        username = Username(command.username)

        window_sec = 60
        decision = await self._limiter.consume(
            f"guest:{command.client_ip}",
            limit=self._rules.guest_auth_per_minute,
            window_sec=window_sec,
        )
        if not decision.allowed:
            raise TooManyRequestsError(
                message="Too many guest login attempts",
                details={
                    "limit": self._rules.guest_auth_per_minute,
                    "window_sec": window_sec,
                    "retry_after_sec": decision.retry_after_sec,
                },
            )

        existing = await self._players.find_by_username(username)
        is_new = existing is None

        if existing is None:
            player = await self._players.create(Player(username=username))
        else:
            player = existing

        token = self._tokens.issue(player_id=player.player_id, username=player.username)
        return GuestPlayerResult(
            player_id=player.player_id.value,
            username=player.username.value,
            token=token,
            created_at=player.created_at,
            is_new=is_new,
        )
