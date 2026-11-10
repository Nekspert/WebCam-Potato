from dataclasses import dataclass
from typing import Any

from app.application.dto.commands import RelayWebRtcSignalCommand
from app.application.dto.realtime import RealtimeEventType, mappings
from app.application.exceptions import ForbiddenError, RoomNotFoundError
from app.application.ports import RealtimeGateway, RoomRepository
from app.domain.enums import RoomState
from app.domain.exceptions import (
    InvalidWebRtcSignalError,
    NotInRoomError,
    RoomClosedError,
)
from app.domain.value_objects import PlayerId, RoomCode


@dataclass(frozen=True, slots=True, kw_only=True)
class RelayWebRtcSignalUseCase:
    """Relay WebRTC signaling only between members of one room (KC-W4).

    The use case performs the authorization boundary; the gateway only
    delivers to a key and must not be trusted to enforce room membership.
    ``player_id`` is the authenticated sender, while ``target_player_id`` is
    the requested peer. The target is never copied into the forwarded event.

    Lobby signaling is allowed so peers can negotiate video before the match
    starts. A finished room is closed for signaling; a missing room is a
    not-found error. No SDP or ICE candidate is persisted or logged.
    """

    _rooms: RoomRepository
    _realtime_gateway: RealtimeGateway

    async def execute(self, command: RelayWebRtcSignalCommand) -> None:
        code = RoomCode(command.room_code)
        sender_id = PlayerId(command.player_id)
        target_id = PlayerId(command.target_player_id)
        signal_type = self._parse_signal_type(command.signal_type)
        self._validate_payload(signal_type, command.payload)

        room = await self._rooms.find_by_code(code)
        if room is None:
            raise RoomNotFoundError(
                message="Room not found",
                details={"room_code": code.value},
            )
        members = {member.player_id for member in room.players}
        if sender_id not in members:
            raise NotInRoomError(
                message="Player is not a member of this room",
                details={"room_code": code.value, "player_id": sender_id.value},
            )
        if room.status is RoomState.FINISHED:
            raise RoomClosedError(
                message="Cannot relay signaling for a closed room",
                details={"room_code": code.value},
            )
        if target_id not in members or target_id == sender_id:
            raise ForbiddenError(
                message="Signaling target is not another member of this room",
                details={
                    "room_code": code.value,
                    "target_player_id": target_id.value,
                },
            )

        await self._realtime_gateway.send_to(
            code,
            target_id,
            mappings.webrtc_signal(signal_type, sender_id, command.payload),
        )

    @staticmethod
    def _parse_signal_type(raw: str) -> RealtimeEventType:
        try:
            signal_type = RealtimeEventType(raw)
        except ValueError:
            raise InvalidWebRtcSignalError(
                message="Unsupported WebRTC signal type",
                details={"signal_type": raw},
            ) from None

        if signal_type not in {
            RealtimeEventType.WEBRTC_OFFER,
            RealtimeEventType.WEBRTC_ANSWER,
            RealtimeEventType.ICE_CANDIDATE,
        }:
            raise InvalidWebRtcSignalError(
                message="Unsupported WebRTC signal type",
                details={"signal_type": raw},
            )
        return signal_type

    @staticmethod
    def _validate_payload(
        signal_type: RealtimeEventType, payload: dict[str, Any]
    ) -> None:
        if signal_type in {
            RealtimeEventType.WEBRTC_OFFER,
            RealtimeEventType.WEBRTC_ANSWER,
        }:
            if set(payload) != {"sdp"} or not isinstance(payload["sdp"], str):
                raise InvalidWebRtcSignalError(
                    message="WebRTC offer/answer payload must contain only sdp",
                    details={"required": "sdp"},
                )
            return

        if set(payload) != {"candidate"} or not isinstance(
            payload["candidate"], dict
        ):
            raise InvalidWebRtcSignalError(
                message="ICE payload must contain only candidate",
                details={"required": "candidate"},
            )
