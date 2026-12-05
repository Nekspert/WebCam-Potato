from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class JoinRoomCommand:
    room_code: str
    player_id: str
    avatar_mode: str
    connection: object
