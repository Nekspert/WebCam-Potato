import pytest

from app.presentation.v1.ws.schemas.frames import (
    FrameValidationError,
    InboundFrameType,
    parse_frame,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("not json", {"reason": "json"}),
        ("[]", {"reason": "envelope"}),
        ('{"type":"ping"}', {"reason": "envelope"}),
        ('{"type":"ping","data":{},"x":1}', {"reason": "envelope"}),
    ],
)
def test_malformed_envelope_reports_the_exact_reason(raw: str, expected: dict) -> None:
    with pytest.raises(FrameValidationError) as raised:
        parse_frame(raw)

    assert raised.value.details == expected


def test_unknown_type_echoes_the_type() -> None:
    with pytest.raises(FrameValidationError) as raised:
        parse_frame('{"type":"quest_updated","data":{}}')

    assert raised.value.details == {"reason": "type", "type": "quest_updated"}


def test_bad_avatar_mode_is_payload_error() -> None:
    with pytest.raises(FrameValidationError) as raised:
        parse_frame('{"type":"join_room","data":{"avatar_mode":"vr"}}')

    assert raised.value.details == {"reason": "payload", "type": "join_room"}


def test_cursor_coordinates_have_no_schema_range() -> None:
    """range — domain rule: the parser must skip it; Match — reject it"""

    frame = parse_frame('{"type":"cursor_move","data":{"x":1.2,"y":-0.5}}')

    assert frame.type is InboundFrameType.CURSOR_MOVE and frame.payload.x == 1.2


def test_extra_payload_keys_are_rejected_as_payload_errors() -> None:
    with pytest.raises(FrameValidationError) as raised:
        parse_frame('{"type":"ping","data":{"count":1}}')

    assert raised.value.details == {"reason": "payload", "type": "ping"}
