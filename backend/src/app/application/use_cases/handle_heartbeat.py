from dataclasses import dataclass

from app.application.dto.commands import HandleDisconnectCommand
from app.application.dto.realtime import CloseReason
from app.application.exceptions import RoomNotFoundError
from app.application.ports import Clock, ConnectionRegistry, RealtimeGateway
from app.application.use_cases.handle_disconnect import HandleDisconnectUseCase
from app.core.config import GameRulesConfig


@dataclass(frozen=True, slots=True, kw_only=True)
class HandleHeartbeatUseCase:
    """Idle sweep: connections silent for ``heartbeat_timeout`` (KC-D1, §11).

    ``ping`` itself is not a use case: presentation refreshes ``last_seen``
    on every inbound frame through ``ConnectionRegistry.touch``, and a
    use case that only delegated to it would add nothing.

    ``execute`` runs **one pass**; the presentation lifespan paces it every
    ``heartbeat_interval`` seconds, like ``RunMatchLoopUseCase``.

    Per idle connection the order is fixed: close the socket with
    ``CloseReason.IDLE`` (``4001``) first, while the gateway can still find
    it by ``(room_code, player_id)``; then ``HandleDisconnectUseCase`` with
    ``reason="timeout"`` for the same handle. The disconnect path is the
    only owner of the room transition (``player_left`` / ``player_disconnected``
    / abort), and the identity guard in ``remove`` makes the socket's own
    close callback a no-op once this pass has run, so the reason is not
    lost to whichever close arrives first.

    A room that is already gone still leaves its socket closed: the
    ``RoomNotFoundError`` from the disconnect path is swallowed per
    connection, so one stale entry never stops the rest of the pass.
    """

    _connections: ConnectionRegistry
    _gateway: RealtimeGateway
    _disconnect: HandleDisconnectUseCase
    _clock: Clock
    _rules: GameRulesConfig

    async def execute(self) -> None:
        idle = self._connections.find_idle(
            now=self._clock.now(),
            timeout_sec=self._rules.heartbeat_timeout,
        )
        for ref in idle:
            await self._gateway.close(
                ref.room_code, ref.player_id, reason=CloseReason.IDLE
            )
            try:
                await self._disconnect.execute(
                    HandleDisconnectCommand(
                        room_code=ref.room_code.value,
                        player_id=ref.player_id.value,
                        reason="timeout",
                        connection=ref.handle,
                    )
                )
            except RoomNotFoundError:
                continue
