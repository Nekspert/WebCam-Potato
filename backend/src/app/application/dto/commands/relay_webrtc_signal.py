from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True, kw_only=True)
class RelayWebRtcSignalCommand:
    """Validated transport-neutral WebRTC signal to relay to one peer."""

    room_code: str
    player_id: str
    target_player_id: str
    signal_type: str
    payload: dict[str, Any]
