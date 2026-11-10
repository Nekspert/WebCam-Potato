from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class StartMatchCommand:
    room_code: str
