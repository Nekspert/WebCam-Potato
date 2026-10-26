from typing import Protocol

from app.application.dto.read_models import PlayerRecord
from app.domain.entities import Player
from app.domain.value_objects import PlayerId, Username


class PlayerRepository(Protocol):
    """Port: persistence of players (identity for writes, records for reads)."""

    async def find_by_username(self, username: Username) -> PlayerRecord | None: ...

    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None: ...

    async def create(self, player: Player) -> PlayerRecord: ...

    async def update_stats(
        self, player_id: PlayerId, *, wins_delta: int, losses_delta: int
    ) -> None: ...
