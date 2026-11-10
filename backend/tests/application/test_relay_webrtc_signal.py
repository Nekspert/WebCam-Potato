import datetime as dt

import pytest

from app.application.dto.commands import RelayWebRtcSignalCommand
from app.application.dto.realtime import RealtimeEventType
from app.application.exceptions import ForbiddenError, RoomNotFoundError
from app.application.use_cases import RelayWebRtcSignalUseCase
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode
from app.domain.exceptions import (
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidWebRtcSignalError,
    NotInRoomError,
    RoomClosedError,
)
from app.domain.value_objects import PlayerId, RoomCode, Username
from tests.application.fakes import FakeRealtimeGateway, FakeRoomRepository

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
CODE = RoomCode("A7K2")


def _room() -> Room:
    room = Room.create(
        Player(username=Username("alice")),
        avatar_mode=AvatarMode.WEBCAM,
        ttl=dt.timedelta(minutes=6),
        code=CODE,
        created_at=NOW,
    )
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    return room


def _command(
    sender: PlayerId,
    target: PlayerId,
    signal_type: str = "webrtc_offer",
    payload: dict | None = None,
) -> RelayWebRtcSignalCommand:
    return RelayWebRtcSignalCommand(
        room_code=CODE.value,
        player_id=sender.value,
        target_player_id=target.value,
        signal_type=signal_type,
        payload=payload if payload is not None else {"sdp": "v=0\r\n"},
    )


@pytest.mark.asyncio
async def test_offer_is_relayed_only_to_the_requested_peer(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room_repository.seed_room(room_repository.record_of(room))
    alice, bob = room.players

    await relay_webrtc_signal.execute(_command(alice.id, bob.id))

    assert room_repository.code_lookups == [CODE]
    assert realtime_gateway.broadcasts == []
    assert len(realtime_gateway.sent) == 1
    code, target, event = realtime_gateway.sent[0]
    assert code == CODE
    assert target == bob.id
    assert event.type is RealtimeEventType.WEBRTC_OFFER
    assert event.data == {"from": alice.id.value, "sdp": "v=0\r\n"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("signal_type", "payload", "expected_type", "expected_data"),
    [
        (
            "webrtc_answer",
            {"sdp": "answer"},
            RealtimeEventType.WEBRTC_ANSWER,
            {"from": "alice", "sdp": "answer"},
        ),
        (
            "ice_candidate",
            {"candidate": {"candidate": "candidate:1", "sdpMid": "0"}},
            RealtimeEventType.ICE_CANDIDATE,
            {
                "from": "alice",
                "candidate": {"candidate": "candidate:1", "sdpMid": "0"},
            },
        ),
    ],
)
async def test_each_signal_type_preserves_only_its_wire_payload(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
    signal_type: str,
    payload: dict,
    expected_type: RealtimeEventType,
    expected_data: dict,
) -> None:
    room = _room()
    room_repository.seed_room(room_repository.record_of(room))
    alice, bob = room.players
    expected_data["from"] = alice.id.value

    await relay_webrtc_signal.execute(
        _command(alice.id, bob.id, signal_type=signal_type, payload=payload)
    )

    assert realtime_gateway.sent[0][2].type is expected_type
    assert realtime_gateway.sent[0][2].data == expected_data


@pytest.mark.asyncio
async def test_waiting_room_signaling_is_allowed_for_room_members(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room_repository.seed_room(room_repository.record_of(room))
    alice, bob = room.players

    await relay_webrtc_signal.execute(_command(alice.id, bob.id))

    assert len(realtime_gateway.sent) == 1


@pytest.mark.asyncio
async def test_sender_not_in_room_gets_not_in_room_before_relay(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room_repository.seed_room(room_repository.record_of(room))
    stranger = PlayerId.generate()
    target = room.players[0].id

    with pytest.raises(NotInRoomError) as raised:
        await relay_webrtc_signal.execute(_command(stranger, target))

    assert raised.value.code == "NOT_IN_ROOM"
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_target_outside_room_is_forbidden_and_never_reached(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room_repository.seed_room(room_repository.record_of(room))
    alice = room.players[0].id
    stranger = PlayerId.generate()

    with pytest.raises(ForbiddenError) as raised:
        await relay_webrtc_signal.execute(_command(alice, stranger))

    assert raised.value.code == "FORBIDDEN"
    assert raised.value.details["target_player_id"] == stranger.value
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_sender_cannot_relay_to_themselves(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room_repository.seed_room(room_repository.record_of(room))
    alice = room.players[0].id

    with pytest.raises(ForbiddenError):
        await relay_webrtc_signal.execute(_command(alice, alice))

    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_missing_room_is_not_found(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    alice = PlayerId.generate()
    bob = PlayerId.generate()

    with pytest.raises(RoomNotFoundError):
        await relay_webrtc_signal.execute(_command(alice, bob))

    assert realtime_gateway.sent == []


@pytest.mark.asyncio
async def test_finished_room_rejects_signaling(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    realtime_gateway: FakeRealtimeGateway,
) -> None:
    room = _room()
    room.close()
    room_repository.seed_room(room_repository.record_of(room))
    alice, bob = room.players

    with pytest.raises(RoomClosedError) as raised:
        await relay_webrtc_signal.execute(_command(alice.id, bob.id))

    assert raised.value.code == "ROOM_CLOSED"
    assert realtime_gateway.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("signal_type", "payload"),
    [
        ("unknown", {"sdp": "x"}),
        ("webrtc_offer", {"candidate": {}}),
        ("webrtc_offer", {"sdp": "x", "extra": True}),
        ("webrtc_answer", {"sdp": 42}),
        ("ice_candidate", {"candidate": "not-an-object"}),
    ],
)
async def test_invalid_signal_payload_is_validation_error_before_room_io(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
    signal_type: str,
    payload: dict,
) -> None:
    alice = PlayerId.generate()
    bob = PlayerId.generate()

    with pytest.raises(InvalidWebRtcSignalError) as raised:
        await relay_webrtc_signal.execute(
            _command(alice, bob, signal_type=signal_type, payload=payload)
        )

    assert raised.value.code == "VALIDATION_ERROR"
    assert room_repository.code_lookups == []


@pytest.mark.asyncio
async def test_invalid_command_primitives_are_rejected_before_room_io(
    relay_webrtc_signal: RelayWebRtcSignalUseCase,
    room_repository: FakeRoomRepository,
) -> None:
    with pytest.raises(InvalidRoomCodeError):
        await relay_webrtc_signal.execute(
            RelayWebRtcSignalCommand(
                room_code="!!!!",
                player_id=PlayerId.generate().value,
                target_player_id=PlayerId.generate().value,
                signal_type="webrtc_offer",
                payload={"sdp": "x"},
            )
        )

    with pytest.raises(InvalidPlayerIdError):
        await relay_webrtc_signal.execute(
            RelayWebRtcSignalCommand(
                room_code=CODE.value,
                player_id="bad",
                target_player_id=PlayerId.generate().value,
                signal_type="webrtc_offer",
                payload={"sdp": "x"},
            )
        )

    assert room_repository.code_lookups == []
