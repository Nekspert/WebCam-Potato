from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class RoomPlayerResult:
    player_id: str
    username: str
    ready: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RoomCreated:
    room_code: str
    host_player_id: str
    status: str
    max_players: int
    players: list[RoomPlayerResult]
    created_at: datetime
    expires_at: datetime
    share_url: str
