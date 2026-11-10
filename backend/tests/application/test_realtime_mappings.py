import datetime as dt

import pytest

from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RealtimeEventType
from app.application.dto.realtime.mappings import (
    game_started,
    game_state,
    goal_scored,
    match_finished,
    player_disconnected,
    player_joined,
    player_left,
    ready_changed,
    respawn,
    room_joined,
    webrtc_signal,
)
from app.core.config import GameRulesConfig
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode
from app.domain.events import GoalScored, Respawn
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, Position, Username

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


def _room_with_two_players() -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=dt.timedelta(minutes=6),
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


def _started_match() -> Match:
    match = Match.create_from_room(_room_with_two_players(), now=NOW)
    match.start(GameRulesConfig(rng_seed=20240101), now=NOW)
    return match


def _records(match: Match, *, wins: int, losses: int) -> dict[PlayerId, PlayerRecord]:
    return {
        player.id: PlayerRecord(
            player_id=player.id,
            username=player.username,
            wins=wins,
            losses=losses,
            matches_played=0,
            created_at=NOW,
        )
        for player in match.players
    }


def test_payload_has_exact_contract_key_set() -> None:
    match = _started_match()
    _alice, bob = match.player_ids
    match.score[bob] = 1
    match.finish_by_timer(now=NOW + dt.timedelta(seconds=90))

    event = match_finished(match, _records(match, wins=42, losses=7))

    assert event.type == RealtimeEventType.MATCH_FINISHED
    assert set(event.data.keys()) == {
        "match_id",
        "reason",
        "winner_id",
        "draw",
        "players",
    }
    assert set(event.data["players"][0].keys()) == {
        "player_id",
        "username",
        "score",
        "wins",
        "losses",
    }


def test_identifiers_are_strings_and_winner_id_is_none_on_draw() -> None:
    match = _started_match()
    match.finish_by_timer(now=NOW + dt.timedelta(seconds=90))

    event = match_finished(match, _records(match, wins=0, losses=0))

    data = event.data
    assert isinstance(data["match_id"], str)
    assert isinstance(data["players"][0]["player_id"], str)
    assert data["winner_id"] is None
    assert data["draw"] is True


def test_score_counts_conceded_goals_winner_has_fewer() -> None:
    match = _started_match()
    alice, bob = match.player_ids
    match.score[bob] = 3
    match.finish_by_timer(now=NOW + dt.timedelta(seconds=90))

    event = match_finished(match, _records(match, wins=0, losses=0))

    frames = {entry["player_id"]: entry for entry in event.data["players"]}
    assert frames[alice.value]["score"] == 0
    assert frames[bob.value]["score"] == 3
    assert event.data["winner_id"] == alice.value


def test_wins_losses_come_from_records_not_from_match() -> None:
    match = _started_match()
    alice, _bob = match.player_ids
    match.score[_bob] = 1
    match.finish_by_timer(now=NOW + dt.timedelta(seconds=90))

    event = match_finished(match, _records(match, wins=42, losses=7))

    frames = {entry["player_id"]: entry for entry in event.data["players"]}
    assert frames[alice.value]["wins"] == 42
    assert frames[alice.value]["losses"] == 7


def test_reason_is_the_actual_finish_reason() -> None:
    match = _started_match()
    leaver, _stayed = match.player_ids
    match.forfeit(leaving_player=leaver, now=NOW + dt.timedelta(seconds=30))

    event = match_finished(match, _records(match, wins=0, losses=0))

    assert event.data["reason"] == "forfeit"


def test_unfinished_match_is_rejected() -> None:
    match = _started_match()

    with pytest.raises(InvalidRoomStateError):
        match_finished(match, _records(match, wins=0, losses=0))


def test_game_started_payload_has_exact_contract_key_set() -> None:
    match = _started_match()

    event = game_started(match)

    assert event.type == RealtimeEventType.GAME_STARTED
    assert set(event.data.keys()) == {
        "match_id",
        "duration_sec",
        "tick_rate",
        "geometry",
    }


def test_game_started_geometry_matches_match_players() -> None:
    match = _started_match()

    geometry = game_started(match).data["geometry"]

    assert geometry["players"] == 2
    sector_ids = [sector["player_id"] for sector in geometry["sectors"]]
    assert sector_ids == [str(pid) for pid in match.player_ids]


def test_game_started_rejects_unstarted_match() -> None:
    match = Match.create_from_room(_room_with_two_players(), now=NOW)

    with pytest.raises(InvalidRoomStateError):
        game_started(match)


def test_ready_changed_payload_is_exact_contract_pair() -> None:
    alice = _room_with_two_players().players[0]

    event = ready_changed(alice.id, True)

    assert event.type == RealtimeEventType.READY_CHANGED
    assert set(event.data.keys()) == {"player_id", "ready"}
    assert event.data["player_id"] == alice.id.value
    assert event.data["ready"] is True


def test_game_state_payload_is_the_exact_contract_snapshot() -> None:
    match = _started_match()

    event = game_state(match)

    assert event.type == RealtimeEventType.GAME_STATE
    assert set(event.data.keys()) == {
        "seq",
        "t",
        "players",
        "potato",
        "score",
        "remaining_sec",
    }
    assert event.data == match.to_game_state()


def test_game_state_rejects_unstarted_match() -> None:
    match = Match.create_from_room(_room_with_two_players(), now=NOW)

    with pytest.raises(InvalidRoomStateError):
        game_state(match)


def test_goal_scored_payload_has_exact_contract_key_set() -> None:
    match = _started_match()
    alice, bob = match.player_ids

    event = goal_scored(
        GoalScored(scored_by=bob, conceded_by=alice, score={alice: 1, bob: 0})
    )

    assert event.type == RealtimeEventType.GOAL_SCORED
    assert set(event.data.keys()) == {
        "scored_by",
        "conceded_by",
        "score",
        "potato_owner_reset",
    }
    assert event.data["scored_by"] == bob.value
    assert event.data["conceded_by"] == alice.value
    assert set(event.data["score"].keys()) == {alice.value, bob.value}  # str keys
    assert event.data["potato_owner_reset"] is True


def test_respawn_payload_has_exact_contract_key_set() -> None:
    event = respawn(Respawn(potato=Position(0.5, 0.42), delay_ms=800))

    assert event.type == RealtimeEventType.RESPAWN
    assert set(event.data.keys()) == {"potato", "delay_ms"}
    assert event.data["potato"] == {"x": 0.5, "y": 0.42}
    assert event.data["delay_ms"] == 800


def test_player_left_payload_has_exact_contract_key_set() -> None:
    alice = _room_with_two_players().players[0]

    event = player_left(alice.id, "timeout")

    assert event.type == RealtimeEventType.PLAYER_LEFT
    assert set(event.data.keys()) == {"player_id", "reason"}
    assert event.data["player_id"] == alice.id.value
    assert event.data["reason"] == "timeout"


def test_player_disconnected_payload_has_exact_contract_key_set() -> None:
    alice = _room_with_two_players().players[0]

    event = player_disconnected(alice.id, "left", 10)

    assert event.type == RealtimeEventType.PLAYER_DISCONNECTED
    assert set(event.data.keys()) == {"player_id", "reason", "grace_sec"}
    assert event.data["player_id"] == alice.id.value
    assert event.data["reason"] == "left"
    assert event.data["grace_sec"] == 10


def test_room_joined_payload_has_exact_contract_key_set() -> None:
    room = _room_with_two_players()
    alice, bob = room.players

    event = room_joined(room, alice.id)

    assert event.type == RealtimeEventType.ROOM_JOINED
    assert set(event.data.keys()) == {
        "room_code",
        "self",
        "players",
        "status",
        "host_player_id",
    }
    assert event.data["room_code"] == room.code.value
    assert event.data["self"] == {
        "player_id": alice.id.value,
        "username": "alice",
        "avatar_mode": "webcam",
    }
    assert event.data["players"] == [
        {
            "player_id": alice.id.value,
            "username": "alice",
            "avatar_mode": "webcam",
        },
        {
            "player_id": bob.id.value,
            "username": "bob",
            "avatar_mode": "avatar",
        },
    ]
    assert event.data["status"] == "waiting"
    assert event.data["host_player_id"] == alice.id.value


def test_player_joined_payload_has_exact_contract_key_set() -> None:
    bob_member = _room_with_two_players().members[1]

    event = player_joined(bob_member)

    assert event.type == RealtimeEventType.PLAYER_JOINED
    assert event.data == {
        "player_id": bob_member.player.id.value,
        "username": "bob",
        "avatar_mode": "avatar",
    }


def test_webrtc_mapping_overwrites_sender_and_never_forwards_recipient() -> None:
    sender = PlayerId.generate()

    event = webrtc_signal(
        RealtimeEventType.WEBRTC_OFFER,
        sender,
        {"sdp": "offer", "from": "spoofed", "to": "another-player"},
    )

    assert event.type is RealtimeEventType.WEBRTC_OFFER
    assert event.data == {"from": sender.value, "sdp": "offer"}
