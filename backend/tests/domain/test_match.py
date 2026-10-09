import pytest

from app.domain.entities import Match, Player, Room
from app.domain.enums import MatchState
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import MatchId, RoomCode


pytestmark = pytest.mark.unit


@pytest.fixture()
def room_with_two_players() -> Room:
    room = Room()
    room.add_player(Player(username="alice"))
    room.add_player(Player(username="bob"))

    return room


@pytest.fixture()
def match(room_with_two_players: Room) -> Match:
    return Match.create_from_room(room_with_two_players)


class TestMatchCreate:
    def test_create_from_room_ok(
        self,
        room_with_two_players: Room,
    ) -> None:
        room = room_with_two_players

        match = Match.create_from_room(room)

        assert isinstance(match.match_id, MatchId)
        assert room.code == match.room_code
        assert len(match.players) == 2
        assert match.state == MatchState.WAITING
        assert match.potato is not None

    def test_create_from_room_needs_two(self) -> None:
        room = Room()
        room.add_player(Player(username="alice"))

        with pytest.raises(InvalidRoomStateError):
            Match.create_from_room(room)

    def test_create_from_room_only_from_waiting(
        self,
        room_with_two_players: Room,
    ) -> None:
        room = room_with_two_players
        room.start_match()

        with pytest.raises(InvalidRoomStateError):
            Match.create_from_room(room)

    def test_accepts_str_ids(self) -> None:
        raw_uuid = "ABCDEF12-3456-4ABC-9DEF-1234567890AB"
        raw_room_code = "ab12"

        match = Match(
            match_id=raw_uuid,
            room_code=raw_room_code,
        )

        assert isinstance(match.match_id, MatchId)
        assert isinstance(match.room_code, RoomCode)


class TestMatchLifecycle:
    def test_start_round_defaults(self, match: Match) -> None:
        alice = match.players[0]

        match.start_round()

        assert match.is_active is True
        assert match.holder_id == alice.id
        assert match.potato.holder_id == alice.id
        assert match.round_started_at is not None
        assert match.expires_at is not None
        assert match.expires_at > match.round_started_at

    def test_start_round_with_starter(self, match: Match) -> None:
        bob = match.players[1]

        match.start_round(starter=bob)

        assert match.is_active is True
        assert match.holder_id == bob.id
        assert match.potato.holder_id == bob.id

    def test_start_round_only_from_waiting(self, match: Match) -> None:
        match.start_round()

        with pytest.raises(InvalidRoomStateError):
            match.start_round()

    def test_properties(self, match: Match) -> None:
        assert match.is_waiting is True
        assert match.is_active is False
        assert match.is_finished is False

        match.start_round()

        assert match.is_waiting is False
        assert match.is_active is True
        assert match.is_finished is False

        match.abort()

        assert match.is_aborted is True
        assert match.is_finished is True


class TestMatchPassPotato:
    def test_pass_potato_ok(self, match: Match) -> None:
        alice, bob = match.players
        match.start_round(starter=alice)
        old_expires = match.expires_at

        match.pass_potato(alice, bob)

        assert match.holder_id == bob.id
        assert match.potato.holder_id == bob.id
        assert match.round_started_at is not None
        assert match.expires_at == old_expires

    def test_pass_only_active(self, match: Match) -> None:
        alice, bob = match.players

        with pytest.raises(InvalidRoomStateError):
            match.pass_potato(alice, bob)

    def test_pass_only_holder(self, match: Match) -> None:
        alice, bob = match.players
        match.start_round(starter=alice)

        with pytest.raises(InvalidRoomStateError):
            match.pass_potato(bob, alice)

    def test_cannot_pass_to_self(self, match: Match) -> None:
        alice, _ = match.players
        match.start_round(starter=alice)

        with pytest.raises(InvalidRoomStateError):
            match.pass_potato(alice, alice)


class TestMatchEndAbortTimeout:
    def test_end_match_ok(self, match: Match) -> None:
        alice, bob = match.players
        match.start_round()

        match.end_match(winner=alice, loser=bob)

        assert match.is_ended is True
        assert match.is_finished is True
        assert match.winner_id == alice.id
        assert match.loser_id == bob.id
        assert match.ended_at is not None
        assert match.expires_at is None
        assert match.holder_id is None
        assert match.potato.holder_id is None

    def test_cannot_end_finished(self, match: Match) -> None:
        alice, bob = match.players
        match.start_round()
        match.end_match(winner=alice, loser=bob)

        with pytest.raises(InvalidRoomStateError):
            match.end_match(winner=alice, loser=bob)

    def test_abort_idempotent(self, match: Match) -> None:
        match.start_round()

        match.abort()
        match.abort()

        assert match.is_aborted is True
        assert match.is_finished is True

    def test_timeout_only_active(self, match: Match) -> None:
        with pytest.raises(InvalidRoomStateError):
            match.timeout()

    def test_timeout_sets_aborted(self, match: Match) -> None:
        match.start_round()

        match.timeout()

        assert match.is_aborted is True
        assert match.is_finished is True
        assert match.holder_id is None
        assert match.potato.holder_id is None
