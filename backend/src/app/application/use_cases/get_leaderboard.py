from dataclasses import dataclass

from app.application.dto.results import LeaderboardItemResult, LeaderboardResult
from app.application.ports import LeaderboardRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLeaderboardUseCase:
    """Return the public deterministic TOP-100 leaderboard (FR-12, KC-L1/L2)."""

    _leaderboard: LeaderboardRepository

    LIMIT = 100

    async def execute(self) -> LeaderboardResult:
        page = await self._leaderboard.top(limit=self.LIMIT)

        # The adapter owns ordering; the application owns the public rank and
        # the hard response bound even if a faulty adapter returns too many.
        items = [
            LeaderboardItemResult(
                rank=rank,
                player_id=entry.player_id.value,
                username=entry.username.value,
                wins=entry.wins,
                losses=entry.losses,
            )
            for rank, entry in enumerate(page.items[: self.LIMIT], start=1)
        ]
        return LeaderboardResult(items=items, total=page.total)
