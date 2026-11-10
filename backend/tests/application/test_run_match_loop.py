import datetime as dt

import pytest

from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RealtimeEventType
from app.application.use_cases import RunMatchLoopUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode
from app.domain.value_objects import Username, Velocity
from tests.application.fakes import (
    FakeClock,
    FakeMatchRepository,
    FakeMatchStore,
    FakePlayerRepository,
    FakeRealtimeGateway,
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


def _almost_over(match: Match) -> Match:
    """One more pass of the loop finishes it by timer."""
    assert match.rules is not None
    match.elapsed_sec = match.rules.match_duration - 1.0 / match.rules.tick_rate
    return match


def _force_goal(match: Match) -> Match:
    """Potato sits inside Alice's basket: the next tick scores a goal."""
    assert match.geometry is not None
    basket = match.geometry.sectors[0].basket
    match.potato.update_position(basket.center)
    match.potato.update_velocity(Velocity(0.0, 0.0))
    return match


def _frame_types(realtime_gateway: FakeRealtimeGateway) -> list[RealtimeEventType]:
    return [event.type for _code, event in realtime_gateway.broadcasts]


def _last_payload(realtime_gateway: FakeRealtimeGateway) -> dict:
    return realtime_gateway.broadcasts[-1][1].data


@pytest.fixture()
def active_match(
    match_store: FakeMatchStore,
    match_rules: GameRulesConfig,
    player_repository: FakePlayerRepository,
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
async def test_one_pass_ticks_and_broadcasts_game_state(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await match_loop_use_case.execute()

    assert _frame_types(realtime_gateway) == [RealtimeEventType.GAME_STATE]
    (code, _event) = realtime_gateway.broadcasts[0]
    assert code == active_match.room_code
    assert _last_payload(realtime_gateway)["seq"] == 1


@pytest.mark.asyncio
async def test_game_state_payload_matches_contract(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await match_loop_use_case.execute()

    payload = _last_payload(realtime_gateway)
    assert set(payload.keys()) == {
        "seq",
        "t",
        "players",
        "potato",
        "score",
        "remaining_sec",
    }
    assert payload == active_match.to_game_state()


@pytest.mark.asyncio
async def test_two_matches_tick_independently(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    match_rules: GameRulesConfig,
    match_store: FakeMatchStore,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    match_a = active_match
    match_b = _active_match(match_rules)
    match_store.put(match_b)

    await match_loop_use_case.execute()

    assert match_a.seq == 1
    assert match_b.seq == 1
    codes = [str(code) for code, _event in realtime_gateway.broadcasts]
    assert codes == [str(match_a.room_code), str(match_b.room_code)]


@pytest.mark.asyncio
async def test_non_active_matches_are_skipped(
    match_loop_use_case: RunMatchLoopUseCase,
    match_store: FakeMatchStore,
    match_rules: GameRulesConfig,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    ended = _active_match(match_rules)
    ended.finish_by_timer(now=NOW)
    aborted = _active_match(match_rules)
    aborted.abort(now=NOW)
    match_store.put(ended)
    match_store.put(aborted)

    await match_loop_use_case.execute()

    assert realtime_gateway.broadcasts == []
    assert ended.seq == 0
    assert aborted.seq == 0


@pytest.mark.asyncio
async def test_empty_store_is_a_silent_no_op(
    match_loop_use_case: RunMatchLoopUseCase,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    await match_loop_use_case.execute()

    assert realtime_gateway.broadcasts == []


@pytest.mark.asyncio
async def test_fixed_timestep_does_not_depend_on_wall_clock(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    match_rules: GameRulesConfig,
    realtime_gateway: FakeRealtimeGateway,
    clock: FakeClock,
) -> None:
    _one_over_rate = 1.0 / match_rules.tick_rate

    await match_loop_use_case.execute()
    clock.set(NOW + dt.timedelta(hours=3))  # wall jitter must not change the step
    await match_loop_use_case.execute()

    payload = _last_payload(realtime_gateway)
    assert payload["seq"] == 2
    assert payload["t"] == round(2.0 * _one_over_rate, 3)


@pytest.mark.asyncio
async def test_goal_broadcasts_goal_scored_then_respawn(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    match_rules: GameRulesConfig,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _force_goal(active_match)

    await match_loop_use_case.execute()

    assert _frame_types(realtime_gateway) == [
        RealtimeEventType.GAME_STATE,
        RealtimeEventType.GOAL_SCORED,
        RealtimeEventType.RESPAWN,
    ]
    goal = realtime_gateway.broadcasts[1][1].data
    alice, _bob = active_match.player_ids
    assert goal["conceded_by"] == alice.value
    assert goal["score"][str(alice)] == 1
    respawn_payload = _last_payload(realtime_gateway)
    assert respawn_payload["delay_ms"] == match_rules.respawn_delay_ms


@pytest.mark.asyncio
async def test_respawning_potato_scores_no_goal(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    _force_goal(active_match)
    await match_loop_use_case.execute()
    broadcasts_after_goal = len(realtime_gateway.broadcasts)

    await match_loop_use_case.execute()

    assert len(realtime_gateway.broadcasts) == broadcasts_after_goal + 1
    assert _frame_types(realtime_gateway)[-1] is RealtimeEventType.GAME_STATE
    goal_frames = [
        event
        for event in realtime_gateway.broadcasts[broadcasts_after_goal:]
        if event[1].type is RealtimeEventType.GOAL_SCORED
    ]
    assert goal_frames == []


@pytest.mark.asyncio
async def test_timer_expiry_finalizes_the_match(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids
    active_match.score[bob] = 1  # bob conceded more: alice wins
    _almost_over(active_match)

    await match_loop_use_case.execute()

    assert _frame_types(realtime_gateway) == [
        RealtimeEventType.GAME_STATE,
        RealtimeEventType.MATCH_FINISHED,
    ]
    assert match_store.get(active_match.room_code) is None  # claimed
    assert len(match_repository.saved) == 1
    assert player_repository.stats_calls == [(alice, 1, 0), (bob, 0, 1)]
    finished_payload = _last_payload(realtime_gateway)
    assert finished_payload["reason"] == "timer"
    assert finished_payload["winner_id"] == alice.value
    # next pass sees no live match
    await match_loop_use_case.execute()
    assert len(realtime_gateway.broadcasts) == 2


@pytest.mark.asyncio
async def test_goal_on_the_same_tick_as_timer_is_counted_first(
    match_loop_use_case: RunMatchLoopUseCase,
    active_match: Match,
    match_store: FakeMatchStore,
    match_repository: FakeMatchRepository,
    player_repository: FakePlayerRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice, bob = active_match.player_ids
    _force_goal(active_match)
    _almost_over(active_match)

    await match_loop_use_case.execute()

    assert _frame_types(realtime_gateway) == [
        RealtimeEventType.GAME_STATE,
        RealtimeEventType.GOAL_SCORED,
        RealtimeEventType.RESPAWN,
        RealtimeEventType.MATCH_FINISHED,
    ]
    _goal = realtime_gateway.broadcasts[1][1].data
    assert _goal["score"][str(alice)] == 1  # counted BEFORE finalization (KC-SC4)
    assert match_store.get(active_match.room_code) is None
    # the goal decided the result (KC-SC3): bob conceded the fewest
    assert player_repository.stats_calls == [(bob, 1, 0), (alice, 0, 1)]
    finished = _last_payload(realtime_gateway)
    assert finished["winner_id"] == bob.value
    assert len(match_repository.saved) == 1
