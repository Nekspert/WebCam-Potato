import re
import secrets
from dataclasses import dataclass
from typing import final

from app.domain.exceptions import InvalidRoomCodeError

_ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_ROOM_CODE_PATTERN = re.compile(r"^[A-HJ-NP-Z2-9]{4}$")


@final
@dataclass(frozen=True, slots=True)
class RoomCode:
    """Value object: room_code (4 unambiguous symbols, contract §1.4)."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().upper()

        if not _ROOM_CODE_PATTERN.match(normalized):
            raise InvalidRoomCodeError(
                message="Room code must be 4 characters from A-Z and 2-9, excluding I and O",
                details={"alphabet": "A-HJ-NP-Z2-9"},
            )

        object.__setattr__(self, "value", normalized)

    @classmethod
    def generate(cls) -> "RoomCode":
        code = "".join(secrets.choice(_ROOM_CODE_ALPHABET) for _ in range(4))
        return cls(code)

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"RoomCode({self.value})"
