from typing import Protocol

from app.domain.value_objects import PlayerId, Username


class TokenService(Protocol):
    def issue(self, *, player_id: PlayerId, username: Username) -> str: ...

    def decode(self, token: str) -> object: ...
