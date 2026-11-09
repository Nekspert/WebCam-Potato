from dataclasses import dataclass

from app.domain.value_objects import PlayerId, Username


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaderboardEntry:
    player_id: PlayerId
    username: Username
    wins: int
    losses: int
