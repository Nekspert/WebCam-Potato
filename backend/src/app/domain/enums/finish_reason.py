from enum import Enum

from app.domain.exceptions import InvalidFinishReasonError


class FinishReason(str, Enum):
    """Why a match ended (mapped to ``match_finished.reason``)."""

    TIMER = "timer"
    FORFEIT = "forfeit"
    ABORTED = "aborted"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def _missing_(cls, value: object) -> "FinishReason":
        raise InvalidFinishReasonError(
            message=f"Unknown finish reason: {value!r}",
            details={"allowed": [item.value for item in cls]},
        )
