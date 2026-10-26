import math

import pytest

from app.domain.value_objects import Arena, Basket, Geometry, PlayerId, Position, Sector

pytestmark = pytest.mark.unit


CENTER = Position(0.5, 0.5)


class TestArena:
    def test_contains_point_inside(self) -> None:
        arena = Arena(center=CENTER, radius=0.5)

        assert arena.contains(Position(0.5, 0.5)) is True
        assert arena.contains(Position(0.9, 0.5)) is True

    def test_rejects_point_outside(self) -> None:
        arena = Arena(center=CENTER, radius=0.5)

        assert arena.contains(Position(1.0, 1.0)) is False

    def test_margin_shrinks_effective_radius(self) -> None:
        arena = Arena(center=CENTER, radius=0.5)

        assert arena.contains(Position(0.5, 0.9), margin=0.2) is False
        assert arena.contains(Position(0.5, 0.7), margin=0.2) is True


class TestBasket:
    def test_contains_center_and_edge(self) -> None:
        basket = Basket(
            owner_id=PlayerId.generate(), center=Position(0.5, 1.0), radius=0.08
        )

        assert basket.contains(Position(0.5, 1.0)) is True
        assert basket.contains(Position(0.5, 1.07)) is True
        assert basket.contains(Position(0.5, 1.09)) is False

    def test_coerces_str_owner_id(self) -> None:
        owner = PlayerId.generate()

        basket = Basket(
            owner_id=owner.value,  # type: ignore[arg-type]
            center=CENTER,
            radius=0.08,
        )

        assert isinstance(basket.owner_id, PlayerId)
        assert basket.owner_id == owner


class TestSector:
    def test_coerces_str_player_id(self) -> None:
        player_id = PlayerId.generate()
        basket = Basket(owner_id=player_id, center=CENTER, radius=0.08)

        sector = Sector(
            player_id=player_id.value,  # type: ignore[arg-type]
            start_angle_deg=0,
            end_angle_deg=180,
            basket=basket,
        )

        assert isinstance(sector.player_id, PlayerId)
        assert sector.player_id == player_id


class TestGeometry:
    def test_for_players_builds_sectors_and_baskets(self) -> None:
        first, second = PlayerId.generate(), PlayerId.generate()

        geometry = Geometry.for_players(
            [first, second],
            arena_radius=0.5,
            basket_radius=0.08,
            ball_radius=0.035,
            cursor_radius=0.055,
        )

        assert geometry.players == 2
        assert geometry.arena == Arena(center=CENTER, radius=0.5)
        assert geometry.ball_radius == 0.035
        assert geometry.cursor_radius == 0.055

        assert len(geometry.sectors) == 2
        first_sector = geometry.sector_for(first)
        second_sector = geometry.sector_for(second)
        assert first_sector is not None
        assert second_sector is not None
        assert first_sector.start_angle_deg == 0
        assert first_sector.end_angle_deg == 180
        assert second_sector.start_angle_deg == 180
        assert second_sector.end_angle_deg == 360

    def test_baskets_sit_on_the_perimeter(self) -> None:
        first, second = PlayerId.generate(), PlayerId.generate()

        geometry = Geometry.for_players(
            [first, second],
            arena_radius=0.5,
            basket_radius=0.08,
            ball_radius=0.035,
            cursor_radius=0.055,
        )

        for sector in geometry.sectors:
            distance = geometry.arena.center.distance_to(sector.basket.center)
            assert math.isclose(distance, 0.5, abs_tol=1e-9)
            assert sector.basket.owner_id == sector.player_id

    def test_requires_at_least_two_players(self) -> None:
        with pytest.raises(ValueError):
            Geometry.for_players(
                [PlayerId.generate()],
                arena_radius=0.5,
                basket_radius=0.08,
                ball_radius=0.035,
                cursor_radius=0.055,
            )

    def test_basket_for_unknown_player_is_none(self) -> None:
        first, second = PlayerId.generate(), PlayerId.generate()
        geometry = Geometry.for_players(
            [first, second],
            arena_radius=0.5,
            basket_radius=0.08,
            ball_radius=0.035,
            cursor_radius=0.055,
        )

        assert geometry.basket_for(PlayerId.generate()) is None

    def test_to_dict_matches_wire_shape(self) -> None:
        first, second = PlayerId.generate(), PlayerId.generate()
        geometry = Geometry.for_players(
            [first, second],
            arena_radius=0.5,
            basket_radius=0.08,
            ball_radius=0.035,
            cursor_radius=0.055,
        )

        payload = geometry.to_dict()

        assert payload["players"] == 2
        assert payload["arena"] == {
            "shape": "circle",
            "center": {"x": 0.5, "y": 0.5},
            "radius": 0.5,
        }
        assert payload["ball_radius"] == 0.035
        assert payload["cursor_radius"] == 0.055
        assert [s["player_id"] for s in payload["sectors"]] == [str(first), str(second)]
        assert payload["sectors"][0]["start_angle_deg"] == 0
        assert payload["sectors"][0]["end_angle_deg"] == 180
        assert payload["sectors"][0]["basket"]["radius"] == 0.08
