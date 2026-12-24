from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateGuestPlayerCommand:
    username: str
    client_ip: str
