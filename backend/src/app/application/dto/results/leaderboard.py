from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaderboardItemResult:
    rank: int
    player_id: str
    username: str
    wins: int
    losses: int


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaderboardResult:
    items: list[LeaderboardItemResult]
    total: int
