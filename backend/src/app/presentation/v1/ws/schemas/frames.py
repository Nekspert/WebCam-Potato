"""WS v1 frame schemas: the ``{"type", "data"}`` envelope and payloads (§2.2).

Shape here, rules in domain: an out-of-range cursor must arrive at
``InvalidCursorPositionError`` (non-terminal per §2.3), so the payload
deliberately carries no ``ge``/``le`` constraints — the domain owns the
range rule and the anti-cheat pipeline (architecture doc §4.2, правило 6).

Outbound frame types are NOT re-declared here: application's
``RealtimeEventType`` already emits the exact wire names, and a second
enum would be two sources of truth.
"""

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError


class InboundFrameType(str, Enum):
    JOIN_ROOM = "join_room"
    READY = "ready"
    UNREADY = "unready"
    CURSOR_MOVE = "cursor_move"
    PING = "ping"
    WEBRTC_OFFER = "webrtc_offer"
    WEBRTC_ANSWER = "webrtc_answer"
    ICE_CANDIDATE = "ice_candidate"
    LEAVE_ROOM = "leave_room"
    RECONNECT = "reconnect"

    def __str__(self) -> str:
        return self.value


class EmptyPayload(BaseModel):
    """``ready`` / ``unready`` / ``ping`` / ``leave_room`` / ``reconnect`` — строго ``{}``."""

    model_config = ConfigDict(extra="forbid")


class JoinRoomPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A pure payload-shape constraint, so a schema violation is correct here
    # (§2.3: fixable inside the 5-second window, non-terminal).
    avatar_mode: Literal["webcam", "avatar"]


class CursorMovePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float
    y: float


class WebRtcSdpPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: str
    sdp: str


class IceCandidatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: str
    candidate: dict[str, Any]


_PAYLOAD_ADAPTERS: dict[InboundFrameType, TypeAdapter[Any]] = {
    InboundFrameType.JOIN_ROOM: TypeAdapter(JoinRoomPayload),
    InboundFrameType.READY: TypeAdapter(EmptyPayload),
    InboundFrameType.UNREADY: TypeAdapter(EmptyPayload),
    InboundFrameType.CURSOR_MOVE: TypeAdapter(CursorMovePayload),
    InboundFrameType.PING: TypeAdapter(EmptyPayload),
    InboundFrameType.WEBRTC_OFFER: TypeAdapter(WebRtcSdpPayload),
    InboundFrameType.WEBRTC_ANSWER: TypeAdapter(WebRtcSdpPayload),
    InboundFrameType.ICE_CANDIDATE: TypeAdapter(IceCandidatePayload),
    InboundFrameType.LEAVE_ROOM: TypeAdapter(EmptyPayload),
    InboundFrameType.RECONNECT: TypeAdapter(EmptyPayload),
}


@dataclass(frozen=True, slots=True)
class ParsedFrame:
    type: InboundFrameType
    payload: Any


class FrameValidationError(Exception):
    """Malformed frame — non-terminal: the socket stays open (§2.3).

    Presentation-own error: the domain must never learn that a frame can
    be broken JSON. Carries the pieces the error frame echoes back.
    """

    def __init__(self, message: str, *, details: dict[str, Any]) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


def parse_frame(raw: str) -> ParsedFrame:
    """Raw text → typed frame; every failure is a :class:`FrameValidationError`.

    Two-stage on purpose: ``json → envelope → per-type adapter``. A single
    discriminated union would merge "unknown type" into a generic Pydantic
    error and lose the echoed ``type`` the abuse counter may want.
    """
    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FrameValidationError(
            "Frame is not valid JSON", details={"reason": "json"}
        ) from exc
    if not isinstance(envelope, dict) or set(envelope) != {"type", "data"}:
        raise FrameValidationError(
            "Envelope must be exactly {type, data}", details={"reason": "envelope"}
        )
    raw_type = envelope["type"]
    try:
        frame_type = InboundFrameType(raw_type)
    except ValueError:
        raise FrameValidationError(
            "Unknown frame type",
            details={"reason": "type", "type": raw_type},
        ) from None
    try:
        payload = _PAYLOAD_ADAPTERS[frame_type].validate_python(envelope["data"])
    except ValidationError:
        raise FrameValidationError(
            "Invalid payload",
            details={"reason": "payload", "type": frame_type.value},
        ) from None
    return ParsedFrame(type=frame_type, payload=payload)
