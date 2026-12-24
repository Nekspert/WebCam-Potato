from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class HandleDisconnectCommand:
    room_code: str
    player_id: str
    reason: str
    connection: object
