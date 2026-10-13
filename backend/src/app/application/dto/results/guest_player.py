from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class GuestPlayerResult:
    player_id: str
    username: str
    token: str
    created_at: datetime
    is_new: bool
