from dataclasses import dataclass
from enum import Enum
from typing import Any


class RealtimeEventType(str, Enum):
    """Event types for game-rules and use-cases."""

    ROOM_JOINED = "room_joined"
    PLAYER_JOINED = "player_joined"
    PLAYER_LEFT = "player_left"
    READY_CHANGED = "ready_changed"
    WEBRTC_OFFER = "webrtc_offer"
    WEBRTC_ANSWER = "webrtc_answer"
    ICE_CANDIDATE = "ice_candidate"
    GAME_STARTED = "game_started"
    GAME_STATE = "game_state"
    GOAL_SCORED = "goal_scored"
    RESPAWN = "respawn"
    MATCH_FINISHED = "match_finished"
    PLAYER_DISCONNECTED = "player_disconnected"
    MATCH_RESUMED = "match_resumed"
    ROOM_CLOSED = "room_closed"
    ERROR = "error"


@dataclass(frozen=True, slots=True, kw_only=True)
class RealtimeEvent:
    type: RealtimeEventType
    data: dict[str, Any]
