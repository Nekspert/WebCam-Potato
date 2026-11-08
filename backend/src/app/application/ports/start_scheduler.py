from collections.abc import Awaitable, Callable
from typing import Protocol

from app.domain.value_objects import RoomCode


class StartScheduler(Protocol):
    """Port: the pending autostart deadline, one per room (KC-S1).

    ``schedule`` **replaces** any pending deadline for the room, so the
    freshest "everyone is ready" moment owns the countdown; ``cancel`` is a
    no-op when nothing is pending (KC-S2). The adapter owns the timer/task —
    a use case never spawns tasks itself.
    """

    def schedule(
        self,
        room_code: RoomCode,
        *,
        delay_seconds: float,
        action: Callable[[], Awaitable[None]],
    ) -> None: ...

    def cancel(self, room_code: RoomCode) -> None: ...
