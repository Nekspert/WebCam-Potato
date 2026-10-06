import pytest

from app.domain.entities import Potato
from app.domain.value_objects import PlayerId, Position, Velocity


pytestmark = pytest.mark.unit


def test_defaults() -> None:
    p = Potato()

    assert p.id is not None
    assert p.position == Position(0.0, 0.0)
    assert p.velocity == Velocity(0.0, 0.0)
    assert p.holder_id is None
    assert p.last_pass_at is None


def test_accepts_tuples() -> None:
    p = Potato(position=(1.1, 1.1), velocity=(2.2, 2.2))

    assert isinstance(p.position, Position)
    assert isinstance(p.velocity, Velocity)


def test_accepts_str_helder() -> None:
    pid = PlayerId.generate()
    p = Potato(holder_id=pid.value)

    assert pid == p.holder_id


def test_set_holder() -> None:
    p = Potato()
    pid = PlayerId.generate()

    p.set_holder(pid)

    assert p.holder_id == pid
    assert p.last_pass_at is not None


def test_set_holder_to_none() -> None:
    p = Potato()

    p.set_holder(None)

    assert p.holder_id is None
    assert p.last_pass_at is not None


def test_clear_holder() -> None:
    p = Potato()
    pid = PlayerId.generate()

    p.set_holder(pid)
    assert p.holder_id == pid
    assert p.last_pass_at is not None

    p.clear_holder()
    assert p.holder_id is None
    assert p.last_pass_at is not None


def test_update_position_velocity() -> None:
    p = Potato()
    new_position = Position(1.1, 1.1)
    new_velocity = Velocity(1.1, 1.1)

    p.update_position(new_position)
    p.update_velocity(new_velocity)

    assert p.position == Position(1.1, 1.1)
    assert p.velocity == Velocity(1.1, 1.1)


def test_equality_by_id() -> None:
    p1 = Potato()
    p2 = Potato()

    assert p1 != p2

    p2 = Potato(id=p1.id)
    assert p1 == p2
