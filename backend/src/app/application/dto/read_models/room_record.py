from dataclasses import dataclass
from datetime import datetime

from app.application.dto.read_models.room_player_record import RoomPlayerRecord
from app.domain.enums import RoomState
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class RoomRecord:
    code: RoomCode
    host_player_id: PlayerId
    status: RoomState
    max_players: int
    players: list[RoomPlayerRecord]
    created_at: datetime
    expires_at: datetime
