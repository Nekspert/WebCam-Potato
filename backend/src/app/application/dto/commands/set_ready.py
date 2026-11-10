from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class SetReadyCommand:
    room_code: str
    player_id: str
    ready: bool
