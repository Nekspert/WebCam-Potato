from enum import Enum


class FinishReason(str, Enum):
    """Why a match ended (mapped to ``match_finished.reason``)."""

    TIMER = "timer"
    FORFEIT = "forfeit"
    ABORTED = "aborted"

    def __str__(self) -> str:
        return self.value
