import unicodedata
from dataclasses import dataclass
from typing import final

from app.domain.exceptions import InvalidUsernameError


@final
@dataclass(frozen=True, slots=True)
class Username:
    """Value Object: username (contract §1.2)."""

    value: str

    def __post_init__(self) -> None:
        normalized = unicodedata.normalize("NFC", self.value.strip())

        if not normalized:
            raise InvalidUsernameError(
                message="Username cannot be empty",
                details={"reason": "empty_after_strip"},
            )

        if len(normalized) < 2 or len(normalized) > 20:
            raise InvalidUsernameError(
                message="Username must be between 2 and 20 characters",
                details={"length": len(normalized), "min": 2, "max": 20},
            )

        if not all(char.isalnum() or char in "_-" for char in normalized):
            raise InvalidUsernameError(
                message="Username contains invalid characters",
                details={"allowed": "unicode_letters_digits_-"},
            )

        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"Username({self.value!r})"
