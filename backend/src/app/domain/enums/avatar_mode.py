from enum import Enum


class AvatarMode(str, Enum):
    """Possible avatar modes."""

    WEBCAM = "webcam"
    AVATAR = "avatar"

    def __str__(self) -> str:
        return self.value
