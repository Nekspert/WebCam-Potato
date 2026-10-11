import pytest

from app.domain.enums import CursorInputResult, FinishReason, MatchState, RoomState


pytestmark = pytest.mark.unit


class TestRoomState:
    def test_has_expected_values(self) -> None:
        assert RoomState.WAITING.value == "waiting"
        assert RoomState.RUNNING.value == "running"
        assert RoomState.FINISHED.value == "finished"

    def test_is_str_enum(self) -> None:
        assert str(RoomState.WAITING) == "waiting"
        assert RoomState.WAITING == RoomState.WAITING

    def test_members_count(self) -> None:
        assert len(list(RoomState)) == 3


class TestMatchState:
    def test_has_expected_values(self) -> None:
        assert MatchState.WAITING.value == "waiting"
        assert MatchState.ACTIVE.value == "active"
        assert MatchState.ENDED.value == "ended"
        assert MatchState.ABORTED.value == "aborted"

    def test_is_str_enum(self) -> None:
        assert str(MatchState.ACTIVE) == "active"
        assert MatchState.ACTIVE == MatchState.ACTIVE

    def test_members_count(self) -> None:
        assert len(list(MatchState)) == 4


class TestFinishReason:
    def test_has_expected_values(self) -> None:
        assert FinishReason.TIMER.value == "timer"
        assert FinishReason.FORFEIT.value == "forfeit"
        assert FinishReason.ABORTED.value == "aborted"

    def test_is_str_enum(self) -> None:
        assert str(FinishReason.FORFEIT) == "forfeit"

    def test_members_count(self) -> None:
        assert len(list(FinishReason)) == 3


class TestCursorInputResult:
    def test_has_expected_values(self) -> None:
        assert CursorInputResult.ACCEPTED.value == "accepted"
        assert CursorInputResult.NOT_IN_MATCH.value == "not_in_match"
        assert CursorInputResult.UNKNOWN_PLAYER.value == "unknown_player"
        assert CursorInputResult.OUT_OF_RANGE.value == "out_of_range"
        assert CursorInputResult.RATE_LIMITED.value == "rate_limited"
        assert CursorInputResult.TELEPORT.value == "teleport"

    def test_members_count(self) -> None:
        assert len(list(CursorInputResult)) == 6
