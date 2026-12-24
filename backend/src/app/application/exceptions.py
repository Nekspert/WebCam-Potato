from typing import Any


class ApplicationError(Exception):
    """Base exception for application-level errors."""

    code: str = "APPLICATION_ERROR"

    def __init__(
        self, message: str | None = None, details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message or self.__class__.__name__)
        self.message = message or self.__class__.__name__
        self.details = details or {}


class NotFoundError(ApplicationError):
    """Requested entity does not exist."""

    code = "NOT_FOUND"


class RoomNotFoundError(NotFoundError):
    """Room with the given code does not exist."""

    code = "ROOM_NOT_FOUND"


class AlreadyInRoomError(ApplicationError):
    """Player is already in another active room."""

    code = "ALREADY_IN_ROOM"


class RoomCodeConflictError(ApplicationError):
    """Storage rejected a room code because it is already taken."""

    code = "ROOM_CODE_CONFLICT"


class ActiveRoomConflictError(ApplicationError):
    """Storage rejected a room because its host already has an active room."""

    code = "ACTIVE_ROOM_CONFLICT"


class TooManyRequestsError(ApplicationError):
    """Rate limit exceeded."""

    code = "TOO_MANY_REQUESTS"


class ForbiddenError(ApplicationError):
    """Player does not have the right to perform this action."""

    code = "FORBIDDEN"


class UnauthenticatedError(ApplicationError):
    """Authentication required (missing/invalid/expired token)."""

    code = "UNAUTHENTICATED"


class JoinTimeoutError(ApplicationError):
    """Client did not send join_room within the allowed time."""

    code = "JOIN_TIMEOUT"


class ServiceUnavailableError(ApplicationError):
    """A required dependency (database, cache, TURN) is unavailable.

    Infrastructure adapters raise this after translating their own driver
    errors, so presentation maps a transport-neutral condition to 503
    instead of recognizing driver exception types.
    """

    code = "SERVICE_UNAVAILABLE"
