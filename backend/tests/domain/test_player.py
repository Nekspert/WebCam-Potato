import pytest

from app.domain.entities import Player
from app.domain.value_objects import PlayerId, Username

pytestmark = pytest.mark.unit


class TestPlayer:
    def test_defaults(self) -> None:
        p = Player(username=Username("alice"))
        assert isinstance(p.id, PlayerId)
        assert p.username == Username("alice")

    def test_explicit_ids(self) -> None:
        pid = PlayerId.generate()
        p = Player(id=pid, username=Username("bob"))
        assert p.id == pid
        assert p.username.value == "bob"

    def test_accept_str_types(self) -> None:
        raw_uuid = "ABCDEF12-3456-4ABC-9DEF-1234567890AB"
        p = Player(id=raw_uuid, username="alice")  # type: ignore[arg-type]
        assert isinstance(p.id, PlayerId)
        assert isinstance(p.username, Username)

    def test_equality_by_id(self) -> None:
        pid = PlayerId.generate()
        p1 = Player(id=pid, username=Username("alice"))
        p2 = Player(id=pid, username=Username("alice2"))
        assert p1 == p2

    def test_not_equal_different_id(self) -> None:
        p1 = Player(username=Username("alice"))
        p2 = Player(username=Username("alice"))
        assert p1 != p2

    def test_hashable_in_set(self) -> None:
        pid = PlayerId.generate()
        s = {
            Player(id=pid, username=Username("alice")),
            Player(id=pid, username=Username("alice2")),
        }
        assert len(s) == 1
