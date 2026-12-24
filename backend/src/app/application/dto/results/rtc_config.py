from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class RtcIceServerResult:
    """Transport-neutral ICE server entry.

    ``credential_type`` maps to WebRTC's intentionally camel-cased
    ``credentialType`` only in presentation; application keeps Python DTOs
    consistent with the rest of the boundary.
    """

    urls: list[str]
    username: str | None = None
    credential: str | None = None
    credential_type: str | None = None
    ttl_sec: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RtcConfigResult:
    ice_servers: list[RtcIceServerResult]
