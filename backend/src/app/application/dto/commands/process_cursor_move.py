from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcessCursorMoveCommand:
    room_code: str
    player_id: str
    x: float
    y: float
