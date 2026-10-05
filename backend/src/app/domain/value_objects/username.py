import re
from dataclasses import dataclass
from typing import final

from app.domain.exceptions import InvalidUsernameError


_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")


@final
@dataclass(frozen=True, slots=True)
class Username:
    """Value Object: username."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip()

        if not normalized:
            raise InvalidUsernameError(
                message="Username cannot be empty",
                details={"reason": "empty_after_strip"},
            )

        if len(normalized) < 3 or len(normalized) > 20:
            raise InvalidUsernameError(
                message="Username must be between 3 and 20 characters",
                details={"length": len(normalized), "min": 3, "max": 20},
            )

        if not _USERNAME_PATTERN.match(normalized):
            raise InvalidUsernameError(
                message="Username contains invalid characters",
                details={"allowed": "a-zA-Z0-9_-"},
            )

        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"Username({self.value!r})"
