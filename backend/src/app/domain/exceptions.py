from typing import Any


class DomainError(Exception):
    """Base exception for domain business-rule violations."""

    code: str = "DOMAIN_ERROR"

    def __init__(
        self, message: str | None = None, details: dict[str, Any] | None = None
    ) -> None:
        self.message = message or self.__class__.__name__

        super().__init__(self.message)

        self.details = details or {}


class InvalidUsernameError(DomainError):
    """Username is empty, too long/short, or contains invalid characters."""

    code = "USERNAME_INVALID"


class InvalidRoomCodeError(DomainError):
    """Room code is not a 4-character code from the unambiguous alphabet."""

    code = "VALIDATION_ERROR"


class InvalidPlayerIdError(DomainError):
    """player_id is not a valid UUID string."""

    code = "VALIDATION_ERROR"


class InvalidMatchIdError(DomainError):
    """match_id is not a valid UUID string."""

    code = "VALIDATION_ERROR"


class InvalidFinishReasonError(DomainError):
    """Finish reason is not one of ``timer``/``forfeit``/``aborted``."""

    code = "VALIDATION_ERROR"


class InvalidAvatarModeError(DomainError):
    """Avatar mode is not one of ``webcam``/``avatar``."""

    code = "VALIDATION_ERROR"


class InvalidCursorPositionError(DomainError):
    """Cursor coordinates ``x``/``y`` are outside the normalized ``[0, 1]`` range."""

    code = "VALIDATION_ERROR"


class InvalidWebRtcSignalError(DomainError):
    """A WebRTC signaling frame has an unsupported type or payload shape."""

    code = "VALIDATION_ERROR"


class UsernameTakenError(DomainError):
    """Username is already taken by another player."""

    code = "USERNAME_TAKEN"


class RoomFullError(DomainError):
    """Room already has the maximum number of players."""

    code = "ROOM_FULL"


class RoomClosedError(DomainError):
    """Room is already in a match or has been closed."""

    code = "ROOM_CLOSED"


class NotInRoomError(DomainError):
    """Player is not a member of the room."""

    code = "NOT_IN_ROOM"


class InvalidRoomStateError(DomainError):
    """Room is in a state does not allow the requested operation."""

    code = "INVALID_ROOM_STATE"
