from typing import Protocol

from app.domain.entities import Match
from app.domain.value_objects import RoomCode


class MatchStore(Protocol):
    """Port: in-memory registry of live matches, keyed by room code.

    A running ``Match`` (60 Hz ticks, cursors, score) lives here, not in
    ``MatchRepository``: per-tick writes to PostgreSQL are forbidden by
    architecture. ``get`` hands out the live mutable aggregate, so only
    one game loop may write to it. ``remove`` is an atomic pop so a match
    cannot be finalized twice (timer vs ``FinishMatchUseCase``). ``put``
    returns ``False`` when the room already has a live match instead of
    silently replacing it.
    """

    def put(self, match: Match) -> bool: ...

    def get(self, room_code: RoomCode) -> Match | None: ...

    def list(self) -> list[Match]: ...

    def remove(self, room_code: RoomCode) -> Match | None: ...
