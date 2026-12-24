import pytest

from app.domain.enums import FinishReason
from app.domain.events import GoalScored, MatchFinished, Respawn
from app.domain.value_objects import MatchId, PlayerId, Position

pytestmark = pytest.mark.unit


class TestGoalScored:
    def test_holds_credit_and_score(self) -> None:
        scorer, conceded = PlayerId.generate(), PlayerId.generate()

        event = GoalScored(
            scored_by=scorer, conceded_by=conceded, score={scorer: 0, conceded: 1}
        )

        assert event.scored_by == scorer
        assert event.conceded_by == conceded
        assert event.score[conceded] == 1
        assert event.potato_owner_reset is True


class TestRespawn:
    def test_holds_position_and_delay(self) -> None:
        event = Respawn(potato=Position(0.5, 0.5), delay_ms=800)

        assert event.potato == Position(0.5, 0.5)
        assert event.delay_ms == 800


class TestMatchFinished:
    def test_draw_defaults_to_no_winner(self) -> None:
        event = MatchFinished(
            match_id=MatchId.generate(), reason=FinishReason.TIMER, score={}
        )

        assert event.winner_id is None
        assert event.loser_id is None
        assert event.draw is False

    def test_carries_winner_and_reason(self) -> None:
        winner, loser = PlayerId.generate(), PlayerId.generate()

        event = MatchFinished(
            match_id=MatchId.generate(),
            reason=FinishReason.FORFEIT,
            score={winner: 0, loser: 3},
            winner_id=winner,
            loser_id=loser,
        )

        assert event.reason == FinishReason.FORFEIT
        assert event.winner_id == winner
        assert event.loser_id == loser
