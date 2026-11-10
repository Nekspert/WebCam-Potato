from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteRoomCommand:
    room_code: str
    player_id: str
