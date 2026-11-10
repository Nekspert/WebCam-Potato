from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishMatchCommand:
    room_code: str
    reason: str
    player_id: str | None = None
