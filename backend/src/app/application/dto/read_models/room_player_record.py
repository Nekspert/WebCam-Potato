from dataclasses import dataclass

from app.domain.enums import AvatarMode
from app.domain.value_objects import PlayerId, Username


@dataclass(frozen=True, slots=True, kw_only=True)
class RoomPlayerRecord:
    player_id: PlayerId
    username: Username
    avatar_mode: AvatarMode
    ready: bool
