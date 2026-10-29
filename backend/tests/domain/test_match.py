import datetime as dt

import pytest

from app.domain.entities import Match, Player, Room
from app.domain.enums import (
    AvatarMode,
    CursorInputResult,
    FinishReason,
    MatchState,
    RoomState,
)
from app.domain.events import GoalScored, MatchFinished, Respawn
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import (
    Geometry,
    MatchId,
    MatchParticipant,
    PlayerId,
    Position,
    Username,
    Velocity,
)

pytestmark = pytest.mark.unit


NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
TTL = dt.timedelta(minutes=6)


def _room() -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=TTL,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


@pytest.fixture()
def room() -> Room:
    return _room()


@pytest.fixture()
def match(room: Room) -> Match:
    return Match.create_from_room(room, now=NOW)


@pytest.fixture()
def active_match(match: Match, game_rules) -> Match:
    match.start(game_rules, now=NOW)
    return match


def _cursor(match: Match, player_id: PlayerId):
    return next(cursor for cursor in match.cursors if cursor.player_id == player_id)


class TestMatchCreate:
    def test_create_from_room_ok(self, room: Room) -> None:
        match = Match.create_from_room(room, now=NOW)

        assert isinstance(match.match_id, MatchId)
        assert match.room_code == room.code
        assert len(match.players) == 2
        assert [participant.avatar_mode for participant in match.participants] == [
            AvatarMode.WEBCAM,
            AvatarMode.AVATAR,
        ]
        assert match.state == MatchState.WAITING
        assert match.cursors == []
        assert match.score == {}
        assert match.created_at == NOW

    def test_participants_are_detached_from_lobby(self, room: Room) -> None:
        match = Match.create_from_room(room, now=NOW)

        room.members[0].player.username = Username("changed")

        assert match.participants[0].username == Username("alice")

    def test_rejects_non_waiting_room(self, room: Room) -> None:
        room.state = RoomState.RUNNING

        with pytest.raises(InvalidRoomStateError):
            Match.create_from_room(room, now=NOW)

    def test_rejects_room_with_too_few_players(self) -> None:
        room = Room.create(
            Player(username=Username("alice")),
            avatar_mode=AvatarMode.WEBCAM,
            ttl=TTL,
        )

        with pytest.raises(InvalidRoomStateError):
            Match.create_from_room(room, now=NOW)


class TestMatchLifecycle:
    def test_default_properties(self, match: Match) -> None:
        assert match.is_waiting is True
        assert match.is_active is False
        assert match.is_finished is False
        assert match.is_respawning is False
        assert match.player_ids == [player.id for player in match.players]

    def test_start_builds_state(self, match: Match, game_rules) -> None:
        match.start(game_rules, now=NOW)

        assert match.state == MatchState.ACTIVE
        assert isinstance(match.geometry, Geometry)
        assert len(match.cursors) == 2
        assert match.score == {player.id: 0 for player in match.players}
        assert match.seq == 0
        assert match.elapsed_sec == 0.0
        assert match.remaining_sec == game_rules.match_duration
        assert match.started_at == NOW
        assert match.potato.velocity.speed == pytest.approx(
            game_rules.potato_base_speed
        )

    def test_start_only_from_waiting(self, active_match: Match, game_rules) -> None:
        with pytest.raises(InvalidRoomStateError):
            active_match.start(game_rules, now=NOW)

    def test_start_requires_enough_players(self, game_rules) -> None:
        room = Room.create(
            Player(username=Username("solo")),
            avatar_mode=AvatarMode.WEBCAM,
            ttl=TTL,
        )
        match = Match(
            room_code=room.code,
            participants=[
                MatchParticipant(
                    player=Player(username=Username("solo")),
                    avatar_mode=AvatarMode.WEBCAM,
                )
            ],
            created_at=NOW,
        )

        with pytest.raises(InvalidRoomStateError):
            match.start(game_rules, now=NOW)


class TestCursorInput:
    def test_not_in_match_before_start(self, match: Match) -> None:
        player = match.players[0]

        assert (
            match.apply_cursor_input(player.id, 0.5, 0.5, now=NOW)
            == CursorInputResult.NOT_IN_MATCH
        )

    def test_unknown_player(self, active_match: Match) -> None:
        assert (
            active_match.apply_cursor_input(PlayerId.generate(), 0.5, 0.5, now=NOW)
            == CursorInputResult.UNKNOWN_PLAYER
        )

    def test_out_of_range(self, active_match: Match) -> None:
        player = active_match.players[0]

        assert (
            active_match.apply_cursor_input(player.id, 1.2, 0.5, now=NOW)
            == CursorInputResult.OUT_OF_RANGE
        )
        assert (
            active_match.apply_cursor_input(player.id, 0.5, -0.1, now=NOW)
            == CursorInputResult.OUT_OF_RANGE
        )

    def test_accepts_then_rate_limits(self, active_match: Match) -> None:
        player = active_match.players[0]

        assert (
            active_match.apply_cursor_input(player.id, 0.5, 0.5, now=NOW)
            == CursorInputResult.ACCEPTED
        )
        assert (
            active_match.apply_cursor_input(player.id, 0.51, 0.5, now=NOW)
            == CursorInputResult.RATE_LIMITED
        )

    def test_teleport_is_ignored(self, active_match: Match) -> None:
        player = active_match.players[0]
        active_match.apply_cursor_input(player.id, 0.5, 0.5, now=NOW)

        result = active_match.apply_cursor_input(
            player.id, 0.99, 0.5, now=NOW + dt.timedelta(seconds=0.02)
        )

        assert result == CursorInputResult.TELEPORT
        assert _cursor(active_match, player.id).position == Position(0.5, 0.5)

    def test_legit_move_accepted_after_teleport(self, active_match: Match) -> None:
        player = active_match.players[0]
        active_match.apply_cursor_input(player.id, 0.5, 0.5, now=NOW)
        active_match.apply_cursor_input(
            player.id, 0.99, 0.5, now=NOW + dt.timedelta(seconds=0.02)
        )

        result = active_match.apply_cursor_input(
            player.id, 0.51, 0.5, now=NOW + dt.timedelta(seconds=0.04)
        )

        assert result == CursorInputResult.ACCEPTED
        assert _cursor(active_match, player.id).position == Position(0.51, 0.5)


class TestTick:
    def test_tick_requires_active(self, match: Match) -> None:
        with pytest.raises(InvalidRoomStateError):
            match.tick(0.1, now=NOW)

    def test_tick_advances_simulation(self, active_match: Match) -> None:
        active_match.tick(0.1, now=NOW)

        assert active_match.seq == 1
        assert active_match.elapsed_sec == pytest.approx(0.1)

    def test_goal_scores_for_basket_owner_and_respawns(
        self, active_match: Match
    ) -> None:
        alice, bob = active_match.players
        geometry = active_match.geometry
        assert geometry is not None
        basket = geometry.basket_for(alice.id)
        assert basket is not None
        active_match.potato.update_position(basket.center)
        active_match.potato.update_velocity(Velocity(0.0, 0.0))

        events = active_match.tick(0.1, now=NOW)

        goal = next(event for event in events if isinstance(event, GoalScored))
        assert goal.conceded_by == alice.id
        assert goal.scored_by == bob.id
        assert goal.score[alice.id] == 1
        assert active_match.score[alice.id] == 1
        assert active_match.score[bob.id] == 0

        assert any(isinstance(event, Respawn) for event in events)
        assert active_match.is_respawning is True
        assert active_match.potato.position == geometry.arena.center

    def test_potato_respawns_after_delay(self, active_match: Match, game_rules) -> None:
        alice = active_match.players[0]
        geometry = active_match.geometry
        assert geometry is not None
        basket = geometry.basket_for(alice.id)
        assert basket is not None
        active_match.potato.update_position(basket.center)
        active_match.potato.update_velocity(Velocity(0.0, 0.0))
        active_match.tick(0.1, now=NOW)
        assert active_match.is_respawning is True

        active_match.tick(game_rules.respawn_delay_ms / 1000.0, now=NOW)

        assert active_match.is_respawning is False
        assert active_match.potato.position == geometry.arena.center
        assert active_match.potato.velocity.speed == pytest.approx(
            game_rules.potato_base_speed
        )

    def test_goal_before_timer(self, active_match: Match, game_rules) -> None:
        alice = active_match.players[0]
        geometry = active_match.geometry
        assert geometry is not None
        basket = geometry.basket_for(alice.id)
        assert basket is not None
        active_match.potato.update_position(basket.center)
        active_match.potato.update_velocity(Velocity(0.0, 0.0))
        active_match.elapsed_sec = game_rules.match_duration - 0.05

        events = active_match.tick(0.1, now=NOW)

        assert any(isinstance(event, GoalScored) for event in events)
        assert any(isinstance(event, MatchFinished) for event in events)
        assert active_match.score[alice.id] == 1
        assert active_match.state == MatchState.ENDED

    def test_finishes_by_timer_as_draw(self, active_match: Match, game_rules) -> None:
        active_match.elapsed_sec = game_rules.match_duration - 0.05

        events = active_match.tick(0.1, now=NOW)

        finished = next(event for event in events if isinstance(event, MatchFinished))
        assert finished.reason == FinishReason.TIMER
        assert finished.draw is True
        assert finished.winner_id is None
        assert active_match.state == MatchState.ENDED
        assert active_match.finish_reason == FinishReason.TIMER
        assert active_match.ended_at == NOW


class TestFinish:
    def test_timer_picks_fewer_conceded(self, active_match: Match) -> None:
        alice, bob = active_match.players
        active_match.score[alice.id] = 2
        active_match.score[bob.id] = 1

        event = active_match.finish_by_timer(now=NOW)

        assert event.reason == FinishReason.TIMER
        assert event.winner_id == bob.id
        assert event.loser_id == alice.id
        assert event.draw is False
        assert active_match.winner_id == bob.id

    def test_timeout_is_alias_for_timer_finish(self, active_match: Match) -> None:
        event = active_match.timeout(now=NOW)

        assert event.reason == FinishReason.TIMER

    def test_forfeit_gives_opponent_the_win(self, active_match: Match) -> None:
        alice, bob = active_match.players

        event = active_match.forfeit(alice.id, now=NOW)

        assert event.reason == FinishReason.FORFEIT
        assert event.winner_id == bob.id
        assert event.loser_id == alice.id
        assert active_match.state == MatchState.ENDED

    def test_forfeit_rejects_unknown_player(self, active_match: Match) -> None:
        with pytest.raises(InvalidRoomStateError):
            active_match.forfeit(PlayerId.generate(), now=NOW)

    def test_abort_is_idempotent(self, active_match: Match) -> None:
        event = active_match.abort(now=NOW)

        assert event is not None
        assert event.reason == FinishReason.ABORTED
        assert active_match.state == MatchState.ABORTED
        assert active_match.ended_at == NOW
        assert active_match.abort(now=NOW) is None

    def test_finish_uses_injected_now(self, active_match: Match) -> None:
        ended_at = NOW + dt.timedelta(seconds=90)

        active_match.finish_by_timer(now=ended_at)

        assert active_match.ended_at == ended_at

    def test_naive_now_is_rejected(self, active_match: Match) -> None:
        naive = dt.datetime(2026, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)

        with pytest.raises(ValueError, match="timezone-aware"):
            active_match.finish_by_timer(now=naive)


class TestGameState:
    def test_shape(self, active_match: Match, game_rules) -> None:
        state = active_match.to_game_state()

        assert set(state) == {"seq", "t", "players", "potato", "score", "remaining_sec"}
        assert len(state["players"]) == 2
        assert state["remaining_sec"] == game_rules.match_duration
        assert set(state["score"]) == {
            str(player.id) for player in active_match.players
        }
        assert {player["avatar_mode"] for player in state["players"]} == {
            AvatarMode.WEBCAM.value,
            AvatarMode.AVATAR.value,
        }
        assert set(state["potato"]) == {"x", "y", "vx", "vy"}
