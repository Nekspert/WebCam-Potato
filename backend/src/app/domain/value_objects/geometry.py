import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import final

from .arena import Arena
from .basket import Basket
from .player_id import PlayerId
from .position import Position
from .sector import Sector


@final
@dataclass(frozen=True, slots=True)
class Geometry:
    """
    Value object: authoritative field layout sent to clients (KC-G1).

    The server is the only source of the arena, sectors, baskets and radii;
    the client renders whatever it receives (``api-contract.md`` §2.5).
    """

    arena: Arena
    sectors: tuple[Sector, ...]
    ball_radius: float
    cursor_radius: float

    @property
    def players(self) -> int:
        return len(self.sectors)

    def sector_for(self, player_id: PlayerId | str) -> Sector | None:
        target = player_id if isinstance(player_id, PlayerId) else PlayerId(player_id)
        for sector in self.sectors:
            if sector.player_id == target:
                return sector
        return None

    def basket_for(self, player_id: PlayerId | str) -> Basket | None:
        sector = self.sector_for(player_id)
        return sector.basket if sector is not None else None

    @classmethod
    def for_players(
        cls,
        player_ids: Sequence[PlayerId],
        *,
        arena_radius: float,
        basket_radius: float,
        ball_radius: float,
        cursor_radius: float,
        center: Position | None = None,
    ) -> "Geometry":
        if len(player_ids) < 2:
            raise ValueError("Geometry needs at least two players")

        arena_center = center if center is not None else Position(0.5, 0.5)
        step = 360.0 / len(player_ids)

        sectors: list[Sector] = []
        for index, player_id in enumerate(player_ids):
            start_angle = index * step
            end_angle = start_angle + step
            mid_angle = start_angle + step / 2

            radians = math.radians(mid_angle)
            basket_center = Position(
                arena_center.x + arena_radius * math.cos(radians),
                arena_center.y + arena_radius * math.sin(radians),
            )

            sectors.append(
                Sector(
                    player_id=player_id,
                    start_angle_deg=start_angle,
                    end_angle_deg=end_angle,
                    basket=Basket(
                        owner_id=player_id, center=basket_center, radius=basket_radius
                    ),
                )
            )

        return cls(
            arena=Arena(center=arena_center, radius=arena_radius),
            sectors=tuple(sectors),
            ball_radius=ball_radius,
            cursor_radius=cursor_radius,
        )

    def to_dict(self) -> dict:
        return {
            "players": self.players,
            "arena": {
                "shape": "circle",
                "center": {"x": self.arena.center.x, "y": self.arena.center.y},
                "radius": self.arena.radius,
            },
            "sectors": [
                {
                    "player_id": str(sector.player_id),
                    "start_angle_deg": sector.start_angle_deg,
                    "end_angle_deg": sector.end_angle_deg,
                    "basket": {
                        "center": {
                            "x": sector.basket.center.x,
                            "y": sector.basket.center.y,
                        },
                        "radius": sector.basket.radius,
                    },
                }
                for sector in self.sectors
            ],
            "ball_radius": self.ball_radius,
            "cursor_radius": self.cursor_radius,
        }

    def __repr__(self) -> str:
        return f"Geometry(players={self.players}, arena_radius={self.arena.radius})"
