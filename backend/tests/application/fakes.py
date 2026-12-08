from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from app.application.dto.commands import FinishMatchCommand
from app.application.dto.read_models import (
    LeaderboardEntry,
    LeaderboardPage,
    PlayerRecord,
    TokenClaims,
)
from app.application.dto.read_models.room_player_record import RoomPlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
from app.application.dto.realtime import CloseReason, RealtimeEvent, RoomCloseReason
from app.application.exceptions import UnauthenticatedError
from app.application.ports import ConnectionRef, RateLimitResult
from app.domain.entities import Match, Player, Room
from app.domain.value_objects import PlayerId, RoomCode, Username

CREATED_AT = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class RateLimitCall:
    key: str
    limit: int
    window_sec: int


class FakePlayerRepository:
    def __init__(self) -> None:
        self.players: dict[PlayerId, PlayerRecord] = {}
        self.lookups: list[Username] = []
        self.id_lookups: list[PlayerId] = []
        self.created_players: list[Player] = []
        self.created_records: list[PlayerRecord] = []
        self.stats_calls: list[tuple[PlayerId, int, int]] = []

    def seed(self, *records: PlayerRecord) -> None:
        for record in records:
            self.players[record.player_id] = record

    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None:
        self.id_lookups.append(player_id)
        return self.players.get(player_id)

    async def get_or_create(self, player: Player) -> tuple[PlayerRecord, bool]:
        self.lookups.append(player.username)
        for existing in self.players.values():
            if existing.username == player.username:
                return existing, False
        record = PlayerRecord(
            player_id=player.id,
            username=player.username,
            wins=0,
            losses=0,
            created_at=CREATED_AT,
            matches_played=0,
        )
        self.players[record.player_id] = record
        self.created_records.append(record)
        self.created_players.append(player)

        return record, True

    def record_result(
        self, player_id: PlayerId, *, wins_delta: int, losses_delta: int
    ) -> None:
        self.stats_calls.append((player_id, wins_delta, losses_delta))
        record = self.players[player_id]
        self.players[player_id] = replace(
            record,
            wins=record.wins + wins_delta,
            losses=record.losses + losses_delta,
            matches_played=record.matches_played + 1,
        )


class FakeMatchStore:
    """Registry of live matches with pop semantics (the claim contract)."""

    def __init__(self) -> None:
        self.matches: dict[str, Match] = {}

    def put(self, match: Match) -> bool:
        key = str(match.room_code)
        if key in self.matches:
            return False
        self.matches[key] = match
        return True

    def get(self, room_code: RoomCode) -> Match | None:
        return self.matches.get(str(room_code))

    def list(self) -> list[Match]:
        return list(self.matches.values())

    def remove(self, room_code: RoomCode) -> Match | None:
        return self.matches.pop(str(room_code), None)


class FakeMatchRepository:
    def __init__(self, players: FakePlayerRepository) -> None:
        self.players = players
        self.saved: list[Match] = []
        self.save_error: Exception | None = None

    async def save(self, match: Match) -> None:
        if self.save_error is not None:
            raise self.save_error
        if any(saved.match_id == match.match_id for saved in self.saved):
            return
        if match.winner_id and match.loser_id:
            self.players.record_result(match.winner_id, wins_delta=1, losses_delta=0)
            self.players.record_result(match.loser_id, wins_delta=0, losses_delta=1)
        else:
            for pid in match.player_ids:
                self.players.record_result(pid, wins_delta=0, losses_delta=0)
        self.saved.append(match)


class FakeStartScheduler:
    """In-memory autostart registry: pending deadline per room (fake port)."""

    def __init__(self) -> None:
        self.pending: dict[str, tuple[float, Callable[[], Awaitable[None]]]] = {}
        self.canceled: list[str] = []

    def schedule(
        self,
        room_code: RoomCode,
        *,
        delay_seconds: float,
        action: Callable[[], Awaitable[None]],
    ) -> None:
        # replacement semantics: the freshest all-ready moment owns the deadline
        self.pending[room_code.value] = (delay_seconds, action)

    def cancel(self, room_code: RoomCode) -> None:
        if self.pending.pop(room_code.value, None) is not None:
            self.canceled.append(room_code.value)


class FakeGraceScheduler:
    """In-memory disconnect-grace registry: pending deadline per room (fake)."""

    def __init__(self) -> None:
        self.pending: dict[str, tuple[float, Callable[[], Awaitable[None]]]] = {}
        self.canceled: list[str] = []

    def schedule(
        self,
        room_code: RoomCode,
        *,
        delay_seconds: float,
        action: Callable[[], Awaitable[None]],
    ) -> None:
        # replacement semantics: the freshest disconnect owns the grace window
        self.pending[room_code.value] = (delay_seconds, action)

    def cancel(self, room_code: RoomCode) -> None:
        if self.pending.pop(room_code.value, None) is not None:
            self.canceled.append(room_code.value)


class FakeTokenService:
    """Working stand-in for the JWT adapter: issue stores, decode resolves.

    ``decode`` raises the application-level error directly — the same
    translation the real adapter will perform (architecture §4.1 rule 6),
    so presentation call sites never see ``TokenError``.
    """

    def __init__(self) -> None:
        self.issued: list[tuple[PlayerId, Username]] = []
        self._tokens: dict[str, TokenClaims] = {}

    def issue(self, *, player_id: PlayerId, username: Username) -> str:
        self.issued.append((player_id, username))
        token = f"token:{player_id.value}"
        self._tokens[token] = TokenClaims(player_id=player_id, username=username)
        return token

    def decode(self, token: str) -> TokenClaims:
        claims = self._tokens.get(token)
        if claims is None:
            raise UnauthenticatedError(message="Unknown or expired token")
        return claims


class FakeRoomRepository:
    """In-memory room registry: read path plus write path a use case needs."""

    def __init__(self) -> None:
        self.active_room: RoomRecord | None = None
        #: Per-player slots for rooms created in this fake. Application tests
        #: that only need one active room keep using ``seed_active``/fallback.
        self.active_by_player: dict[str, RoomRecord] = {}
        self.active_lookups: list[PlayerId] = []
        self.room_records: dict[str, RoomRecord] = {}
        self.room_aggregates: dict[str, Room] = {}
        self.code_lookups: list[RoomCode] = []
        self.for_update_lookups: list[RoomCode] = []
        self.deleted: list[RoomCode] = []
        self.finished_marks: list[RoomCode] = []
        self.created: list[Room] = []
        self.create_errors: list[Exception] = []
        self.save_error: Exception | None = None
        self.active_room_on_create_error: RoomRecord | None = None
        self.saved_rooms: list[Room] = []

    def seed_active(self, record: RoomRecord) -> None:
        self.active_room = record

    def seed_room(self, record: RoomRecord) -> None:
        self.room_records[record.code.value] = record

    def seed_aggregate(self, room: Room) -> None:
        self.room_aggregates[room.code.value] = room

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None:
        self.code_lookups.append(code)
        return self.room_records.get(code.value)

    async def find_by_code_for_update(self, code: RoomCode) -> Room | None:
        self.for_update_lookups.append(code)
        return self.room_aggregates.get(code.value)

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None:
        self.active_lookups.append(player_id)
        if self.active_by_player:
            return self.active_by_player.get(player_id.value)
        return self.active_room

    def record_of(self, room: Room) -> RoomRecord:
        return RoomRecord(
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

    async def create(self, room: Room) -> RoomRecord:
        if self.create_errors:
            error = self.create_errors.pop(0)
            if self.active_room_on_create_error is not None:
                self.active_room = self.active_room_on_create_error
            raise error

        self.created.append(room)

        room_record = self.record_of(room)
        self.room_records[room.code.value] = room_record
        self.room_aggregates[room.code.value] = room
        self.active_room = room_record
        self.active_by_player[room.host_player_id.value] = room_record

        return room_record

    async def save(self, room: Room) -> RoomRecord:
        if self.save_error is not None:
            raise self.save_error

        self.saved_rooms.append(room)

        room_record = self.record_of(room)
        self.room_records[room.code.value] = room_record
        self.room_aggregates[room.code.value] = room

        return room_record

    async def find_expired(self, now: datetime) -> list[RoomRecord]:
        return [
            self.record_of(room)
            for room in self.room_aggregates.values()
            if room.is_waiting and room.expires_at <= now
        ]

    async def mark_finished(self, code: RoomCode) -> None:
        self.finished_marks.append(code)
        room = self.room_aggregates.get(code.value)
        if room is None or not room.is_running:
            return
        room.close()
        self.room_records[code.value] = self.record_of(room)

    async def delete(self, code: RoomCode) -> None:
        self.deleted.append(code)
        self.room_records.pop(code.value, None)
        self.room_aggregates.pop(code.value, None)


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
        self.decisions: list[RateLimitResult] = []

    async def check(self, key: str, *, limit: int, window_sec: int) -> bool:
        self.calls.append(RateLimitCall(key=key, limit=limit, window_sec=window_sec))
        return self.allowed

    async def consume(
        self, key: str, *, limit: int, window_sec: int
    ) -> RateLimitResult:
        self.calls.append(RateLimitCall(key=key, limit=limit, window_sec=window_sec))
        if self.allowed:
            decision = RateLimitResult(
                allowed=True, remaining=limit - 1, retry_after_sec=0
            )
        else:
            decision = RateLimitResult(
                allowed=False, remaining=0, retry_after_sec=window_sec
            )
        self.decisions.append(decision)
        return decision


class FakeLeaderboardRepository:
    """In-memory leaderboard: the adapter owns KC-L1 ordering (fake mirrors it).

    Sort key: ``wins DESC``, ``losses ASC``; ties keep the seed order (the
    fake stands in for ``created_at ASC``). ``total_override`` simulates a
    database holding more players than any page can show.
    """

    def __init__(self) -> None:
        self.entries: list[LeaderboardEntry] = []
        self.top_calls: list[int] = []
        self.total_override: int | None = None

    def seed(self, *entries: LeaderboardEntry) -> None:
        self.entries.extend(entries)

    async def top(self, *, limit: int) -> LeaderboardPage:
        self.top_calls.append(limit)
        ordered = sorted(self.entries, key=lambda entry: (-entry.wins, entry.losses))
        items = ordered if len(ordered) <= limit else ordered[:limit]
        total = (
            len(self.entries) if self.total_override is None else self.total_override
        )
        return LeaderboardPage(items=items, total=total)


@dataclass(frozen=True, slots=True)
class ClosedRoom:
    code: RoomCode
    reason: RoomCloseReason


@dataclass(frozen=True, slots=True)
class ClosedSocket:
    code: RoomCode
    player_id: PlayerId
    reason: CloseReason
    connection: object


class FakeRealtimeGateway:
    def __init__(self) -> None:
        self.closed_rooms: list[ClosedRoom] = []
        self.closed_sockets: list[ClosedSocket] = []
        self.broadcasts: list[tuple[RoomCode, RealtimeEvent]] = []
        self.sent: list[tuple[RoomCode, PlayerId, RealtimeEvent]] = []
        self.broadcast_error: Exception | None = None

    async def close(
        self,
        room_code: RoomCode,
        player_id: PlayerId,
        *,
        reason: CloseReason,
        connection: object | None = None,
    ) -> None:
        self.closed_sockets.append(
            ClosedSocket(
                code=room_code,
                player_id=player_id,
                reason=reason,
                connection=connection,
            )
        )

    async def close_room(self, room_code: RoomCode, *, reason: RoomCloseReason) -> None:
        self.closed_rooms.append(ClosedRoom(code=room_code, reason=reason))

    async def send_to(
        self, room_code: RoomCode, player_id: PlayerId, event: RealtimeEvent
    ) -> None:
        self.sent.append((room_code, player_id, event))

    async def broadcast(self, room_code: RoomCode, event: RealtimeEvent) -> None:
        if self.broadcast_error is not None:
            raise self.broadcast_error
        self.broadcasts.append((room_code, event))


class FakeConnectionRegistry:
    """In-memory (room, player) → connection-slot map (fake port)."""

    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], tuple[object, datetime]] = {}
        #: Every successful registration, including slots later removed; tests
        #: use it to prove a frame was processed after waiting for a later
        #: frame's response (frames are handled in order).
        self.added: list[tuple[RoomCode, PlayerId, object, datetime]] = []

    def add(
        self,
        room_code: RoomCode,
        player_id: PlayerId,
        connection: object,
        *,
        now: datetime,
    ) -> object | None:
        key = (room_code.value, player_id.value)
        slot = self.entries.get(key)
        # Same connection: a re-registration/heartbeat, not a second window.
        # Returning it as "superseded" would make presentation close itself.
        if slot is not None and slot[0] == connection:
            self.entries[key] = (connection, now)
            self.added.append((room_code, player_id, connection, now))
            return None

        handle = slot[0] if slot is not None else None
        self.entries[key] = (connection, now)
        self.added.append((room_code, player_id, connection, now))
        return handle

    def remove(
        self, room_code: RoomCode, player_id: PlayerId, *, connection: object
    ) -> bool:
        """Identity-guarded: drops the slot only while it holds ``connection``.

        Equality stands in for identity: the handles used in tests are either
        unique objects or ``str`` keys, and both compare as the adapter would.
        """
        key = (room_code.value, player_id.value)
        slot = self.entries.get(key)
        if slot is None or slot[0] != connection:
            return False
        del self.entries[key]
        return True

    def touch(self, room_code: RoomCode, player_id: PlayerId, *, now: datetime) -> bool:
        slot = self.entries.get((room_code.value, player_id.value))
        if slot is None:
            return False
        self.entries[(room_code.value, player_id.value)] = (slot[0], now)
        return True

    def find_idle(self, *, now: datetime, timeout_sec: float) -> list[ConnectionRef]:
        cutoff = now - timedelta(seconds=timeout_sec)
        return [
            ConnectionRef(
                room_code=RoomCode(room_key),
                player_id=PlayerId(player_key),
                handle=handle,
            )
            for (room_key, player_key), (handle, last_seen) in self.entries.items()
            if last_seen <= cutoff
        ]

    def list_room(self, room_code: RoomCode) -> list[ConnectionRef]:
        return [
            ConnectionRef(
                room_code=RoomCode(room_key),
                player_id=PlayerId(player_key),
                handle=handle,
            )
            for (room_key, player_key), (handle, _seen) in self.entries.items()
            if room_key == room_code.value
        ]


class StubFinishMatchUseCase:
    def __init__(self) -> None:
        self.finished: list[FinishMatchCommand] = []

    async def execute(self, command: FinishMatchCommand) -> None:
        self.finished.append(command)
