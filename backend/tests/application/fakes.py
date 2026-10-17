from datetime import UTC, datetime

from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.domain.entities import Player
from app.domain.value_objects import PlayerId, RoomCode, Username

CREATED_AT = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)


class FakePlayerRepository:
    def __init__(self) -> None:
        self.existing: PlayerRecord | None = None

        self.lookups: list[Username] = []
        self.id_lookups: list[PlayerId] = []
        self.created_players: list[Player] = []
        self.created_records: list[PlayerRecord] = []

    async def find_by_username(self, username: Username) -> PlayerRecord | None:
        self.lookups.append(username)
        return self.existing

    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None:
        self.id_lookups.append(player_id)
        return self.existing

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


class FakeRoomRepository:
    """In-memory room registry: only the read path a use case needs."""

    def __init__(self) -> None:
        self.active_room: RoomRecord | None = None
        self.active_lookups: list[PlayerId] = []

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None:
        raise NotImplementedError

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None:
        self.active_lookups.append(player_id)
        return self.active_room
