from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayerProfileResult:
    player_id: str
    username: str
    wins: int
    losses: int
    matches_played: int
    created_at: datetime
    current_room_code: str | None
