import re
import uuid
from dataclasses import dataclass
from typing import final

from app.domain.exceptions import InvalidPlayerIdError

_PLAYER_ID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


@final
@dataclass(frozen=True, slots=True)
class PlayerId:
    """Value object: player_id (UUID v4)."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()

        if not _PLAYER_ID_PATTERN.match(normalized):
            raise InvalidPlayerIdError(message="PlayerId must be a valid UUID string")

        object.__setattr__(self, "value", normalized)

    @classmethod
    def generate(cls) -> "PlayerId":
        return cls(str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"PlayerId({self.value!r})"
