"""The application container: what presentation resolves per request.

``AppContainer`` is a composition-root object, not a domain one: it groups
the use cases and ports a request needs, plus the process-scoped handles
(``clock``, ``rules``, ``readiness``, ``connections``, ``gateway``).
Construction happens once in ``bootstrap.build_container`` (production) or in
tests; nothing here constructs infrastructure itself.
"""

from dataclasses import dataclass
from typing import Protocol

from app.application.ports import (
    Clock,
    ConnectionRegistry,
    RateLimiter,
    RealtimeGateway,
    TokenService,
)
from app.application.readiness import ReadinessSource
from app.application.use_cases import (
    CreateGuestPlayerUseCase,
    CreateRoomUseCase,
    DeleteRoomUseCase,
    ExpireIdleRoomsUseCase,
    GetCurrentPlayerUseCase,
    GetLeaderboardUseCase,
    GetRoomUseCase,
    GetRtcConfigUseCase,
    HandleDisconnectUseCase,
    HandleHeartbeatUseCase,
    HandleReconnectUseCase,
    JoinRoomUseCase,
    LeaveRoomUseCase,
    ProcessCursorMoveUseCase,
    RelayWebRtcSignalUseCase,
    RunMatchLoopUseCase,
    SetReadyUseCase,
)
from app.core.config import GameRulesConfig


class AsyncCloseable(Protocol):
    """A resource the container owns and must release on shutdown."""

    async def aclose(self) -> None: ...


async def aclose_all(resources: tuple[AsyncCloseable, ...]) -> None:
    """Release owned resources in reverse registration order.

    One failing resource never prevents the others from closing: every
    exception is collected and re-raised together after the loop, so the
    caller sees the whole failure, not its first fragment. An object listed
    twice is closed exactly once.

    Only what is *listed* is closed. Use cases, ports and config that merely
    sit in the container are never introspected — ownership is explicit,
    not guessed from attribute shapes.
    """
    errors: list[Exception] = []
    seen: set[int] = set()
    for resource in reversed(resources):
        if id(resource) in seen:
            continue
        seen.add(id(resource))

        try:
            await resource.aclose()
        except Exception as exc:  # noqa: BLE001 — collected and re-raised below
            errors.append(exc)
    if errors:
        raise ExceptionGroup("container shutdown failed", errors)


@dataclass(frozen=True, slots=True, kw_only=True)
class AppContainer:
    # HTTP
    create_guest_player: CreateGuestPlayerUseCase
    get_current_player: GetCurrentPlayerUseCase
    create_room: CreateRoomUseCase
    get_room: GetRoomUseCase
    delete_room: DeleteRoomUseCase
    get_leaderboard: GetLeaderboardUseCase
    get_rtc_config: GetRtcConfigUseCase

    # WS
    join_room: JoinRoomUseCase
    set_ready: SetReadyUseCase
    process_cursor_move: ProcessCursorMoveUseCase
    relay_webrtc_signal: RelayWebRtcSignalUseCase
    leave_room: LeaveRoomUseCase
    handle_reconnect: HandleReconnectUseCase
    handle_disconnect: HandleDisconnectUseCase

    # background
    run_match_loop: RunMatchLoopUseCase
    handle_heartbeat: HandleHeartbeatUseCase
    expire_idle_rooms: ExpireIdleRoomsUseCase

    # lifecycle / infrastructure-facing
    connections: ConnectionRegistry
    gateway: RealtimeGateway
    readiness: ReadinessSource
    token_service: TokenService
    rate_limiter: RateLimiter
    clock: Clock
    rules: GameRulesConfig

    #: Resources this container owns, in startup registration order.
    #: ``aclose`` releases them in reverse. Use cases and ports above are
    #: never closed implicitly — if an adapter needs cleanup, it is wired
    #: here by ``bootstrap.build_container``, next to where it is created.
    lifecycle: tuple[AsyncCloseable, ...] = ()

    async def aclose(self) -> None:
        """Shut the container down; see :func:`aclose_all` for semantics."""
        await aclose_all(self.lifecycle)
