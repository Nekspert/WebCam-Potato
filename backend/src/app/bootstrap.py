"""Process-level composition helpers owned by neither domain nor transport.

``periodic`` paces one-pass background use cases (match loop, heartbeat,
room sweep) on an absolute-deadline schedule and owns their *failure*
policy: a failed pass never retries immediately, repeated failures back
off, and the exception log is throttled. ``build_container`` is the single
production wiring point for infrastructure adapters.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from starlette.websockets import WebSocket

from app.application.use_cases import (
    CreateGuestPlayerUseCase,
    CreateRoomUseCase,
    DeleteRoomUseCase,
    ExpireIdleRoomsUseCase,
    FinishMatchUseCase,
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
    StartMatchUseCase,
)
from app.core.config import get_config, get_logging_config
from app.infrastructure.live import (
    DeadlineScheduler,
    MemoryMatchStore,
    MemoryRoomRepository,
)
from app.infrastructure.persistence import (
    PostgresLeaderboardRepository,
    PostgresMatchRepository,
    PostgresPlayerRepository,
)
from app.infrastructure.rate_limiter import RedisRateLimiter
from app.infrastructure.readiness import DependencyHealth
from app.infrastructure.realtime import build_realtime_ports
from app.infrastructure.runtime import JwtTokenService, RoomCodes, SystemClock
from app.presentation.dependencies import AppContainer

logger = logging.getLogger(__name__)


async def periodic(
    interval: float,
    action: Callable[[], Awaitable[None]],
    *,
    name: str = "periodic",
    failure_log_interval: float = get_logging_config()._default_failure_log_interval,
    max_backoff: float = get_logging_config()._default_max_backoff,
) -> None:
    """Run ``action`` once per ``interval`` until canceled.

    A successful pass keeps an absolute-deadline cadence: a slow pass skips
    whole missed periods instead of drifting behind (the game loop must not
    queue a burst of catch-up ticks).

    A failing pass never retries immediately — the next attempt waits at
    least one interval, doubling up to ``2**_BACKOFF_CAP`` intervals while
    failures repeat, capped at ``max_backoff`` seconds. Without this a dead
    dependency turns the loop into a tight spin (observed: ~10**6 log lines
    in 30 s). The first failure logs a traceback; further failures are
    summarized at most once per ``failure_log_interval`` seconds with the
    consecutive-failure count, so the log stays reviewable while the cause
    is ongoing. ``name`` only labels log lines; the asyncio task name is
    set where the task is created.
    """
    if interval <= 0:
        raise ValueError(f"periodic interval must be positive, got {interval!r}")

    loop = asyncio.get_running_loop()
    next_at = loop.time()
    consecutive_failures = 0
    last_failure_log: float | None = None

    while True:
        try:
            await action()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            consecutive_failures += 1
            now = loop.time()
            backoff = min(
                interval
                * (
                    2
                    ** min(consecutive_failures - 1, get_logging_config()._backoff_cap)
                ),
                max_backoff,
            )
            next_at = now + backoff
            if (
                last_failure_log is None
                or now - last_failure_log >= failure_log_interval
            ):
                logger.error(
                    "Background pass %s failed (%d consecutive): %s",
                    name,
                    consecutive_failures,
                    exc,
                    # Traceback only for the first failure: repeated stacks
                    # from the same ongoing cause are log spam, not signal.
                    exc_info=exc if last_failure_log is None else None,
                )
                last_failure_log = now
            await asyncio.sleep(backoff)
            continue

        if consecutive_failures:
            logger.info(
                "Background pass %s recovered after %d failures",
                name,
                consecutive_failures,
            )
            consecutive_failures = 0

        next_at += interval
        delay = next_at - loop.time()
        if delay < 0:
            missed = int(-delay // interval) + 1
            next_at += missed * interval
            logger.warning("Background pass %s skipped %d periods", name, missed)
            delay = next_at - loop.time()
        await asyncio.sleep(delay)


def build_container() -> AppContainer:
    """Construct and share one set of adapters per application process."""
    config = get_config()
    rules = config.game_rules
    resources = DependencyHealth(
        config.db.postgres.database_url_asyncpg, config.backend.redis.backend_url
    )
    clock = SystemClock()
    rooms = MemoryRoomRepository(now=clock.now)
    store = MemoryMatchStore()
    players = PostgresPlayerRepository(resources.engine)
    matches = PostgresMatchRepository(resources.engine)
    leaderboard = PostgresLeaderboardRepository(resources.engine)
    connections, gateway = build_realtime_ports()
    autostart, grace = DeadlineScheduler(), DeadlineScheduler()
    tokens = JwtTokenService()
    limiter = RedisRateLimiter(resources.redis)
    start_match = StartMatchUseCase(
        _rooms=rooms,
        _match_store=store,
        _clock=clock,
        _realtime_gateway=gateway,
        _rules=rules,
    )
    finish_match = FinishMatchUseCase(
        _players=players,
        _matches=matches,
        _match_store=store,
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
    )
    handle_disconnect = HandleDisconnectUseCase(
        _rooms=rooms,
        _connections=connections,
        _grace=grace,
        _autostart=autostart,
        _clock=clock,
        _realtime_gateway=gateway,
        _finish_match=finish_match,
        _rules=rules,
    )
    create_guest_player = CreateGuestPlayerUseCase(
        _players=players,
        _tokens=tokens,
        _limiter=limiter,
        _rules=rules,
    )
    get_current_player = GetCurrentPlayerUseCase(
        _players=players,
        _rooms=rooms,
    )
    create_room = CreateRoomUseCase(
        _rooms=rooms,
        _players=players,
        _clock=clock,
        _generator=RoomCodes(),
        _limiter=limiter,
        _frontend=config.frontend,
        _rules=rules,
    )
    get_room = GetRoomUseCase(
        _rooms=rooms,
        _clock=clock,
        _limiter=limiter,
        _rules=rules,
    )
    delete_room = DeleteRoomUseCase(
        _players=players,
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
        _finish_match=finish_match,
        _autostart=autostart,
    )
    get_leaderboard = GetLeaderboardUseCase(
        _leaderboard=leaderboard,
    )
    get_rtc_config = GetRtcConfigUseCase(
        _clock=clock,
        _turn=config.turn,
    )
    join_room = JoinRoomUseCase(
        _rooms=rooms,
        _players=players,
        _clock=clock,
        _limiter=limiter,
        _realtime_gateway=gateway,
        _rules=rules,
        _connections=connections,
    )
    set_ready = SetReadyUseCase(
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
        _scheduler=autostart,
        _start_match=start_match,
        _rules=rules,
    )
    process_cursor_move = ProcessCursorMoveUseCase(
        _match_store=store,
        _limiter=limiter,
        _clock=clock,
        _rules=rules,
    )
    relay_webrtc_signal = RelayWebRtcSignalUseCase(
        _rooms=rooms,
        _realtime_gateway=gateway,
    )
    leave_room = LeaveRoomUseCase(
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
        _finish_match=finish_match,
        _autostart=autostart,
    )
    handle_reconnect = HandleReconnectUseCase(
        _rooms=rooms,
        _players=players,
        _match_store=store,
        _connections=connections,
        _grace=grace,
        _clock=clock,
        _realtime_gateway=gateway,
    )
    run_match_loop = RunMatchLoopUseCase(
        _match_store=store,
        _clock=clock,
        _realtime_gateway=gateway,
        _finish_match=finish_match,
    )
    handle_heartbeat = HandleHeartbeatUseCase(
        _connections=connections,
        _gateway=gateway,
        _disconnect=handle_disconnect,
        _clock=clock,
        _rules=rules,
    )
    expire_idle_rooms = ExpireIdleRoomsUseCase(
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
        _autostart=autostart,
    )
    return AppContainer(
        handle_disconnect=handle_disconnect,
        create_guest_player=create_guest_player,
        get_current_player=get_current_player,
        create_room=create_room,
        get_room=get_room,
        delete_room=delete_room,
        get_leaderboard=get_leaderboard,
        get_rtc_config=get_rtc_config,
        join_room=join_room,
        set_ready=set_ready,
        process_cursor_move=process_cursor_move,
        relay_webrtc_signal=relay_webrtc_signal,
        leave_room=leave_room,
        handle_reconnect=handle_reconnect,
        run_match_loop=run_match_loop,
        handle_heartbeat=handle_heartbeat,
        expire_idle_rooms=expire_idle_rooms,
        connections=connections,
        gateway=gateway,
        readiness=resources,
        token_service=tokens,
        rate_limiter=limiter,
        clock=clock,
        rules=rules,
        lifecycle=(resources, autostart, grace),
    )


def _passthrough_handle(websocket: WebSocket) -> WebSocket:
    """Fake-mode default: fakes treat the raw socket as an opaque handle.
    Production MUST inject the adapter's handle - the real
    adapters fail fast with TypeError on a raw socket otherwise."""

    return websocket
