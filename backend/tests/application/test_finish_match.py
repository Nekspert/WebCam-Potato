import asyncio
import datetime as dt

import pytest

from app.application.dto.commands import FinishMatchCommand
from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RealtimeEvent, RealtimeEventType
from app.application.use_cases import FinishMatchUseCase, RunMatchLoopUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import (
    FakeClock,
    FakeMatchRepository,
    FakeMatchStore,
    FakePlayerRepository,
    FakeRealtimeGateway,
    FakeRoomRepository,
)

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


def _active_match(rules: GameRulesConfig) -> Match:
    """Alice (webcam, host) vs Bob (avatar), started at NOW."""

    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=dt.timedelta(minutes=6),
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    match = Match.create_from_room(room, now=NOW)
    match.start(rules, now=NOW)
    return match


def _command(
    match: Match, reason: str, player_id: str | None = None
) -> FinishMatchCommand:
    return FinishMatchCommand(
        room_code=str(match.room_code), reason=reason, player_id=player_id
    )


def _payload(realtime_gateway: FakeRealtimeGateway, match: Match) -> dict:
    (code, event) = realtime_gateway.broadcasts[0]
    assert code == match.room_code
    assert event.type == RealtimeEventType.MATCH_FINISHED
    return event.data


def _running_room_for(match: Match) -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=dt.timedelta(minutes=6),
        code=match.room_code,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    for player in room.players:
        room.mark_ready(player.id, True)
    room.start_match(now=NOW)
    return room


class _RoomStateAtBroadcast(FakeRealtimeGateway):
    """Captures the room's state at the moment each frame goes out."""

    def __init__(self, rooms: FakeRoomRepository, code: RoomCode) -> None:
        super().__init__()
        self._rooms = rooms
        self._code = code
        self.states_at_frames: list[RoomState] = []

    async def broadcast(self, room_code: RoomCode, event: RealtimeEvent) -> None:
        self.states_at_frames.append(
            self._rooms.room_aggregates[self._code.value].state
        )
        await super().broadcast(room_code, event)


@pytest.mark.asyncio
async def test_match_end_finishes_its_room_before_the_frame(
    player_repository: FakePlayerRepository,
    match_repository: FakeMatchRepository,
    match_store: FakeMatchStore,
    room_repository: FakeRoomRepository,
    clock: FakeClock,
    active_match: Match,
) -> None:
    room = _running_room_for(active_match)
    room_repository.seed_aggregate(room)
    gateway = _RoomStateAtBroadcast(room_repository, active_match.room_code)
    use_case = FinishMatchUseCase(
        _players=player_repository,
        _matches=match_repository,
        _match_store=match_store,
        _rooms=room_repository,
        _clock=clock,
        _realtime_gateway=gateway,
    )

    await use_case.execute(_command(active_match, "timer"))

    # a client that answers match_finished with join must get ROOM_CLOSED
    assert room_repository.finished_marks == [active_match.room_code]
    assert room.is_finished
    assert gateway.states_at_frames == [RoomState.FINISHED]


@pytest.mark.asyncio
async def test_aborted_match_also_finishes_its_room(
    finish_match_use_case: FinishMatchUseCase,
    room_repository: FakeRoomRepository,
    active_match: Match,
) -> None:
    room = _running_room_for(active_match)
    room_repository.seed_aggregate(room)

    await finish_match_use_case.execute(_command(active_match, "aborted"))

    # aborted is never persisted, but the room still stops being a live match
    assert room.is_finished
    assert room_repository.saved_rooms == []


def _player_frame(payload: dict, player_id: PlayerId) -> dict:
    return next(
        entry for entry in payload["players"] if entry["player_id"] == player_id.value
    )


@pytest.fixture()
def active_match(
    match_store: FakeMatchStore,
    player_repository: FakePlayerRepository,
    match_rules: GameRulesConfig,
) -> Match:
    match = _active_match(match_rules)
    match_store.put(match)
    for player in match.players:
        player_repository.seed(
            PlayerRecord(
                player_id=player.id,
                username=player.username,
                wins=0,
                losses=0,
                matches_played=0,
                created_at=NOW,
            )
        )
    return match


@pytest.mark.asyncio
async def test_timer_with_winner(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids
    active_match.score[bob] = 1  # conceded goals: bob loses

    await finish_match_use_case.execute(_command(active_match, "timer"))

    assert len(match_repository.saved) == 1
    assert player_repository.stats_calls == [(alice, 1, 0), (bob, 0, 1)]

    payload = _payload(realtime_gateway, active_match)
    assert payload["reason"] == "timer"
    assert payload["draw"] is False
    assert payload["winner_id"] == alice.value
    assert _player_frame(payload, alice)["wins"] == 1
    assert _player_frame(payload, alice)["losses"] == 0
    assert _player_frame(payload, bob)["wins"] == 0
    assert _player_frame(payload, bob)["losses"] == 1
    assert match_store.get(active_match.room_code) is None


@pytest.mark.asyncio
async def test_timer_draw_records_a_match_without_changing_counters(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids

    await finish_match_use_case.execute(_command(active_match, "timer"))

    payload = _payload(realtime_gateway, active_match)
    assert payload["winner_id"] is None
    assert payload["draw"] is True
    assert all(
        player_repository.players[pid].matches_played == 1 for pid in (alice, bob)
    )
    assert _player_frame(payload, alice)["wins"] == 0
    assert _player_frame(payload, bob)["losses"] == 0


@pytest.mark.asyncio
async def test_forfeit_gives_win_to_the_player_who_stayed(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids

    await finish_match_use_case.execute(
        _command(active_match, "forfeit", player_id=alice.value)
    )

    assert len(match_repository.saved) == 1
    assert player_repository.stats_calls == [(bob, 1, 0), (alice, 0, 1)]

    payload = _payload(realtime_gateway, active_match)
    assert payload["reason"] == "forfeit"
    assert payload["winner_id"] == bob.value
    assert payload["draw"] is False


@pytest.mark.asyncio
async def test_aborted_is_broadcast_but_never_persisted(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await finish_match_use_case.execute(_command(active_match, "aborted"))

    assert match_repository.saved == []
    assert player_repository.stats_calls == []

    payload = _payload(realtime_gateway, active_match)
    assert payload["reason"] == "aborted"
    assert payload["winner_id"] is None
    assert payload["draw"] is False


@pytest.mark.asyncio
async def test_second_execute_is_a_no_op(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    active_match.score[active_match.player_ids[1]] = 1

    await finish_match_use_case.execute(_command(active_match, "timer"))
    await finish_match_use_case.execute(_command(active_match, "timer"))

    assert len(match_repository.saved) == 1
    assert len(player_repository.stats_calls) == 2
    assert len(realtime_gateway.broadcasts) == 1


@pytest.mark.asyncio
async def test_command_after_tick_finalization_reports_timer_outcome(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids
    active_match.score[bob] = 1
    active_match.finish_by_timer(now=NOW + dt.timedelta(seconds=90))

    await finish_match_use_case.execute(_command(active_match, "aborted"))

    payload = _payload(realtime_gateway, active_match)
    assert payload["reason"] == "timer"  # from match.finish_reason, not the command
    assert payload["winner_id"] == alice.value
    assert player_repository.stats_calls == [(alice, 1, 0), (bob, 0, 1)]
    assert len(match_repository.saved) == 1
    assert len(realtime_gateway.broadcasts) == 1


@pytest.mark.asyncio
async def test_parallel_executes_claim_the_match_once(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await asyncio.gather(
        finish_match_use_case.execute(_command(active_match, "timer")),
        finish_match_use_case.execute(_command(active_match, "aborted")),
    )

    assert len(realtime_gateway.broadcasts) == 1
    assert len(match_repository.saved) <= 1


@pytest.mark.asyncio
async def test_forfeit_without_player_id_is_rejected_before_claim(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    with pytest.raises(InvalidRoomStateError):
        await finish_match_use_case.execute(_command(active_match, "forfeit"))

    assert match_store.get(active_match.room_code) is active_match
    assert match_repository.saved == []
    assert player_repository.stats_calls == []
    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_profile_read_failure_after_commit_can_retry_without_double_count(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice, bob = active_match.player_ids
    active_match.score[bob] = 1

    async def unavailable(player_id):
        raise RuntimeError("database is down")

    with monkeypatch.context() as patch:
        patch.setattr(player_repository, "find_by_id", unavailable)
        with pytest.raises(RuntimeError, match="database is down"):
            await finish_match_use_case.execute(_command(active_match, "timer"))

    assert len(match_repository.saved) == 1
    assert realtime_gateway.broadcasts == []

    await finish_match_use_case.execute(_command(active_match, "timer"))
    assert len(match_repository.saved) == 1
    assert _player_frame(_payload(realtime_gateway, active_match), alice)["wins"] == 1


@pytest.mark.asyncio
async def test_broadcast_failure_does_not_roll_back_state(
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    active_match.score[active_match.player_ids[1]] = 1
    realtime_gateway.broadcast_error = RuntimeError("socket is gone")

    with pytest.raises(RuntimeError, match="socket is gone"):
        await finish_match_use_case.execute(_command(active_match, "timer"))

    assert len(match_repository.saved) == 1
    assert len(player_repository.stats_calls) == 2
    assert match_store.get(active_match.room_code) is None


@pytest.mark.asyncio
async def test_loop_retries_failed_forfeit_with_its_original_outcome(
    match_loop_use_case: RunMatchLoopUseCase,
    finish_match_use_case: FinishMatchUseCase,
    active_match: Match,
    match_repository: FakeMatchRepository,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids
    match_repository.save_error = RuntimeError("database is down")

    with pytest.raises(RuntimeError, match="database is down"):
        await finish_match_use_case.execute(
            _command(active_match, "forfeit", bob.value)
        )

    assert match_store.get(active_match.room_code) is active_match
    assert match_repository.saved == []
    assert realtime_gateway.broadcasts == []

    match_repository.save_error = None
    await match_loop_use_case.execute()
    payload = _payload(realtime_gateway, active_match)
    assert payload["reason"] == "forfeit"
    assert payload["winner_id"] == alice.value
    assert match_store.get(active_match.room_code) is None
