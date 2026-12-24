"""Single-worker room, match and deadline adapters."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from copy import deepcopy
from datetime import UTC, datetime
from itertools import count

from app.application.dto.read_models import RoomPlayerRecord, RoomRecord
from app.application.exceptions import (
    ActiveRoomConflictError,
    RoomCodeConflictError,
    RoomNotFoundError,
)
from app.domain.entities import Match, Room
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, RoomCode

logger = logging.getLogger(__name__)


def _record(room: Room) -> RoomRecord:
    return RoomRecord(
        code=room.code,
        host_player_id=room.host_player_id,
        status=room.state,
        max_players=room.max_players,
        players=[
            RoomPlayerRecord(
                player_id=member.player.id,
                username=member.player.username,
                ready=member.ready,
                avatar_mode=member.avatar_mode,
            )
            for member in room.members
        ],
        created_at=room.created_at,
        expires_at=room.expires_at,
    )


def _is_active(room: Room, now: datetime) -> bool:
    return room.is_running or (room.is_waiting and room.expires_at > now)


class MemoryRoomRepository:
    """Detached aggregates with optimistic writes on a single asyncio event loop.

    Validation, room replacement and membership indexing never yield. Revisions
    are allocated across rooms so an old edit cannot overwrite a recycled code.
    """

    def __init__(
        self, *, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._now = now
        self._rooms: dict[RoomCode, Room] = {}
        self._memberships: dict[PlayerId, RoomCode] = {}
        self._revisions = count(1)

    async def find_by_code(self, code: RoomCode) -> RoomRecord | None:
        room = self._rooms.get(code)
        return _record(room) if room is not None else None

    async def find_by_code_for_update(self, code: RoomCode) -> Room | None:
        return deepcopy(self._rooms.get(code))

    def _active_room(self, player_id: PlayerId, now: datetime) -> Room | None:
        code = self._memberships.get(player_id)
        if code is None:
            return None
        room = self._rooms[code]
        return room if _is_active(room, now) else None

    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None:
        room = self._active_room(player_id, self._now())
        return _record(room) if room is not None else None

    async def create(self, room: Room) -> RoomRecord:
        if room.code in self._rooms:
            raise RoomCodeConflictError(details={"room_code": room.code.value})
        return self._commit(room, previous=None)

    async def save(self, room: Room) -> RoomRecord:
        previous = self._rooms.get(room.code)
        if previous is None:
            raise RoomNotFoundError(details={"room_code": room.code.value})
        if previous.revision != room.revision:
            raise InvalidRoomStateError(
                message="Room changed since it was read",
                details={"room_code": room.code.value},
            )
        return self._commit(room, previous)

    def _commit(self, room: Room, previous: Room | None) -> RoomRecord:
        now = self._now()
        active = _is_active(room, now)
        if active:
            for member in room.members:
                owner = self._active_room(member.player.id, now)
                if owner is not None and owner.code != room.code:
                    raise ActiveRoomConflictError(
                        details={"room_code": owner.code.value}
                    )

        stored = deepcopy(room)
        stored.revision = next(self._revisions)
        if previous is not None:
            self._release_members(previous)
        self._rooms[room.code] = stored
        if active:
            for member in stored.members:
                self._memberships[member.player.id] = stored.code
        room.revision = stored.revision
        return _record(stored)

    def _release_members(self, room: Room) -> None:
        for member in room.members:
            # The player may already have joined elsewhere after this lobby expired.
            if self._memberships.get(member.player.id) == room.code:
                del self._memberships[member.player.id]

    async def find_expired(self, now: datetime) -> list[RoomRecord]:
        return [
            _record(room)
            for room in self._rooms.values()
            if room.is_waiting and room.expires_at <= now
        ]

    async def mark_finished(self, code: RoomCode) -> None:
        room = self._rooms.get(code)
        if room is not None and room.is_running:
            room.close()
            room.revision = next(self._revisions)
            self._release_members(room)

    async def delete(self, code: RoomCode) -> None:
        room = self._rooms.pop(code, None)
        if room is not None:
            self._release_members(room)


class MemoryMatchStore:
    """The game loop mutates these live objects directly at each tick."""

    def __init__(self) -> None:
        self._matches: dict[RoomCode, Match] = {}

    def put(self, match: Match) -> bool:
        if match.room_code in self._matches:
            return False
        self._matches[match.room_code] = match
        return True

    def get(self, room_code: RoomCode) -> Match | None:
        return self._matches.get(room_code)

    def list(self) -> list[Match]:
        return list(self._matches.values())

    def remove(self, room_code: RoomCode) -> Match | None:
        return self._matches.pop(room_code, None)


class DeadlineScheduler:
    """Replace pending deadlines; let actions already committing state finish."""

    def __init__(self) -> None:
        self._pending: dict[RoomCode, asyncio.Task[None]] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._closed = False

    def schedule(
        self,
        room_code: RoomCode,
        *,
        delay_seconds: float,
        action: Callable[[], Awaitable[None]],
    ) -> None:
        if self._closed:
            raise RuntimeError("Deadline scheduler has closed")
        self.cancel(room_code)
        loop = asyncio.get_running_loop()
        task = loop.create_task(
            self._run(room_code, loop.time() + delay_seconds, action)
        )
        self._pending[room_code] = task
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def cancel(self, room_code: RoomCode) -> None:
        task = self._pending.pop(room_code, None)
        if task is not None:
            task.cancel()

    async def _run(
        self,
        room_code: RoomCode,
        deadline: float,
        action: Callable[[], Awaitable[None]],
    ) -> None:
        await asyncio.sleep(max(0, deadline - asyncio.get_running_loop().time()))
        del self._pending[room_code]
        try:
            await action()
        except Exception:
            logger.exception("Deadline action failed for room %s", room_code)

    async def aclose(self) -> None:
        self._closed = True
        for task in self._pending.values():
            task.cancel()
        self._pending.clear()
        await asyncio.gather(*self._tasks, return_exceptions=True)
