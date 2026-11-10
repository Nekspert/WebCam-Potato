from collections.abc import Mapping, Sequence

from app.application.dto.read_models import PlayerRecord
from app.application.dto.read_models.room_player_record import RoomPlayerRecord
from app.application.dto.realtime import RealtimeEvent, RealtimeEventType
from app.domain.entities import Match, Room
from app.domain.events import GoalScored, Respawn
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId, RoomMember


def _room_member_payload(member: RoomMember) -> dict[str, str]:
    return {
        "player_id": member.player.id.value,
        "username": member.player.username.value,
        "avatar_mode": member.avatar_mode.value,
    }


def room_joined(room: Room, player_id: PlayerId) -> RealtimeEvent:
    """Serialize ``room_joined`` (§2.4): the joiner's own view of the lobby."""

    member = next((m for m in room.members if m.player.id == player_id), None)
    if member is None:
        raise InvalidRoomStateError(
            message="Cannot map room_joined for a player who is not in the room",
            details={"room_code": room.code.value, "player_id": player_id.value},
        )

    return RealtimeEvent(
        type=RealtimeEventType.ROOM_JOINED,
        data={
            "room_code": room.code.value,
            "self": _room_member_payload(member),
            "players": [_room_member_payload(m) for m in room.members],
            "status": room.state.value,
            "host_player_id": room.host_player_id.value,
        },
    )


def player_joined(member: RoomMember) -> RealtimeEvent:
    """Serialize ``player_joined`` (§2.4, KC-J1) for every member."""

    return RealtimeEvent(
        type=RealtimeEventType.PLAYER_JOINED,
        data=_room_member_payload(member),
    )


def webrtc_signal(
    signal_type: RealtimeEventType,
    sender_id: PlayerId,
    payload: Mapping[str, object],
) -> RealtimeEvent:
    """Serialize one validated signaling message without trusting wire ids.

    ``from`` is always derived from the authenticated sender. The recipient
    is a gateway address, not part of the forwarded event, so a client can
    never spoof either endpoint in the peer's frame.
    """

    if signal_type in {
        RealtimeEventType.WEBRTC_OFFER,
        RealtimeEventType.WEBRTC_ANSWER,
    }:
        data = {"from": sender_id.value, "sdp": payload["sdp"]}
    else:
        data = {"from": sender_id.value, "candidate": payload["candidate"]}

    return RealtimeEvent(type=signal_type, data=data)


def ready_changed(player_id: PlayerId, ready: bool) -> RealtimeEvent:
    """Serialize ``ready_changed`` (§2.4)."""

    return RealtimeEvent(
        type=RealtimeEventType.READY_CHANGED,
        data={"player_id": player_id.value, "ready": ready},
    )


def player_left(player_id: PlayerId, reason: str) -> RealtimeEvent:
    """Serialize ``player_left`` (§2.4): a member removed from a waiting room."""

    return RealtimeEvent(
        type=RealtimeEventType.PLAYER_LEFT,
        data={"player_id": player_id.value, "reason": reason},
    )


def match_resumed(players: Sequence[RoomPlayerRecord]) -> RealtimeEvent:
    """Serialize ``match_resumed`` (§2.4, FR-19): the roster after a return."""

    return RealtimeEvent(
        type=RealtimeEventType.MATCH_RESUMED,
        data={
            "players": [
                {
                    "player_id": player.player_id.value,
                    "username": player.username.value,
                    "avatar_mode": player.avatar_mode.value,
                }
                for player in players
            ],
        },
    )


def player_disconnected(
    player_id: PlayerId, reason: str, grace_sec: int
) -> RealtimeEvent:
    """Serialize ``player_disconnected`` (§2.4, FR-13): grace window starts."""

    return RealtimeEvent(
        type=RealtimeEventType.PLAYER_DISCONNECTED,
        data={
            "player_id": player_id.value,
            "reason": reason,
            "grace_sec": grace_sec,
        },
    )


def game_started(match: Match) -> RealtimeEvent:
    """Serialize ``game_started`` (§2.5): match metadata + authoritative layout."""

    if match.rules is None or match.geometry is None:
        raise InvalidRoomStateError(
            message="Cannot map game_started for an unstarted match",
            details={"match_id": match.match_id.value},
        )

    return RealtimeEvent(
        type=RealtimeEventType.GAME_STARTED,
        data={
            "match_id": match.match_id.value,
            "duration_sec": match.rules.match_duration,
            "tick_rate": match.rules.tick_rate,
            "geometry": match.geometry.to_dict(),
        },
    )


def game_state(match: Match) -> RealtimeEvent:
    """Serialize ``game_state`` (§2.6) from the domain snapshot."""

    if match.rules is None:
        raise InvalidRoomStateError(
            message="Cannot map game_state for an unstarted match",
            details={"match_id": match.match_id.value},
        )

    return RealtimeEvent(
        type=RealtimeEventType.GAME_STATE,
        data=match.to_game_state(),
    )


def goal_scored(event: GoalScored) -> RealtimeEvent:
    """Serialize ``goal_scored`` (§2.4): ``score`` is conceded goals."""

    return RealtimeEvent(
        type=RealtimeEventType.GOAL_SCORED,
        data={
            "scored_by": event.scored_by.value,
            "conceded_by": event.conceded_by.value,
            "score": {str(pid): value for pid, value in event.score.items()},
            "potato_owner_reset": event.potato_owner_reset,
        },
    )


def respawn(event: Respawn) -> RealtimeEvent:
    """Serialize ``respawn`` (§2.4)."""

    return RealtimeEvent(
        type=RealtimeEventType.RESPAWN,
        data={
            "potato": {"x": event.potato.x, "y": event.potato.y},
            "delay_ms": event.delay_ms,
        },
    )


def match_finished(
    match: Match, records: Mapping[PlayerId, PlayerRecord]
) -> RealtimeEvent:
    if match.finish_reason is None:
        raise InvalidRoomStateError(
            message="Cannot map match_finished for an unfinished match",
            details={"match_id": match.match_id.value},
        )

    return RealtimeEvent(
        type=RealtimeEventType.MATCH_FINISHED,
        data={
            "match_id": match.match_id.value,
            "reason": match.finish_reason.value,
            "winner_id": match.winner_id.value if match.winner_id else None,
            "draw": match.draw,
            "players": [
                {
                    "player_id": participant.player_id.value,
                    "username": participant.username.value,
                    "score": match.score[participant.player_id],
                    "wins": records[participant.player_id].wins,
                    "losses": records[participant.player_id].losses,
                }
                for participant in match.participants
            ],
        },
    )
