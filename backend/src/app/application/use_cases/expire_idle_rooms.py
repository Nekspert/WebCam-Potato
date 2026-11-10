from dataclasses import dataclass

from app.application.dto.realtime import RoomCloseReason
from app.application.ports import Clock, RealtimeGateway, RoomRepository, StartScheduler


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpireIdleRoomsUseCase:
    """Background sweep of expired ``waiting`` lobbies (KC-R6, §3.1).

    ``execute`` runs **one pass**; the presentation lifespan paces it every
    ``room_sweep_interval`` seconds, like the other background use cases.

    ``find_expired`` is only a snapshot. Each candidate is re-read under
    ``find_by_code_for_update`` and skipped unless it is still ``waiting``
    and its ``expires_at`` has passed. That covers the races a snapshot
    cannot: a match started right after the snapshot (``running`` rooms
    are never swept by TTL), or a lobby re-created under the same code
    (its new ``expires_at`` is in the future).

    Per room the order matches ``DeleteRoomUseCase``: the pending autostart
    deadline dies first, then the record is deleted, and only then
    ``close_room(timeout)`` closes the sockets, so a reconnect cannot land
    in a room that is already gone. A technical failure aborts the pass;
    the next pass retries, because every step is idempotent.
    """

    _rooms: RoomRepository
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _autostart: StartScheduler

    async def execute(self) -> None:
        now = self._clock.now()
        for candidate in await self._rooms.find_expired(now):
            room = await self._rooms.find_by_code_for_update(candidate.code)
            if room is None or not room.is_waiting or room.expires_at > now:
                continue

            self._autostart.cancel(room.code)
            await self._rooms.delete(room.code)
            await self._realtime_gateway.close_room(
                room.code, reason=RoomCloseReason.TIMEOUT
            )
