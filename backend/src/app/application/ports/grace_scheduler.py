from collections.abc import Awaitable, Callable
from typing import Protocol

from app.domain.value_objects import RoomCode


class GraceScheduler(Protocol):
    """Port: the pending disconnect-grace deadline per room (KC-D1, FR-13).

    Like ``StartScheduler``: ``schedule`` replaces any pending deadline for
    the room, so the freshest disconnect owns the grace countdown;
    ``cancel`` is a no-op when nothing is pending (KC-D3: the reconnect use
    case calls it, KC-D4: teardown calls it). The adapter owns the
    timer/task — a use case never sleeps and never spawns tasks itself.
    """

    def schedule(
        self,
        room_code: RoomCode,
        *,
        delay_seconds: float,
        action: Callable[[], Awaitable[None]],
    ) -> None: ...

    def cancel(self, room_code: RoomCode) -> None: ...
