import re
import secrets
import string
from dataclasses import dataclass
from typing import final


_ROOM_CODE_PATTERN = re.compile(r"^[A-Z0-9]{4}$")


@final
@dataclass(frozen=True, slots=True)
class RoomCode:
    """Value object: room_code (4 symbols A-Z0-9)."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().upper()

        if not _ROOM_CODE_PATTERN.match(normalized):
            raise ValueError("RoomCode must be 4 uppercase alphanumeric chars")

        object.__setattr__(self, "value", normalized)

    @classmethod
    def generate(cls) -> "RoomCode":
        alphabet = string.ascii_uppercase + string.digits
        code = "".join(secrets.choice(alphabet) for _ in range(4))
        return cls(code)

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"RoomCode({self.value})"
