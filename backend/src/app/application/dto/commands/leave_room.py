from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaveRoomCommand:
    room_code: str
    player_id: str
