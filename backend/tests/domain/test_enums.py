import pytest

from app.domain.enums import MatchState, RoomState


pytestmark = pytest.mark.unit


class TestRoomState:
    def test_has_expected_values(self) -> None:
        assert RoomState.WAITING.value == "waiting"
        assert RoomState.IN_MATCH.value == "in_match"
        assert RoomState.CLOSED.value == "closed"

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
