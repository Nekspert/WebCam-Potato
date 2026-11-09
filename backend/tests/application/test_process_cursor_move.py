import datetime as dt

import pytest

from app.application.dto.commands import ProcessCursorMoveCommand
from app.application.exceptions import TooManyRequestsError
from app.application.use_cases import ProcessCursorMoveUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode, CursorInputResult
from app.domain.exceptions import (
    InvalidCursorPositionError,
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidRoomStateError,
    NotInRoomError,
)
from app.domain.value_objects import PlayerId, Position, Username
from tests.application.fakes import (
    FakeClock,
    FakeMatchStore,
    FakeRateLimiter,
    RateLimitCall,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _active_match(rules: GameRulesConfig) -> Match:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    for player in room.players:
        room.mark_ready(player.id, True)
    match = room.start_match(now=NOW)
    match.start(rules, now=NOW)
    return match


def _waiting_match() -> Match:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    for player in room.players:
        room.mark_ready(player.id, True)
    return room.start_match(now=NOW)


def _command(
    match: Match, player_id: PlayerId | str, x: float = 0.45, y: float = 0.72
) -> ProcessCursorMoveCommand:
    value = player_id.value if isinstance(player_id, PlayerId) else player_id
    return ProcessCursorMoveCommand(
        room_code=match.room_code.value,
        player_id=value,
        x=x,
        y=y,
    )


@pytest.mark.asyncio
async def test_valid_cursor_move_updates_position_and_velocity(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    rate_limiter: FakeRateLimiter,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    match = _active_match(match_rules)
    match_store.put(match)
    alice = match.players[0]
    clock.set(NOW)

    first = await process_cursor_move.execute(_command(match, alice.id, 0.40, 0.50))

    clock.set(NOW + dt.timedelta(seconds=0.02))
    second = await process_cursor_move.execute(_command(match, alice.id, 0.42, 0.50))

    assert first is CursorInputResult.ACCEPTED
    assert second is CursorInputResult.ACCEPTED
    cursor = next(c for c in match.cursors if c.player_id == alice.id)
    assert cursor.position == Position(0.42, 0.50)
    assert cursor.velocity.vx == pytest.approx(1.0)
    assert cursor.velocity.vy == pytest.approx(0.0)

    expected_limit = int(
        match_rules.cursor_rate_limit
        * match_rules.cursor_abuse_factor
        * match_rules.cursor_abuse_window
    )
    assert rate_limiter.calls == [
        RateLimitCall(
            key=f"cursor:{alice.id.value}:{match.match_id.value}",
            limit=expected_limit,
            window_sec=match_rules.cursor_abuse_window,
        ),
        RateLimitCall(
            key=f"cursor:{alice.id.value}:{match.match_id.value}",
            limit=expected_limit,
            window_sec=match_rules.cursor_abuse_window,
        ),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(("x", "y"), [(1.2, 0.5), (0.5, -0.1), (-0.01, 1.01)])
async def test_out_of_range_coordinates_raise_validation_error_without_moving_cursor(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    match_rules: GameRulesConfig,
    x: float,
    y: float,
) -> None:
    match = _active_match(match_rules)
    match_store.put(match)
    alice = match.players[0]
    cursor = next(c for c in match.cursors if c.player_id == alice.id)
    before = cursor.position

    with pytest.raises(InvalidCursorPositionError) as raised:
        await process_cursor_move.execute(_command(match, alice.id, x, y))

    # KC-M1: sample rejected, VALIDATION_ERROR raised so WS emits a
    # non-terminal error frame while keeping the connection open
    assert raised.value.code == "VALIDATION_ERROR"
    assert raised.value.details == {"x": x, "y": y}
    assert cursor.position == before


@pytest.mark.asyncio
async def test_teleport_sample_is_silently_dropped(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    match = _active_match(match_rules)
    match_store.put(match)
    alice = match.players[0]
    clock.set(NOW)
    await process_cursor_move.execute(_command(match, alice.id, 0.50, 0.50))

    # KC-M2: distance 0.49 in 0.02 s -> speed 24.5 > 3.0 -> TELEPORT drop
    clock.set(NOW + dt.timedelta(seconds=0.02))
    result = await process_cursor_move.execute(_command(match, alice.id, 0.99, 0.50))

    assert result is CursorInputResult.TELEPORT
    cursor = next(c for c in match.cursors if c.player_id == alice.id)
    assert cursor.position == Position(0.50, 0.50)

    # last_input_at was not updated by the teleport, so a normal step next is accepted
    clock.set(NOW + dt.timedelta(seconds=0.04))
    recovery = await process_cursor_move.execute(_command(match, alice.id, 0.52, 0.50))
    assert recovery is CursorInputResult.ACCEPTED
    assert cursor.position == Position(0.52, 0.50)


@pytest.mark.asyncio
async def test_sample_above_120hz_is_silently_dropped_without_closing(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    clock: FakeClock,
    match_rules: GameRulesConfig,
) -> None:
    match = _active_match(match_rules)
    match_store.put(match)
    alice = match.players[0]
    clock.set(NOW)
    await process_cursor_move.execute(_command(match, alice.id, 0.50, 0.50))

    # KC-M3: < 1/120 s (1 ms later) -> RATE_LIMITED silent drop, no error raised
    clock.set(NOW + dt.timedelta(milliseconds=1))
    result = await process_cursor_move.execute(_command(match, alice.id, 0.51, 0.50))

    assert result is CursorInputResult.RATE_LIMITED
    cursor = next(c for c in match.cursors if c.player_id == alice.id)
    assert cursor.position == Position(0.50, 0.50)


@pytest.mark.asyncio
async def test_sustained_abuse_raises_too_many_requests_with_exact_retry_after(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    rate_limiter: FakeRateLimiter,
    match_rules: GameRulesConfig,
) -> None:
    match = _active_match(match_rules)
    match_store.put(match)
    alice = match.players[0]
    cursor = next(c for c in match.cursors if c.player_id == alice.id)
    before = cursor.position
    rate_limiter.allowed = False

    with pytest.raises(TooManyRequestsError) as raised:
        await process_cursor_move.execute(_command(match, alice.id, 0.45, 0.72))

    # KC-M4: >= 240/s for 5 s -> TOO_MANY_REQUESTS (presentation closes with 4429)
    assert raised.value.code == "TOO_MANY_REQUESTS"
    assert raised.value.details == {
        "limit": 1200,
        "window_sec": 5,
        "retry_after_sec": 5,
    }
    assert cursor.position == before


@pytest.mark.asyncio
async def test_missing_match_raises_invalid_room_state_before_rate_limiter(
    process_cursor_move: ProcessCursorMoveUseCase,
    rate_limiter: FakeRateLimiter,
) -> None:
    with pytest.raises(InvalidRoomStateError) as raised:
        await process_cursor_move.execute(
            ProcessCursorMoveCommand(
                room_code="A7K2",
                player_id=PlayerId.generate().value,
                x=0.5,
                y=0.5,
            )
        )

    assert raised.value.code == "INVALID_ROOM_STATE"
    assert rate_limiter.calls == []


@pytest.mark.asyncio
async def test_non_active_match_raises_invalid_room_state_before_rate_limiter(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    rate_limiter: FakeRateLimiter,
) -> None:
    waiting = _waiting_match()
    match_store.put(waiting)
    alice = waiting.players[0]

    with pytest.raises(InvalidRoomStateError) as raised:
        await process_cursor_move.execute(_command(waiting, alice.id))

    assert raised.value.code == "INVALID_ROOM_STATE"
    assert rate_limiter.calls == []


@pytest.mark.asyncio
async def test_ended_match_raises_invalid_room_state_before_rate_limiter(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    rate_limiter: FakeRateLimiter,
    match_rules: GameRulesConfig,
) -> None:
    match = _active_match(match_rules)
    match.finish_by_timer(now=NOW)
    match_store.put(match)
    alice = match.players[0]

    with pytest.raises(InvalidRoomStateError):
        await process_cursor_move.execute(_command(match, alice.id))

    assert rate_limiter.calls == []


@pytest.mark.asyncio
async def test_non_participant_raises_not_in_room_before_rate_limiter(
    process_cursor_move: ProcessCursorMoveUseCase,
    match_store: FakeMatchStore,
    rate_limiter: FakeRateLimiter,
    match_rules: GameRulesConfig,
) -> None:
    match = _active_match(match_rules)
    match_store.put(match)
    stranger = PlayerId.generate()

    with pytest.raises(NotInRoomError) as raised:
        await process_cursor_move.execute(_command(match, stranger))

    assert raised.value.code == "NOT_IN_ROOM"
    assert raised.value.details == {
        "room_code": match.room_code.value,
        "player_id": stranger.value,
    }
    assert rate_limiter.calls == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_io(
    process_cursor_move: ProcessCursorMoveUseCase,
    rate_limiter: FakeRateLimiter,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await process_cursor_move.execute(
            ProcessCursorMoveCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
                x=0.5,
                y=0.5,
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await process_cursor_move.execute(
            ProcessCursorMoveCommand(
                room_code="A7K2",
                player_id="not-a-uuid",
                x=0.5,
                y=0.5,
            )
        )

    assert rate_limiter.calls == []
