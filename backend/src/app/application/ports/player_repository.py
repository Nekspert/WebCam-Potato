from typing import Protocol

from app.application.dto.read_models import PlayerRecord
from app.domain.entities import Player
from app.domain.value_objects import PlayerId


class PlayerRepository(Protocol):
    """Guest identities and player profiles. MatchRepository owns result writes."""

    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None: ...

    async def get_or_create(self, player: Player) -> tuple[PlayerRecord, bool]:
        """Resolve a unique normalized nickname. Exactly one caller sees created=True."""
        ...
