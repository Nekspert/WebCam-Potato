import re
import uuid
from dataclasses import dataclass
from typing import final

from app.domain.exceptions import InvalidMatchIdError

_MATCH_ID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


@final
@dataclass(frozen=True, slots=True)
class MatchId:
    """Value object: match_id (UUID v4)."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()

        if not _MATCH_ID_PATTERN.match(normalized):
            raise InvalidMatchIdError(message="MatchId must be a valid UUID string")

        object.__setattr__(self, "value", normalized)

    @classmethod
    def generate(cls) -> "MatchId":
        return cls(str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"MatchId({self.value!r})"
