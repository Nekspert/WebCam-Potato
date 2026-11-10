from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from app.domain.enums import AvatarMode

from .player_id import PlayerId
from .username import Username

if TYPE_CHECKING:
    from app.domain.entities import Player


@final
@dataclass(frozen=True, slots=True)
class MatchParticipant:
    """Immutable snapshot of a lobby member at match start.

    ``RoomMember`` owns the lobby decision. ``Match`` copies the display mode
    once because ``game_state`` is built from the match without reading the
    room, and a running match must not change when the lobby changes.
    """

    player: Player
    avatar_mode: AvatarMode = AvatarMode.WEBCAM

    def __post_init__(self) -> None:
        if isinstance(self.avatar_mode, str):
            object.__setattr__(self, "avatar_mode", AvatarMode(self.avatar_mode))

    @property
    def player_id(self) -> PlayerId:
        return self.player.id

    @property
    def username(self) -> Username:
        return self.player.username
