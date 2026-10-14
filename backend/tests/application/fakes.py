from datetime import UTC, datetime

from app.application.dto.read_models import PlayerRecord
from app.domain.entities import Player
from app.domain.value_objects import PlayerId, Username

CREATED_AT = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)


class FakePlayerRepository:
    def __init__(self) -> None:
        self.existing: PlayerRecord | None = None

        self.lookups: list[Username] = []
        self.created_players: list[Player] = []
        self.created_records: list[PlayerRecord] = []

    async def find_by_username(self, username: Username) -> PlayerRecord | None:
        self.lookups.append(username)
        return self.existing

    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None:
        raise NotImplementedError

    async def create(self, player: Player) -> PlayerRecord:
        record = PlayerRecord(
            player_id=player.id,
            username=player.username,
            wins=0,
            losses=0,
            created_at=CREATED_AT,
            matches_played=0,
        )

        self.created_records.append(record)
        self.created_players.append(player)

        return record

    async def update_stats(
        self, player_id: PlayerId, *, wins_delta: int, losses_delta: int
    ) -> None:
        raise NotImplementedError


class FakeTokenService:
    def __init__(self) -> None:
        self.issued: list[tuple[PlayerId, Username]] = []

    def issue(self, *, player_id: PlayerId, username: Username) -> str:
        self.issued.append((player_id, username))
        return f"token:{player_id}"

    def decode(self, token: str) -> object:
        raise NotImplementedError
