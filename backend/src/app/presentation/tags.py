from enum import Enum


class Tag(str, Enum):
    SYSTEM = "system"

    def __str__(self) -> str:
        return self.value
