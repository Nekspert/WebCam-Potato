from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """Port: getting of current time."""

    def now(self) -> datetime: ...
