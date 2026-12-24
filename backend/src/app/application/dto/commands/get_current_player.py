from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class GetCurrentPlayerQuery:
    player_id: str
