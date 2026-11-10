from dataclasses import dataclass
from datetime import datetime

from .room_player import RoomPlayerResult


@dataclass(frozen=True, slots=True, kw_only=True)
class RoomDetailsResult:
    room_code: str
    host_player_id: str
    status: str
    max_players: int
    players: list[RoomPlayerResult]
    created_at: datetime
    expires_at: datetime
