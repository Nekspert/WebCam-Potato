from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateRoomCommand:
    player_id: str
    avatar_mode: str
