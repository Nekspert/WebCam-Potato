import datetime as dt

import pytest

from app.domain.entities import Cursor
from app.domain.value_objects import PlayerId, Position, Velocity

pytestmark = pytest.mark.unit


NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


class TestCursorBasics:
    def test_defaults(self) -> None:
        player_id = PlayerId.generate()

        cursor = Cursor(player_id=player_id, position=Position(0.2, 0.3))

        assert cursor.player_id == player_id
        assert cursor.position == Position(0.2, 0.3)
        assert cursor.velocity == Velocity(0.0, 0.0)
        assert cursor.last_input_at is None

    def test_coerces_str_player_id_and_tuple_position(self) -> None:
        player_id = PlayerId.generate()

        cursor = Cursor(
            player_id=player_id.value,  # type: ignore[arg-type]
            position=(0.1, 0.2),  # type: ignore[arg-type]
        )

        assert isinstance(cursor.player_id, PlayerId)
        assert cursor.position == Position(0.1, 0.2)

    def test_equality_by_player_id(self) -> None:
        player_id = PlayerId.generate()

        assert Cursor(player_id=player_id, position=Position(0, 0)) == Cursor(
            player_id=player_id, position=Position(1, 1)
        )


class TestCursorMoveTo:
    def test_computes_velocity_from_elapsed(self) -> None:
        cursor = Cursor(player_id=PlayerId.generate(), position=Position(0.0, 0.0))

        cursor.move_to(Position(0.5, 0.0), elapsed=1.0, now=NOW)

        assert cursor.position == Position(0.5, 0.0)
        assert cursor.velocity == Velocity(0.5, 0.0)
        assert cursor.last_input_at == NOW

    def test_zero_elapsed_yields_zero_velocity(self) -> None:
        cursor = Cursor(player_id=PlayerId.generate(), position=Position(0.0, 0.0))

        cursor.move_to(Position(0.5, 0.5), elapsed=0.0, now=NOW)

        assert cursor.velocity == Velocity(0.0, 0.0)
        assert cursor.position == Position(0.5, 0.5)
