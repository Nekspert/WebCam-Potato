from enum import Enum


class Tag(str, Enum):
    SYSTEM = "system"
    AUTH = "auth"
    PLAYERS = "players"
    ROOMS = "rooms"
    LEADERBOARD = "leaderboard"
    RTC = "rtc"

    def __str__(self) -> str:
        return self.value


OPENAPI_TAGS = [
    {
        "name": Tag.SYSTEM.value,
        "description": "Liveness/readiness — process health, outside /api/v1.",
    },
    {
        "name": Tag.AUTH.value,
        "description": "Guest login and current player (§1.2–§1.3).",
    },
    {"name": Tag.PLAYERS.value, "description": "Current player profile (§1.3)."},
    {
        "name": Tag.ROOMS.value,
        "description": "Create / view / delete rooms (§1.4–§1.6).",
    },
    {"name": Tag.LEADERBOARD.value, "description": "TOP-100 by wins (§1.7)."},
    {"name": Tag.RTC.value, "description": "TURN/ICE configuration (§1.8)."},
]
