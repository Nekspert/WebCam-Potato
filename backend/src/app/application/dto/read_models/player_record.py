from dataclasses import dataclass
from datetime import datetime

from app.domain.value_objects import PlayerId, Username


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayerRecord:
    player_id: PlayerId
    username: Username
    wins: int
    losses: int
    matches_played: int
    created_at: datetime
