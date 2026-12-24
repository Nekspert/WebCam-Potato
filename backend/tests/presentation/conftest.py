"""Presentation fixtures: a complete fake container behind a running app.

``AppContainer`` has 18 use cases plus ports — assembling one by hand in
every HTTP test is not feasible, so this conftest wires all of them from
``tests/application/fakes.py`` exactly like ``tests/application/conftest.py``
does piecewise, and serves them through ``TestClient`` with background
passes off (HTTP tests must not start the 60 Hz loop).

The connection registry and the realtime gateway are the *same* fake pair —
mirroring the production rule that one shared store backs both ports.
"""

from collections.abc import Callable
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.application.ports import RateLimitResult
from app.application.readiness import ProbeResult, ReadinessSource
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
from app.core.config import FrontendConfig, GameRulesConfig, TURNConfig
from app.main import create_app
from app.presentation.dependencies import AppContainer
from tests.application.fakes import (
    FakeClock,
    FakeCodeGenerator,
    FakeConnectionRegistry,
    FakeGraceScheduler,
    FakeLeaderboardRepository,
    FakeMatchRepository,
    FakeMatchStore,
    FakePlayerRepository,
    FakeRateLimiter,
    FakeRealtimeGateway,
    FakeRoomRepository,
    FakeStartScheduler,
    FakeTokenService,
    RateLimitCall,
    StubFinishMatchUseCase,
)


class FakeReadinessSource:
    """Readiness port returning a fixed probe list (default: none registered).

    Empty probes = /health/ready is *vacuously* 200 with ``checks: {}`` —
    the documented caveat: production ``build_container`` must register real
    probes or readiness lies.
    """

    def __init__(self, probes: tuple = ()) -> None:
        self._probes = probes

    def probes(self) -> tuple:
        return self._probes


class StubProbe:
    """One named probe with a fixed verdict (for the 503 branch)."""

    def __init__(self, name: str, *, ok: bool, detail: str | None = None) -> None:
        self.name = name
        self._ok = ok
        self._detail = detail

    async def __call__(self) -> ProbeResult:
        return ProbeResult(name=self.name, ok=self._ok, detail=self._detail)


@pytest.fixture()
def player_repository() -> FakePlayerRepository:
    return FakePlayerRepository()


@pytest.fixture()
def room_repository() -> FakeRoomRepository:
    return FakeRoomRepository()


@pytest.fixture()
def leaderboard_repository() -> FakeLeaderboardRepository:
    return FakeLeaderboardRepository()


@pytest.fixture()
def match_store() -> FakeMatchStore:
    return FakeMatchStore()


@pytest.fixture()
def match_repository(player_repository: FakePlayerRepository) -> FakeMatchRepository:
    return FakeMatchRepository(player_repository)


@pytest.fixture()
def token_service() -> FakeTokenService:
    return FakeTokenService()


@pytest.fixture()
def rate_limiter() -> FakeRateLimiter:
    return FakeRateLimiter()


@pytest.fixture()
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture()
def code_generator() -> FakeCodeGenerator:
    return FakeCodeGenerator(codes=["A7K2", "B8L3"])


@pytest.fixture()
def realtime_gateway() -> FakeRealtimeGateway:
    return FakeRealtimeGateway()


@pytest.fixture()
def connection_registry() -> FakeConnectionRegistry:
    return FakeConnectionRegistry()


@pytest.fixture()
def start_scheduler() -> FakeStartScheduler:
    return FakeStartScheduler()


@pytest.fixture()
def grace_scheduler() -> FakeGraceScheduler:
    return FakeGraceScheduler()


@pytest.fixture()
def game_rules() -> GameRulesConfig:
    return GameRulesConfig()


@pytest.fixture()
def match_rules() -> GameRulesConfig:
    return GameRulesConfig(rng_seed=20240101)


@pytest.fixture()
def frontend_config() -> FrontendConfig:
    return FrontendConfig(frontend_url="https://play.example")


@pytest.fixture()
def readiness_source() -> FakeReadinessSource:
    return FakeReadinessSource()


@pytest.fixture()
def create_guest_player(
    player_repository: FakePlayerRepository,
    token_service: FakeTokenService,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> CreateGuestPlayerUseCase:
    return CreateGuestPlayerUseCase(
        _players=player_repository,
        _tokens=token_service,
        _limiter=rate_limiter,
        _rules=game_rules,
    )


@pytest.fixture()
def get_current_player(
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
) -> GetCurrentPlayerUseCase:
    return GetCurrentPlayerUseCase(_players=player_repository, _rooms=room_repository)


@pytest.fixture()
def create_room(
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    clock: FakeClock,
    code_generator: FakeCodeGenerator,
    rate_limiter: FakeRateLimiter,
    frontend_config: FrontendConfig,
    game_rules: GameRulesConfig,
) -> CreateRoomUseCase:
    return CreateRoomUseCase(
        _rooms=room_repository,
        _players=player_repository,
        _clock=clock,
        _generator=code_generator,
        _limiter=rate_limiter,
        _frontend=frontend_config,
        _rules=game_rules,
    )


@pytest.fixture()
def get_room(
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    rate_limiter: FakeRateLimiter,
    game_rules: GameRulesConfig,
) -> GetRoomUseCase:
    return GetRoomUseCase(
        _rooms=room_repository,
        _clock=clock,
        _limiter=rate_limiter,
        _rules=game_rules,
    )


@pytest.fixture()
def finish_match() -> StubFinishMatchUseCase:
    return StubFinishMatchUseCase()


@pytest.fixture()
def get_leaderboard(
    leaderboard_repository: FakeLeaderboardRepository,
) -> GetLeaderboardUseCase:
    return GetLeaderboardUseCase(_leaderboard=leaderboard_repository)


@pytest.fixture()
def get_rtc_config(clock: FakeClock) -> GetRtcConfigUseCase:
    return GetRtcConfigUseCase(_clock=clock, _turn=TURNConfig())


@pytest.fixture()
def delete_room(
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    start_scheduler: FakeStartScheduler,
) -> DeleteRoomUseCase:
    return DeleteRoomUseCase(
        _players=player_repository,
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _finish_match=finish_match,
        _autostart=start_scheduler,
    )


@pytest.fixture()
def join_room(
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    clock: FakeClock,
    rate_limiter: FakeRateLimiter,
    realtime_gateway: FakeRealtimeGateway,
    match_rules: GameRulesConfig,
    connection_registry: FakeConnectionRegistry,
) -> JoinRoomUseCase:
    return JoinRoomUseCase(
        _rooms=room_repository,
        _players=player_repository,
        _clock=clock,
        _limiter=rate_limiter,
        _realtime_gateway=realtime_gateway,
        _rules=match_rules,
        _connections=connection_registry,
    )


@pytest.fixture()
def start_match_use_case(
    room_repository: FakeRoomRepository,
    match_store: FakeMatchStore,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    match_rules: GameRulesConfig,
) -> StartMatchUseCase:
    return StartMatchUseCase(
        _rooms=room_repository,
        _match_store=match_store,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _rules=match_rules,
    )


@pytest.fixture()
def set_ready(
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
    start_match_use_case: StartMatchUseCase,
    match_rules: GameRulesConfig,
) -> SetReadyUseCase:
    return SetReadyUseCase(
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _scheduler=start_scheduler,
        _start_match=start_match_use_case,
        _rules=match_rules,
    )


@pytest.fixture()
def process_cursor_move(
    match_store: FakeMatchStore,
    rate_limiter: FakeRateLimiter,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> ProcessCursorMoveUseCase:
    return ProcessCursorMoveUseCase(
        _match_store=match_store,
        _limiter=rate_limiter,
        _clock=clock,
        _rules=match_rules,
    )


@pytest.fixture()
def relay_webrtc_signal(
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> RelayWebRtcSignalUseCase:
    return RelayWebRtcSignalUseCase(
        _rooms=room_repository,
        _realtime_gateway=realtime_gateway,
    )


@pytest.fixture()
def leave_room(
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    finish_match: StubFinishMatchUseCase,
    start_scheduler: FakeStartScheduler,
) -> LeaveRoomUseCase:
    return LeaveRoomUseCase(
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _finish_match=finish_match,
        _autostart=start_scheduler,
    )


@pytest.fixture()
def handle_reconnect(
    room_repository: FakeRoomRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> HandleReconnectUseCase:
    return HandleReconnectUseCase(
        _rooms=room_repository,
        _players=player_repository,
        _match_store=match_store,
        _connections=connection_registry,
        _grace=grace_scheduler,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
    )


@pytest.fixture()
def full_finish_match(
    player_repository: FakePlayerRepository,
    match_repository: FakeMatchRepository,
    match_store: FakeMatchStore,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> FinishMatchUseCase:
    """
    The FULL FinishMatchUseCase (the stub covers delete/leave only);
    RunMatchLoop and HandleDisconnect must get the real one.
    """
    return FinishMatchUseCase(
        _players=player_repository,
        _matches=match_repository,
        _match_store=match_store,
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
    )


@pytest.fixture()
def run_match_loop(
    match_store: FakeMatchStore,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    full_finish_match: FinishMatchUseCase,
) -> RunMatchLoopUseCase:
    return RunMatchLoopUseCase(
        _match_store=match_store,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _finish_match=full_finish_match,
    )


@pytest.fixture()
def handle_disconnect(
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
    start_scheduler: FakeStartScheduler,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    full_finish_match: FinishMatchUseCase,
    match_rules: GameRulesConfig,
) -> HandleDisconnectUseCase:
    return HandleDisconnectUseCase(
        _rooms=room_repository,
        _connections=connection_registry,
        _grace=grace_scheduler,
        _autostart=start_scheduler,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _finish_match=full_finish_match,
        _rules=match_rules,
    )


@pytest.fixture()
def handle_heartbeat(
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    handle_disconnect: HandleDisconnectUseCase,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> HandleHeartbeatUseCase:
    return HandleHeartbeatUseCase(
        _connections=connection_registry,
        _gateway=realtime_gateway,
        _disconnect=handle_disconnect,
        _clock=clock,
        _rules=match_rules,
    )


@pytest.fixture()
def expire_idle_rooms(
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    start_scheduler: FakeStartScheduler,
) -> ExpireIdleRoomsUseCase:
    return ExpireIdleRoomsUseCase(
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _autostart=start_scheduler,
    )


@pytest.fixture()
def fake_container(
    create_guest_player: CreateGuestPlayerUseCase,
    get_current_player: GetCurrentPlayerUseCase,
    create_room: CreateRoomUseCase,
    get_room: GetRoomUseCase,
    delete_room: DeleteRoomUseCase,
    get_leaderboard: GetLeaderboardUseCase,
    get_rtc_config: GetRtcConfigUseCase,
    join_room: JoinRoomUseCase,
    set_ready: SetReadyUseCase,
    process_cursor_move: ProcessCursorMoveUseCase,
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    leave_room: LeaveRoomUseCase,
    handle_reconnect: HandleReconnectUseCase,
    handle_disconnect: HandleDisconnectUseCase,
    run_match_loop: RunMatchLoopUseCase,
    handle_heartbeat: HandleHeartbeatUseCase,
    expire_idle_rooms: ExpireIdleRoomsUseCase,
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    readiness_source: FakeReadinessSource,
    token_service: FakeTokenService,
    rate_limiter: FakeRateLimiter,
    clock: FakeClock,
    game_rules: GameRulesConfig,
) -> AppContainer:
    return AppContainer(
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
        handle_disconnect=handle_disconnect,
        run_match_loop=run_match_loop,
        handle_heartbeat=handle_heartbeat,
        expire_idle_rooms=expire_idle_rooms,
        connections=connection_registry,  # same fake pair, as in production:
        gateway=realtime_gateway,  # one shared store backs both ports
        readiness=readiness_source,
        token_service=token_service,
        rate_limiter=rate_limiter,
        clock=clock,
        rules=game_rules,
        lifecycle=(),
    )


@pytest.fixture()
def client(fake_container: AppContainer) -> TestClient:
    with TestClient(create_app(fake_container, start_background=False)) as test_client:
        yield test_client


@pytest.fixture()
def client_factory(
    fake_container: AppContainer,
) -> Callable[[ReadinessSource], TestClient]:
    """Same container, different readiness source — for the 503 branch."""

    def _make(readiness: ReadinessSource) -> TestClient:
        container = replace(fake_container, readiness=readiness)
        return TestClient(create_app(container, start_background=False))

    return _make


class CountingRateLimiter(FakeRateLimiter):
    """Finite quota per key; the shared fake is all-or-nothing."""

    def __init__(self) -> None:
        super().__init__()
        self._counts: dict[str, int] = {}

    async def consume(
        self, key: str, *, limit: int, window_sec: int
    ) -> RateLimitResult:
        self.calls.append(RateLimitCall(key=key, limit=limit, window_sec=window_sec))
        count = self._counts.get(key, 0) + 1
        self._counts[key] = count
        allowed = count <= limit
        decision = RateLimitResult(
            allowed=allowed,
            remaining=max(0, limit - count),
            retry_after_sec=0 if allowed else window_sec,
        )
        self.decisions.append(decision)
        return decision
