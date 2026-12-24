import pytest

from app.domain.entities import Potato
from app.domain.value_objects import Position, Velocity

pytestmark = pytest.mark.unit


def test_defaults() -> None:
    potato = Potato()

    assert potato.id is not None
    assert potato.position == Position(0.5, 0.5)
    assert potato.velocity == Velocity(0.0, 0.0)
    assert potato.created_at is not None


def test_accepts_tuples() -> None:
    potato = Potato(position=(0.2, 0.3), velocity=(0.4, 0.5))  # type: ignore[arg-type]

    assert isinstance(potato.position, Position)
    assert isinstance(potato.velocity, Velocity)
    assert potato.position == Position(0.2, 0.3)
    assert potato.velocity == Velocity(0.4, 0.5)


def test_update_position_and_velocity() -> None:
    potato = Potato()

    potato.update_position(Position(0.1, 0.2))
    potato.update_velocity(Velocity(0.3, 0.4))

    assert potato.position == Position(0.1, 0.2)
    assert potato.velocity == Velocity(0.3, 0.4)


def test_equality_by_id() -> None:
    first = Potato()
    second = Potato(id=first.id)

    assert first == second
    assert hash(first) == hash(second)
    assert first != Potato()


def test_repr_has_no_holder() -> None:
    potato = Potato(
        position=Position(0.1, 0.2),
        velocity=Velocity(0.3, 0.4),
    )

    text = repr(potato)

    assert "holder" not in text
    assert "pos=Position(x=0.1, y=0.2)" in text
    assert "vel=Velocity(vx=0.3, vy=0.4)" in text
