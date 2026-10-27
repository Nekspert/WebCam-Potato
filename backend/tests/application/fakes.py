from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_player_record import RoomPlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.domain.entities import Player, Room
from app.domain.value_objects import PlayerId, RoomCode, Username

CREATED_AT = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class RateLimitCall:
    key: str
    limit: int
    window_sec: int


class FakePlayerRepository:
    def __init__(self) -> None:
        self.existing: PlayerRecord | None = None

        self.lookups: list[Username] = []
        self.id_lookups: list[PlayerId] = []
        self.created_players: list[Player] = []
        self.created_records: list[PlayerRecord] = []

    def seed(self, record: PlayerRecord) -> None:
        self.existing = record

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
    """In-memory room registry: read path plus write path a use case needs."""

    def __init__(self) -> None:
        self.active_room: RoomRecord | None = None
        self.active_lookups: list[PlayerId] = []
        self.room_records: dict[str, RoomRecord] = {}
        self.code_lookups: list[RoomCode] = []
        self.deleted: list[RoomCode] = []
        self.created: list[Room] = []

    def seed_active(self, record: RoomRecord) -> None:
        self.active_room = record

    def seed_room(self, record: RoomRecord) -> None:
        self.room_records[record.code.value] = record

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None:
        self.code_lookups.append(code)
        return self.room_records.get(code.value)

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None:
        self.active_lookups.append(player_id)
        return self.active_room

    async def create(self, room: Room) -> RoomRecord:
        self.created.append(room)

        room_record = RoomRecord(
            code=room.code,
            host_player_id=room.host_player_id,
            status=room.state,
            max_players=room.max_players,
            players=[
                RoomPlayerRecord(
                    player_id=member.player.id,
                    username=member.player.username,
                    avatar_mode=member.avatar_mode,
                    ready=member.ready,
                )
                for member in room.members
            ],
            created_at=room.created_at,
            expires_at=room.expires_at,
        )

        self.room_records[room.code.value] = room_record
        self.active_room = room_record

        return room_record

    async def delete(self, code: RoomCode) -> None:
        self.deleted.append(code)
        self.room_records.pop(code.value, None)


class FakeClock:
    def __init__(self, now: datetime = CREATED_AT) -> None:
        self._now = now

    def set(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class FakeCodeGenerator:
    def __init__(self, codes: list[str]) -> None:
        self._pending = [RoomCode(code) for code in codes]
        self.issued: list[RoomCode] = []

    @property
    def calls(self) -> int:
        return len(self.issued)

    def next_code(self) -> RoomCode:
        if not self._pending:
            raise AssertionError("FakeCodeGenerator has no codes left")

        code = self._pending.pop(0)
        self.issued.append(code)
        return code


class FakeRateLimiter:
    def __init__(self, allowed: bool = True) -> None:
        self.allowed = allowed
        self.calls: list[RateLimitCall] = []

    async def check(self, key: str, *, limit: int, window_sec: int) -> bool:
        self.calls.append(RateLimitCall(key=key, limit=limit, window_sec=window_sec))
        return self.allowed
