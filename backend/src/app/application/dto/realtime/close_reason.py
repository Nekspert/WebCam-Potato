from enum import Enum


class RoomCloseReason(str, Enum):
    """Reasons for closing a room."""

    HOST_DELETED = "host_deleted"
    TIMEOUT = "timeout"
    SERVER = "server"


class CloseReason(str, Enum):
    """Reasons for app game-rules and use-cases."""

    NORMAL = "normal"
    IDLE = "idle"
    AUTH = "auth"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    JOIN_TIMEOUT = "join_timeout"
    JOIN_CONFLICT = "join_conflict"
    RATE_LIMIT = "rate_limit"
    SERVER_ERROR = "server_error"
