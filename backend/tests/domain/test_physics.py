import math

import pytest

from app.domain.services.physics import (
    advance_potato,
    clamp_speed,
    reflect_velocity,
    sweep_hit_time,
)
from app.domain.value_objects import Position, Velocity

pytestmark = pytest.mark.unit


CENTER = Position(0.5, 0.5)


def _advance(
    position: Position,
    velocity: Velocity,
    dt: float,
    *,
    cursors: list[tuple[Position, Velocity]] | None = None,
) -> tuple[Position, Velocity]:
    return advance_potato(
        position,
        velocity,
        dt,
        cursors=cursors or [],
        arena_center=CENTER,
        arena_radius=0.5,
        potato_radius=0.035,
        cursor_radius=0.055,
        wall_restitution=1.0,
        cursor_bounce_transfer=0.6,
        min_speed=0.5,
        max_speed=1.5,
    )


class TestSweepHitTime:
    def test_detects_crossing(self) -> None:
        t = sweep_hit_time(
            Position(0.0, 0.5), Position(1.0, 0.5), Position(0.5, 0.5), 0.1
        )

        assert t is not None
        assert math.isclose(t, 0.4, abs_tol=1e-6)

    def test_returns_none_on_miss(self) -> None:
        assert (
            sweep_hit_time(
                Position(0.0, 0.5), Position(1.0, 0.5), Position(0.5, 0.9), 0.1
            )
            is None
        )

    def test_returns_zero_when_starting_inside(self) -> None:
        assert (
            sweep_hit_time(
                Position(0.5, 0.5), Position(1.0, 0.5), Position(0.5, 0.5), 0.1
            )
            == 0.0
        )


class TestReflectVelocity:
    def test_head_on_reversal(self) -> None:
        assert reflect_velocity(Velocity(1.0, 0.0), Velocity(-1.0, 0.0)) == Velocity(
            -1.0, 0.0
        )

    def test_diagonal_reflection(self) -> None:
        assert reflect_velocity(Velocity(1.0, 1.0), Velocity(0.0, -1.0)) == Velocity(
            1.0, -1.0
        )


class TestClampSpeed:
    def test_raises_low_speed_to_min(self) -> None:
        result = clamp_speed(Velocity(0.1, 0.0), 0.5, 1.5)

        assert math.isclose(result.speed, 0.5)

    def test_caps_high_speed(self) -> None:
        result = clamp_speed(Velocity(9.0, 0.0), 0.5, 1.5)

        assert math.isclose(result.speed, 1.5)

    def test_zero_stays_zero(self) -> None:
        assert clamp_speed(Velocity(0.0, 0.0), 0.5, 1.5) == Velocity(0.0, 0.0)


class TestAdvancePotato:
    def test_free_flight_keeps_velocity(self) -> None:
        position, velocity = _advance(Position(0.5, 0.5), Velocity(0.5, 0.0), 0.1)

        assert velocity == Velocity(0.5, 0.0)
        assert math.isclose(position.x, 0.55)
        assert math.isclose(position.y, 0.5)

    def test_reflects_off_wall(self) -> None:
        position, velocity = _advance(Position(0.9, 0.5), Velocity(1.0, 0.0), 0.2)

        assert velocity.vx < 0.0
        assert math.isclose(abs(velocity.vx), 1.0)
        assert CENTER.distance_to(position) <= 0.5 - 0.035 + 1e-6

    def test_bounces_off_cursor(self) -> None:
        cursor = (Position(0.45, 0.5), Velocity(0.0, 0.0))

        position, velocity = _advance(
            Position(0.4, 0.5),
            Velocity(0.5, 0.0),
            0.5,
            cursors=[cursor],
        )

        assert velocity.vx < 0.0
        assert CENTER.distance_to(position) <= 0.5

    def test_cursor_bounce_ignores_wall_restitution(self) -> None:
        cursor = (Position(0.45, 0.5), Velocity(0.0, 0.0))

        _, velocity = advance_potato(
            Position(0.3, 0.5),
            Velocity(0.5, 0.0),
            0.6,
            cursors=[cursor],
            arena_center=CENTER,
            arena_radius=0.5,
            potato_radius=0.035,
            cursor_radius=0.055,
            wall_restitution=0.0,
            cursor_bounce_transfer=0.0,
            min_speed=0.1,
            max_speed=1.5,
        )

        assert velocity.vx < 0.0
        assert math.isclose(abs(velocity.vx), 0.5)

    def test_cursor_speed_adds_energy(self) -> None:
        moving_cursor = (Position(0.45, 0.5), Velocity(0.5, 0.0))

        _, velocity = _advance(
            Position(0.3, 0.5),
            Velocity(0.5, 0.0),
            0.2,
            cursors=[moving_cursor],
        )

        assert velocity.speed >= 0.5

    def test_speed_stays_within_bounds(self) -> None:
        cursor = (Position(0.45, 0.5), Velocity(3.0, 0.0))

        _, velocity = _advance(
            Position(0.4, 0.5), Velocity(0.5, 0.0), 0.5, cursors=[cursor]
        )

        assert 0.5 - 1e-9 <= velocity.speed <= 1.5 + 1e-9

    def test_starting_inside_cursor_separates_and_reverses(self) -> None:
        cursor_center = Position(0.45, 0.5)
        cursor = (cursor_center, Velocity(0.0, 0.0))

        position, velocity = _advance(
            Position(0.4, 0.5), Velocity(0.5, 0.0), 0.1, cursors=[cursor]
        )

        assert velocity.vx < 0.0
        assert cursor_center.distance_to(position) >= 0.035 + 0.055 - 1e-3

    def test_zero_dt_is_noop(self) -> None:
        position, velocity = _advance(Position(0.5, 0.5), Velocity(0.5, 0.0), 0.0)

        assert position == Position(0.5, 0.5)
        assert velocity == Velocity(0.5, 0.0)
