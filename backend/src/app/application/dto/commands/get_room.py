from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class GetRoomQuery:
    room_code: str
    client_ip: str
    player_id: str | None = None
