from dataclasses import FrozenInstanceError

import pytest

from app.domain.exceptions import (
    InvalidMatchIdError,
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidUsernameError,
)
from app.domain.value_objects import (
    MatchId,
    PlayerId,
    Position,
    RoomCode,
    Username,
    Velocity,
)

pytestmark = pytest.mark.unit


class TestUsername:
    def test_valid_min_max(self) -> None:
        assert Username("ab").value == "ab"
        assert Username("a" * 20).value == "a" * 20

    def test_strip_and_nfc_normalization(self) -> None:
        assert Username("  alice  ").value == "alice"
        assert Username("и\u0306ван").value == "йван"

    def test_empty_raises(self) -> None:
        with pytest.raises(InvalidUsernameError):
            Username("   ")

    def test_too_short_raises(self) -> None:
        with pytest.raises(InvalidUsernameError):
            Username("a")

    def test_too_long_raises(self) -> None:
        with pytest.raises(InvalidUsernameError):
            Username("a" * 21)

    def test_invalid_chars_raises(self) -> None:
        for bad in ["ali ce", "alice@", "user!", "🙂🙂", "ab\ncd"]:
            with pytest.raises(InvalidUsernameError):
                Username(bad)

    def test_unicode_letters_and_digits_ok(self) -> None:
        for ok in ["Ян", "алиса", "Jo", "用户01", "é_1", "alice_123", "AliCe-99"]:
            assert Username(ok).value == ok

    def test_equality_by_value(self) -> None:
        assert Username("alice") == Username("alice")
        assert Username("alice") != Username("bob")

    def test_hashable(self) -> None:
        s = {Username("alice"), Username("alice")}
        assert len(s) == 1


class TestPlayerId:
    def test_generate_valid(self) -> None:
        pid = PlayerId.generate()
        assert PlayerId(pid.value) == pid

    def test_lowercased(self) -> None:
        raw = "ABCDEF12-3456-4ABC-9DEF-1234567890AB"
        pid = PlayerId(raw)
        assert pid.value == raw.lower()

    def test_invalid_raises(self) -> None:
        with pytest.raises(InvalidPlayerIdError):
            PlayerId("not-a-uuid")
        with pytest.raises(InvalidPlayerIdError):
            PlayerId("123")

    def test_equality(self) -> None:
        pid = PlayerId.generate()
        assert pid == PlayerId(pid.value)
        assert pid != PlayerId.generate()


class TestRoomCode:
    def test_generate_uses_unambiguous_alphabet(self) -> None:
        alphabet = set("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
        for _ in range(100):
            rc = RoomCode.generate()
            assert len(rc.value) == 4
            assert set(rc.value) <= alphabet

    def test_accepts_lowercase_becomes_upper(self) -> None:
        rc = RoomCode("ab23")
        assert rc.value == "AB23"

    def test_invalid_length(self) -> None:
        with pytest.raises(InvalidRoomCodeError):
            RoomCode("A23")
        with pytest.raises(InvalidRoomCodeError):
            RoomCode("AB234")

    def test_invalid_chars(self) -> None:
        for bad in ["AB01", "ABIO", "AB12", "AB!2", "тест"]:
            with pytest.raises(InvalidRoomCodeError):
                RoomCode(bad)

    def test_equality(self) -> None:
        rc = RoomCode("AB23")
        assert rc == RoomCode("ab23")


class TestPosition:
    def test_values(self) -> None:
        p = Position(10.0, 20.0)
        assert p.x == 10.0
        assert p.y == 20.0

    def test_immutable(self) -> None:
        p = Position(1, 2)
        with pytest.raises(FrozenInstanceError):
            p.x = 5  # type: ignore[misc]

    def test_add(self) -> None:
        p1 = Position(1, 2)
        p2 = Position(3, 4)
        assert p1 + p2 == Position(4, 6)

    def test_add_rejects_other_types(self) -> None:
        with pytest.raises(TypeError):
            Position(1, 2) + (3, 4)  # type: ignore[operator]

    def test_distance_to(self) -> None:
        assert Position(0, 0).distance_to(Position(3, 4)) == 5.0
        assert Position(1, 1).distance_to(Position(1, 1)) == 0.0

    def test_equality(self) -> None:
        assert Position(1, 2) == Position(1, 2)
        assert Position(1, 2) != Position(1, 3)


class TestVelocity:
    def test_values(self) -> None:
        v = Velocity(1.5, -2.0)
        assert v.vx == 1.5
        assert v.vy == -2.0

    def test_immutable(self) -> None:
        v = Velocity(1, 1)
        with pytest.raises(FrozenInstanceError):
            v.vx = 0  # type: ignore[misc]

    def test_speed(self) -> None:
        assert Velocity(3, 4).speed == 5.0
        assert Velocity(0, 0).speed == 0.0

    def test_add(self) -> None:
        assert Velocity(1, 2) + Velocity(3, 4) == Velocity(4, 6)

    def test_mul_scalar(self) -> None:
        assert Velocity(1, -2) * 2 == Velocity(2, -4)
        assert 0.5 * Velocity(2, 4) == Velocity(1, 2)

    def test_equality(self) -> None:
        assert Velocity(1, 1) == Velocity(1, 1)
        assert Velocity(1, 1) != Velocity(2, 1)


class TestMatchId:
    def test_generate_valid(self) -> None:
        mid = MatchId.generate()
        assert mid == MatchId(mid.value)

    def test_lowercased(self) -> None:
        raw = "ABCDEF12-3456-4ABC-9DEF-1234567890AB"
        mid = MatchId(raw)
        assert mid.value == raw.lower()

    def test_invalid_raises(self) -> None:
        with pytest.raises(InvalidMatchIdError):
            MatchId("not-a-uuid")
        with pytest.raises(InvalidMatchIdError):
            MatchId("123")

    def test_equality(self) -> None:
        mid = MatchId.generate()
        assert mid == MatchId(mid.value)
        assert mid != MatchId.generate()
