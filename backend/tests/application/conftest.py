from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_record import RoomRecord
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
from app.domain.enums import RoomState
from app.domain.value_objects import PlayerId, RoomCode, Username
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
    StubFinishMatchUseCase,
)


@pytest.fixture()
def player_repository() -> FakePlayerRepository:
    return FakePlayerRepository()


@pytest.fixture()
def token_service() -> FakeTokenService:
    return FakeTokenService()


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
def room_repository() -> FakeRoomRepository:
    return FakeRoomRepository()


@pytest.fixture()
def leaderboard_repository() -> FakeLeaderboardRepository:
    return FakeLeaderboardRepository()


@pytest.fixture()
def get_current_player(
    player_repository: FakePlayerRepository,
    room_repository: FakeRoomRepository,
) -> GetCurrentPlayerUseCase:
    return GetCurrentPlayerUseCase(_players=player_repository, _rooms=room_repository)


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
def get_leaderboard(
    leaderboard_repository: FakeLeaderboardRepository,
) -> GetLeaderboardUseCase:
    return GetLeaderboardUseCase(_leaderboard=leaderboard_repository)


@pytest.fixture()
def get_rtc_config(clock: FakeClock) -> GetRtcConfigUseCase:
    return GetRtcConfigUseCase(_clock=clock, _turn=TURNConfig())


@pytest.fixture()
def existing_player_record() -> PlayerRecord:
    return PlayerRecord(
        player_id=PlayerId.generate(),
        username=Username("guest01"),
        wins=7,
        losses=3,
        created_at=datetime(2023, 5, 6, 7, 8, 9, tzinfo=UTC),
        matches_played=12,
    )


@pytest.fixture()
def make_player_record() -> Callable[..., PlayerRecord]:
    def _make(
        username: str = "guest02", *, player_id: PlayerId | None = None
    ) -> PlayerRecord:
        return PlayerRecord(
            player_id=player_id if player_id is not None else PlayerId.generate(),
            username=Username(username),
            wins=0,
            losses=0,
            matches_played=0,
            created_at=datetime(2023, 5, 6, 7, 8, 9, tzinfo=UTC),
        )

    return _make


@pytest.fixture()
def existing_player(
    player_repository: FakePlayerRepository,
    existing_player_record: PlayerRecord,
) -> PlayerRecord:
    player_repository.seed(existing_player_record)
    return existing_player_record


@pytest.fixture()
def waiting_room_record(existing_player_record: PlayerRecord) -> RoomRecord:
    return RoomRecord(
        code=RoomCode("A7K2"),
        host_player_id=existing_player_record.player_id,
        status=RoomState.WAITING,
        max_players=2,
        players=[],
        created_at=datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC),
        expires_at=datetime(2024, 1, 2, 3, 10, 5, tzinfo=UTC),
    )


@pytest.fixture()
def finished_room_record(existing_player_record: PlayerRecord) -> RoomRecord:
    return RoomRecord(
        code=RoomCode("A7K2"),
        host_player_id=existing_player_record.player_id,
        status=RoomState.FINISHED,
        max_players=2,
        players=[],
        created_at=datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC),
        expires_at=datetime(2024, 1, 2, 3, 10, 5, tzinfo=UTC),
    )


@pytest.fixture()
def running_room_record(existing_player_record: PlayerRecord) -> RoomRecord:
    return RoomRecord(
        code=RoomCode("A7K2"),
        host_player_id=existing_player_record.player_id,
        status=RoomState.RUNNING,
        max_players=2,
        players=[],
        created_at=datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC),
        expires_at=datetime(2024, 1, 2, 3, 10, 5, tzinfo=UTC),
    )


@pytest.fixture()
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture()
def code_generator() -> FakeCodeGenerator:
    return FakeCodeGenerator(codes=["A7K2", "B8L3"])


@pytest.fixture()
def rate_limiter() -> FakeRateLimiter:
    return FakeRateLimiter()


@pytest.fixture()
def realtime_gateway() -> FakeRealtimeGateway:
    return FakeRealtimeGateway()


@pytest.fixture()
def game_rules() -> GameRulesConfig:
    return GameRulesConfig(
        room_existing_timeout=90,
        rooms_per_minute=3,
        guest_auth_per_minute=4,
        room_lookup_per_minute=5,
        max_players=3,
    )


@pytest.fixture()
def frontend_config() -> FrontendConfig:
    return FrontendConfig(frontend_url="https://play.example")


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
def finish_match() -> StubFinishMatchUseCase:
    return StubFinishMatchUseCase()


@pytest.fixture()
def match_store() -> FakeMatchStore:
    return FakeMatchStore()


@pytest.fixture()
def match_repository(player_repository: FakePlayerRepository) -> FakeMatchRepository:
    return FakeMatchRepository(player_repository)


@pytest.fixture()
def match_rules() -> GameRulesConfig:
    """Default gameplay rules (max_players=2) for building an active Match."""

    return GameRulesConfig(rng_seed=20240101)


@pytest.fixture()
def finish_match_use_case(
    player_repository: FakePlayerRepository,
    match_repository: FakeMatchRepository,
    match_store: FakeMatchStore,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
) -> FinishMatchUseCase:
    return FinishMatchUseCase(
        _players=player_repository,
        _matches=match_repository,
        _match_store=match_store,
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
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
def start_scheduler() -> FakeStartScheduler:
    return FakeStartScheduler()


@pytest.fixture()
def set_ready_use_case(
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
def match_loop_use_case(
    match_store: FakeMatchStore,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    finish_match_use_case: FinishMatchUseCase,
) -> RunMatchLoopUseCase:
    return RunMatchLoopUseCase(
        _match_store=match_store,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _finish_match=finish_match_use_case,
    )


@pytest.fixture()
def connection_registry() -> FakeConnectionRegistry:
    return FakeConnectionRegistry()


@pytest.fixture()
def grace_scheduler() -> FakeGraceScheduler:
    return FakeGraceScheduler()


@pytest.fixture()
def handle_disconnect_use_case(
    room_repository: FakeRoomRepository,
    connection_registry: FakeConnectionRegistry,
    grace_scheduler: FakeGraceScheduler,
    start_scheduler: FakeStartScheduler,
    clock: FakeClock,
    realtime_gateway: FakeRealtimeGateway,
    finish_match_use_case: FinishMatchUseCase,
    match_rules: GameRulesConfig,
) -> HandleDisconnectUseCase:
    return HandleDisconnectUseCase(
        _rooms=room_repository,
        _connections=connection_registry,
        _grace=grace_scheduler,
        _autostart=start_scheduler,
        _clock=clock,
        _realtime_gateway=realtime_gateway,
        _finish_match=finish_match_use_case,
        _rules=match_rules,
    )


@pytest.fixture()
def handle_heartbeat(
    connection_registry: FakeConnectionRegistry,
    realtime_gateway: FakeRealtimeGateway,
    handle_disconnect_use_case: HandleDisconnectUseCase,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> HandleHeartbeatUseCase:
    return HandleHeartbeatUseCase(
        _connections=connection_registry,
        _gateway=realtime_gateway,
        _disconnect=handle_disconnect_use_case,
        _clock=clock,
        _rules=match_rules,
    )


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
