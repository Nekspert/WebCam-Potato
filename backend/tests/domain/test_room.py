from typing import Callable

import pytest

from app.domain.entities import Player, Room
from app.domain.enums import RoomState
from app.domain.exceptions import InvalidRoomStateError, RoomClosedError, RoomFullError, UsernameTakenError
from app.domain.value_objects import RoomCode


pytestmark = pytest.mark.unit


class TestRoomBasics:
    def test_defaults(self) -> None:
        r = Room()

        assert isinstance(r.code, RoomCode)
        assert r.state == RoomState.WAITING
        assert r.max_players == 2
        assert r.players == []
        assert r.current_match_id is None

    def test_accepts_str_code(self) -> None:
        r = Room(code="ab12")

        assert r.code.value == "AB12"

    def test_properties(self) -> None:
        r = Room()

        assert r.is_full is False
        assert r.player_count == 0
        assert r.is_finished is False
        assert r.is_running is False
        assert r.is_waiting is True

    def test_max_players_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            Room(max_players=0)


class TestRoomAddPlayer:
    def test_add_two_players_ok(self) -> None:
        r = Room()
        p1 = Player(username="alice")
        p2 = Player(username="bob")

        r.add_player(p1)
        r.add_player(p2)

        assert r.player_count == 2
        assert r.is_full is True

    def test_cannot_add_when_closed(self) -> None:
        r = Room()
        p1 = Player(username="alice")

        r.close()

        with pytest.raises(RoomClosedError):
            r.add_player(p1)

    def test_cannot_add_when_in_match(self) -> None:
        r = Room()
        p1 = Player(username="alice")
        p2 = Player(username="bob")
        p3 = Player(username="tim")

        r.add_player(p1)
        r.add_player(p2)
        r.start_match()

        with pytest.raises(InvalidRoomStateError):
            r.add_player(p3)

    def test_username_taken(self) -> None:
        r = Room()
        p1 = Player(username="alice")

        r.add_player(p1)

        with pytest.raises(UsernameTakenError):
            r.add_player(p1)

    def test_room_full(self) -> None:
        r = Room()
        p1 = Player(username="alice")
        p2 = Player(username="bob")
        p3 = Player(username="tim")

        r.add_player(p1)
        r.add_player(p2)

        with pytest.raises(RoomFullError):
            r.add_player(p3)

    def test_has_player_by_username(self) -> None:
        r = Room()
        p1 = Player(username="alice")

        r.add_player(p1)

        assert r.has_player_by_username("alice")
        assert not r.has_player_by_username("bob")

    def test_get_player_by_username(self) -> None:
        r = Room()
        p1 = Player(username="alice")

        r.add_player(p1)

        assert p1 == r.get_player_by_username("alice")
        assert None is r.get_player_by_username("bob")


class TestRoomLifecycle:
    def setup_method(self, method: Callable) -> None:
        self.r = Room()

    def teardown_method(self, method: Callable) -> None:
        del self.r

    def test_start_match_requires_waiting(self) -> None:
        p1 = Player(username="alice")
        p2 = Player(username="bob")

        self.r.add_player(p1)
        self.r.add_player(p2)

        self.r.start_match()

        with pytest.raises(InvalidRoomStateError):
            self.r.start_match()

    def test_start_match_requires_two_players(self) -> None:
        p1 = Player(username="alice")

        self.r.add_player(p1)

        with pytest.raises(InvalidRoomStateError):
            self.r.start_match()

    def test_start_match_sets_state_and_match_id(self) -> None:
        p1 = Player(username="alice")
        p2 = Player(username="bob")

        self.r.add_player(p1)
        self.r.add_player(p2)

        match = self.r.start_match()

        assert self.r.is_running is True
        assert self.r.current_match_id is not None
        assert match.match_id.value == self.r.current_match_id

    def test_close_idempotent(self) -> None:
        self.r.close()
        assert self.r.is_finished is True

        self.r.close()
        assert self.r.is_finished is True

    def test_remove_player_from_waiting(self) -> None:
        p1 = Player(username="alice")

        self.r.add_player(p1)

        self.r.remove_player(p1)

        assert self.r.player_count == 0
        assert self.r.is_waiting is True

    def test_remove_player_from_in_match_closes_room(self) -> None:
        p1 = Player(username="alice")
        p2 = Player(username="bob")

        self.r.add_player(p1)
        self.r.add_player(p2)

        self.r.start_match()

        self.r.remove_player(p1)

        assert self.r.is_finished is True
        assert self.r.current_match_id is None
