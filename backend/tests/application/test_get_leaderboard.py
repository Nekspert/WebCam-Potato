import pytest

from app.application.dto.read_models import LeaderboardEntry, LeaderboardPage
from app.application.dto.results import LeaderboardResult
from app.application.use_cases import GetLeaderboardUseCase
from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import FakeLeaderboardRepository

pytestmark = pytest.mark.unit


def _entry(username: str, *, wins: int, losses: int) -> LeaderboardEntry:
    return LeaderboardEntry(
        player_id=PlayerId.generate(),
        username=Username(username),
        wins=wins,
        losses=losses,
    )


@pytest.mark.asyncio
async def test_returns_top_hundred_with_one_based_ranks_and_total(
    get_leaderboard: GetLeaderboardUseCase,
    leaderboard_repository: FakeLeaderboardRepository,
) -> None:
    leaderboard_repository.seed(
        _entry("alice", wins=12, losses=4),
        _entry("bob", wins=12, losses=6),
        _entry("carol", wins=10, losses=0),
    )
    leaderboard_repository.total_override = 1532

    result = await get_leaderboard.execute()

    assert isinstance(result, LeaderboardResult)
    assert leaderboard_repository.top_calls == [100]
    assert result.total == 1532
    assert [item.rank for item in result.items] == [1, 2, 3]
    assert [item.username for item in result.items] == ["alice", "bob", "carol"]
    assert [item.wins for item in result.items] == [12, 12, 10]
    assert [item.losses for item in result.items] == [4, 6, 0]


@pytest.mark.asyncio
async def test_empty_leaderboard_is_a_valid_empty_page(
    get_leaderboard: GetLeaderboardUseCase,
    leaderboard_repository: FakeLeaderboardRepository,
) -> None:
    result = await get_leaderboard.execute()

    assert result.items == []
    assert result.total == 0
    assert leaderboard_repository.top_calls == [100]


@pytest.mark.asyncio
async def test_use_case_defensively_caps_an_overeager_adapter() -> None:
    class OvereagerLeaderboard:
        def __init__(self) -> None:
            self.calls: list[int] = []

        async def top(self, *, limit: int) -> LeaderboardPage:
            self.calls.append(limit)
            return LeaderboardPage(
                items=[
                    _entry(f"player-{index}", wins=index, losses=0)
                    for index in range(101)
                ],
                total=101,
            )

    repository = OvereagerLeaderboard()
    result = await GetLeaderboardUseCase(_leaderboard=repository).execute()

    assert repository.calls == [100]
    assert len(result.items) == 100
    assert result.items[-1].rank == 100
    assert result.total == 101


@pytest.mark.asyncio
async def test_result_does_not_recalculate_adapter_order(
    get_leaderboard: GetLeaderboardUseCase,
    leaderboard_repository: FakeLeaderboardRepository,
) -> None:
    # The adapter owns KC-L1 ordering. The use case only maps and ranks the
    # snapshot it receives; this seed order is intentionally already sorted.
    first = _entry("first", wins=5, losses=1)
    second = _entry("second", wins=5, losses=2)
    leaderboard_repository.seed(first, second)

    result = await get_leaderboard.execute()

    assert [(item.username, item.rank) for item in result.items] == [
        ("first", 1),
        ("second", 2),
    ]
