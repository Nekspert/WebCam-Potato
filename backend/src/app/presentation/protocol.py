"""Wire literals presentation owns (contract §0.3).

``ErrorCode`` is the closed list of machine codes the API promises to
clients; ``WsCloseCode`` is the closed list of close-code numbers. The
exception→code *mapping* lives in ``presentation/errors.py``; these enums
are its value types, so a literal that left the contract fails here at
lookup (or in the mapping tests), not in a browser. Event names are not
here on purpose: application's ``RealtimeEventType`` already emits the
exact wire values, and a second list would be two sources of truth.
"""

from enum import Enum, IntEnum


class ErrorCode(str, Enum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    ROOM_NOT_FOUND = "ROOM_NOT_FOUND"
    ROOM_FULL = "ROOM_FULL"
    ROOM_CLOSED = "ROOM_CLOSED"
    ALREADY_IN_ROOM = "ALREADY_IN_ROOM"
    INVALID_ROOM_STATE = "INVALID_ROOM_STATE"
    NOT_IN_ROOM = "NOT_IN_ROOM"
    JOIN_TIMEOUT = "JOIN_TIMEOUT"
    TOO_MANY_REQUESTS = "TOO_MANY_REQUESTS"
    SERVER_ERROR = "SERVER_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    USERNAME_INVALID = "USERNAME_INVALID"
    USERNAME_TAKEN = "USERNAME_TAKEN"

    def __str__(self) -> str:
        return self.value


class WsCloseCode(IntEnum):
    NORMAL = 1000
    IDLE_TIMEOUT = 4001
    UNAUTHENTICATED = 4401
    FORBIDDEN = 4403
    NOT_FOUND = 4404
    JOIN_TIMEOUT = 4408
    JOIN_CONFLICT = (
        4409  # full / closed / invalid state / username taken / already in room
    )
    RATE_LIMIT = 4429
    SERVER_ERROR = 4500

    def __str__(self) -> str:
        return str(self.value)
