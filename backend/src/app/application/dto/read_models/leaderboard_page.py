from dataclasses import dataclass

from app.application.dto.read_models.leaderboard_entry import LeaderboardEntry


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaderboardPage:
    items: list[LeaderboardEntry]
    total: int
