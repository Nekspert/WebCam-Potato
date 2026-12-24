from typing import Protocol

from app.domain.entities import Match


class MatchRepository(Protocol):
    async def save(self, match: Match) -> None:
        """Commit a timer/forfeit result, participants and stats once per match ID."""
        ...
