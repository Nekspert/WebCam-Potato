from typing import Protocol

from app.application.dto.read_models import LeaderboardPage


class LeaderboardRepository(Protocol):
    """Port: TOP-N leaderboard for ``GET /api/v1/leaderboard`` (§1.7, FR-12).

    The adapter owns the deterministic order (KC-L1): ``wins DESC``, then
    ``losses ASC``, then ``created_at ASC`` — equal win counts must not
    depend on insertion or query order. ``limit`` is capped by the use case
    (≤100), so a top-100 page is one slice, not a full scan exposed at the
    port. ``total`` is the number of playable players for the §1.7 response;
    no separate ``count()`` — two queries would return a torn snapshot.
    """

    async def top(self, *, limit: int) -> LeaderboardPage: ...
