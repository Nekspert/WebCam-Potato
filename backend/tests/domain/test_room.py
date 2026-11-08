import datetime as dt
from collections.abc import Callable

import pytest

from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import (
    InvalidRoomStateError,
    NotInRoomError,
    RoomClosedError,
    RoomFullError,
    UsernameTakenError,
)
from app.domain.value_objects import PlayerId, RoomCode, Username

pytestmark = pytest.mark.unit


NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _room(max_players: int = 2) -> Room:
    return Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        max_players=max_players,
    )


class TestRoomBasics:
    def test_defaults(self) -> None:
        r = _room()

        assert isinstance(r.code, RoomCode)
        assert r.state == RoomState.WAITING
        assert r.max_players == 2
        assert r.current_match_id is None

    def test_host_is_first_member_not_ready(self) -> None:
        alice = Player(username=Username("alice"))

        r = Room.create(alice, avatar_mode=AvatarMode.WEBCAM, ttl=TTL)

        assert r.host_player_id == alice.id
        assert r.is_host(alice.id) is True
        assert r.player_count == 1
        assert r.members[0].player == alice
        assert r.members[0].ready is False
        assert r.members[0].avatar_mode is AvatarMode.WEBCAM

    def test_accepts_str_code(self) -> None:
        r = Room.create(
            Player(username=Username("alice")),
            avatar_mode=AvatarMode.WEBCAM,
            ttl=TTL,
            code="ab23",  # type: ignore[arg-type]
        )

        assert r.code.value == "AB23"

    def test_accepts_created_at(self) -> None:
        r = Room.create(
            Player(username=Username("alice")),
            avatar_mode=AvatarMode.WEBCAM,
            ttl=TTL,
            created_at=NOW,
        )

        assert r.created_at == NOW

    def test_expires_after_ttl(self) -> None:
        r = Room.create(
            Player(username=Username("alice")),
            avatar_mode=AvatarMode.WEBCAM,
            ttl=dt.timedelta(seconds=360),
            created_at=NOW,
        )

        assert r.expires_at == NOW + dt.timedelta(seconds=360)

    def test_rejects_negative_ttl(self) -> None:
        with pytest.raises(ValueError):
            Room.create(
                Player(username=Username("alice")),
                avatar_mode=AvatarMode.WEBCAM,
                ttl=dt.timedelta(seconds=-1),
            )

    def test_properties(self) -> None:
        r = _room()

        assert r.is_full is False
        assert r.player_count == 1
        assert r.is_finished is False
        assert r.is_running is False
        assert r.is_waiting is True

    def test_max_players_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            Room.create(
                Player(username=Username("alice")),
                avatar_mode=AvatarMode.WEBCAM,
                ttl=TTL,
                max_players=0,
            )


class TestRoomReady:
    def test_mark_ready_for_member(self) -> None:
        alice = Player(username=Username("alice"))
        r = Room.create(alice, avatar_mode=AvatarMode.WEBCAM, ttl=TTL)

        r.mark_ready(alice.id, True)

        assert r.members[0].ready is True

        r.mark_ready(alice.id, False)

        assert r.members[0].ready is False

    def test_mark_ready_for_stranger_raises(self) -> None:
        r = _room()

        with pytest.raises(NotInRoomError):
            r.mark_ready(PlayerId.generate(), True)

    def test_mark_ready_rejected_when_match_is_running(self) -> None:
        r = _room()
        alice = r.members[0].player
        bob = Player(username=Username("bob"))
        r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)
        r.mark_ready(alice.id, True)
        r.mark_ready(bob.id, True)
        r.start_match(now=NOW)

        with pytest.raises(InvalidRoomStateError) as raised:
            r.mark_ready(bob.id, True)

        assert raised.value.details["current_state"] == RoomState.RUNNING.value

    def test_mark_ready_rejected_when_room_is_finished(self) -> None:
        r = _room()
        alice = r.members[0].player
        r.close()

        with pytest.raises(InvalidRoomStateError) as raised:
            r.mark_ready(alice.id, True)

        assert raised.value.details["current_state"] == RoomState.FINISHED.value

    def test_all_ready_requires_full_composition(self) -> None:
        r = _room()
        alice = r.members[0].player
        bob = Player(username=Username("bob"))

        assert r.all_ready is False

        r.mark_ready(alice.id, True)

        assert r.all_ready is False  # full? no: 1/2

        r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)

        assert r.all_ready is False  # everyone ready? no: bob is not

        r.mark_ready(bob.id, True)

        assert r.all_ready is True

    def test_member_ready_reads_member_and_none_for_stranger(self) -> None:
        r = _room()
        alice = r.members[0].player

        assert r.member_ready(alice.id) is False
        assert r.member_ready(PlayerId.generate()) is None

        r.mark_ready(alice.id, True)

        assert r.member_ready(alice.id) is True


class TestRoomAddPlayer:
    def test_add_player_joins_not_ready(self) -> None:
        alice = Player(username=Username("alice"))
        bob = Player(username=Username("bob"))
        r = Room.create(alice, avatar_mode=AvatarMode.WEBCAM, ttl=TTL)

        r.add_player(bob, avatar_mode=AvatarMode.AVATAR)

        assert r.player_count == 2
        assert r.is_full is True
        assert r.members[1].player == bob
        assert r.members[1].ready is False
        assert r.members[1].avatar_mode is AvatarMode.AVATAR

    def test_cannot_add_when_closed(self) -> None:
        r = _room()
        r.close()

        with pytest.raises(RoomClosedError):
            r.add_player(
                Player(username=Username("bob")), avatar_mode=AvatarMode.WEBCAM
            )

    def test_cannot_add_when_in_match(self) -> None:
        r = _room()
        alice = r.members[0].player
        bob = Player(username=Username("bob"))
        r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)
        r.mark_ready(alice.id, True)
        r.mark_ready(bob.id, True)
        r.start_match(now=NOW)

        with pytest.raises(InvalidRoomStateError):
            r.add_player(
                Player(username=Username("tim")), avatar_mode=AvatarMode.WEBCAM
            )

    def test_username_taken(self) -> None:
        r = _room()

        with pytest.raises(UsernameTakenError):
            r.add_player(
                Player(username=Username("alice")), avatar_mode=AvatarMode.WEBCAM
            )

    def test_room_full(self) -> None:
        r = _room()
        r.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.WEBCAM)

        with pytest.raises(RoomFullError):
            r.add_player(
                Player(username=Username("tim")), avatar_mode=AvatarMode.WEBCAM
            )

    def test_has_player_by_username(self) -> None:
        r = _room()

        assert r.has_player_by_username("alice")
        assert not r.has_player_by_username("bob")

    def test_get_player_by_username(self) -> None:
        alice = Player(username=Username("alice"))
        r = Room.create(alice, avatar_mode=AvatarMode.WEBCAM, ttl=TTL)

        assert alice == r.get_player_by_username("alice")
        assert None is r.get_player_by_username("bob")


class TestRoomLifecycle:
    def setup_method(self, method: Callable) -> None:
        self.r = _room()

    def teardown_method(self, method: Callable) -> None:
        del self.r

    def _fill_and_ready(self) -> tuple[Player, Player]:
        alice = self.r.members[0].player
        bob = Player(username=Username("bob"))
        self.r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)
        self.r.mark_ready(alice.id, True)
        self.r.mark_ready(bob.id, True)
        return alice, bob

    def test_start_match_requires_waiting(self) -> None:
        self._fill_and_ready()
        self.r.start_match(now=NOW)

        with pytest.raises(InvalidRoomStateError):
            self.r.start_match(now=NOW)

    def test_start_match_requires_two_players(self) -> None:
        with pytest.raises(InvalidRoomStateError):
            self.r.start_match(now=NOW)

    def test_start_match_requires_all_players_ready(self) -> None:
        alice = self.r.members[0].player
        bob = Player(username=Username("bob"))
        self.r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)
        self.r.mark_ready(alice.id, True)

        with pytest.raises(InvalidRoomStateError) as raised:
            self.r.start_match(now=NOW)

        assert raised.value.details["not_ready_player_ids"] == [bob.id.value]
        assert self.r.is_waiting is True

    def test_start_match_sets_state_and_match_id(self) -> None:
        self._fill_and_ready()

        match = self.r.start_match(now=NOW)

        assert self.r.is_running is True
        assert self.r.current_match_id is not None
        assert match.match_id.value == self.r.current_match_id
        assert match.created_at == NOW

    def test_close_idempotent(self) -> None:
        self.r.close()
        assert self.r.is_finished is True

        self.r.close()
        assert self.r.is_finished is True

    def test_remove_player_from_waiting(self) -> None:
        alice = self.r.members[0].player
        bob = Player(username=Username("bob"))
        self.r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)

        self.r.remove_player(bob)

        assert self.r.player_count == 1
        assert self.r.members[0].player == alice
        assert self.r.is_waiting is True

    def test_remove_player_rejected_in_match(self) -> None:
        _, bob = self._fill_and_ready()
        self.r.start_match(now=NOW)

        with pytest.raises(InvalidRoomStateError) as raised:
            self.r.remove_player(bob)

        assert raised.value.details["current_state"] == RoomState.RUNNING.value
        assert self.r.is_running is True
        assert self.r.current_match_id is not None
        assert self.r.player_count == 2

    def test_remove_member_by_id(self) -> None:
        alice = self.r.members[0].player
        bob = Player(username=Username("bob"))
        self.r.add_player(bob, avatar_mode=AvatarMode.WEBCAM)

        self.r.remove_member(bob.id)

        assert self.r.player_count == 1
        assert self.r.members[0].player == alice
        assert self.r.is_waiting is True

    def test_remove_member_rejects_stranger(self) -> None:
        with pytest.raises(NotInRoomError):
            self.r.remove_member(PlayerId.generate())
