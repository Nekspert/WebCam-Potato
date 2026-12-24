from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HandlerOutcome:
    close_normal: bool = False
    superseded: object | None = None
