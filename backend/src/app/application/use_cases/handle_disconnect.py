from dataclasses import dataclass

from app.application.dto.commands import FinishMatchCommand, HandleDisconnectCommand
from app.application.dto.realtime import RoomCloseReason, mappings
from app.application.ports import (
    Clock,
    ConnectionRegistry,
    GraceScheduler,
    RealtimeGateway,
    RoomRepository,
    StartScheduler,
)
from app.application.use_cases.finish_match import FinishMatchUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Room
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class HandleDisconnectUseCase:
    """Connection loss: WS close or idle-timeout (FR-13, KC-D1/D4).

    A close is applied only to the connection it names: ``remove`` is
    identity-guarded, so a late close of a superseded socket (after a
    reconnect already replaced it) is a silent no-op and never evicts the
    live connection. Repeated closes of the same socket are no-ops too.

    Every stale state is silent as well: this runs from a transport close
    callback, nobody can answer an error, and a socket that outlives its
    room is normal (the sweeper or DELETE closes it). A finished room is a
    tombstone; the last socket to leave deletes it.

    **Waiting room** — the member is removed (domain ``remove_member``,
    WAITING guard): ``player_left`` goes to the survivors and the pending
    autostart deadline dies with the roster change. The room record itself
    survives: a disconnect never deletes a room instantly (KC-R4) — TTL
    sweeps empty waiting rooms, and the departed player re-enters through
    ``join_room``. A non-member (stranger or already-processed event) is a
    silent no-op: the frame comes from a closing socket, there is nobody to
    answer with an error.

    **Running match** — ``player_disconnected {grace_sec}`` goes to the
    remaining sockets and a delayed ``forfeit`` is scheduled through
    ``GraceScheduler``; the timer itself is infrastructure (same doctrine
    as ``StartScheduler``). The deadline refuses to forfeit a player who
    re-registered in the connection registry within the grace window
    (KC-D3), and a stale deadline (the match was finalized by another
    trigger) is swallowed silently — the loser trigger stays silent.

    **Both gone (KC-D4)** — when the room has no live connections left: the
    match is finalized as ``aborted`` (never persisted), the room is
    deleted, and ``room_closed {server}`` closes what remains.
    """

    _rooms: RoomRepository
    _connections: ConnectionRegistry
    _grace: GraceScheduler
    _autostart: StartScheduler
    _clock: Clock
    _realtime_gateway: RealtimeGateway
    _finish_match: FinishMatchUseCase
    _rules: GameRulesConfig

    async def execute(self, command: HandleDisconnectCommand) -> None:
        code = RoomCode(command.room_code)
        player_id = PlayerId(command.player_id)

        if not self._connections.remove(code, player_id, connection=command.connection):
            # superseded or already processed socket: the live reconnection
            # (if any) owns the slot, so this close changes nothing (KC-D3)
            return

        room = await self._rooms.find_by_code_for_update(code)
        if room is None:
            return
        if room.is_finished:
            if not self._connections.list_room(code):
                # the match is over and the last socket has left: drop the tombstone
                await self._rooms.delete(code)
            return
        if room.is_waiting and room.expires_at <= self._clock.now():
            return  # the sweeper owns the expired lobby and its sockets

        if room.is_waiting:
            await self._remove_from_waiting_room(room, code, player_id, command.reason)
            return

        await self._disconnect_during_match(room, player_id, command.reason)

    async def _remove_from_waiting_room(
        self, room: Room, code: RoomCode, player_id: PlayerId, reason: str
    ) -> None:
        if room.member_ready(player_id) is None:
            return  # stranger or a duplicated disconnect event: quiet no-op

        room.remove_member(player_id)

        await self._rooms.save(room)
        self._autostart.cancel(code)
        await self._realtime_gateway.broadcast(
            code, mappings.player_left(player_id, reason)
        )

    async def _disconnect_during_match(
        self, room: Room, player_id: PlayerId, reason: str
    ) -> None:
        code = room.code
        if not self._connections.list_room(code):
            # KC-D4: both sides are gone — abort, never persist, close room.
            self._grace.cancel(code)
            await self._finish_match.execute(
                FinishMatchCommand(
                    room_code=code.value,
                    reason="aborted",
                    player_id=None,
                )
            )
            await self._rooms.delete(code)
            await self._realtime_gateway.close_room(code, reason=RoomCloseReason.SERVER)
            return

        grace_sec = self._rules.grace_reconnect
        match_id = room.current_match_id
        self._grace.schedule(
            code,
            delay_seconds=float(grace_sec),
            action=lambda: self._fire_grace(code, player_id, match_id),
        )
        await self._realtime_gateway.broadcast(
            code, mappings.player_disconnected(player_id, reason, grace_sec)
        )

    async def _fire_grace(
        self, code: RoomCode, leaver: PlayerId, match_id: str | None
    ) -> None:
        room = await self._rooms.find_by_code_for_update(code)
        if room is None or not room.is_running or room.current_match_id != match_id:
            return
        if any(ref.player_id == leaver for ref in self._connections.list_room(code)):
            return  # reconnected within the grace window (KC-D3)

        try:
            await self._finish_match.execute(
                FinishMatchCommand(
                    room_code=code.value,
                    reason="forfeit",
                    player_id=leaver.value,
                )
            )
        except InvalidRoomStateError:
            return  # stale deadline: the match was finalized by another trigger
