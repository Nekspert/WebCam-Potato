import pytest

from app.application.exceptions import TooManyRequestsError
from app.domain.exceptions import InvalidRoomStateError
from app.presentation.protocol import WsCloseCode
from app.presentation.v1.ws.errors import close_code_for, terminality
from app.presentation.v1.ws.schemas.frames import InboundFrameType

pytestmark = pytest.mark.unit


def test_same_exception_two_frames_two_verdicts() -> None:
    exc = InvalidRoomStateError()

    assert terminality(InboundFrameType.JOIN_ROOM, exc) is True
    assert terminality(InboundFrameType.CURSOR_MOVE, exc) is False


def test_close_code_for_none_means_keep_open() -> None:
    assert close_code_for(InboundFrameType.CURSOR_MOVE, InvalidRoomStateError()) is None


def test_unknown_domain_error_is_server_close() -> None:
    assert (
        close_code_for(InboundFrameType.CURSOR_MOVE, Exception())
        == WsCloseCode.SERVER_ERROR
    )


def test_rate_limit_is_terminal_and_maps_to_4429() -> None:
    exc = TooManyRequestsError()

    assert terminality(InboundFrameType.CURSOR_MOVE, exc) is True
    assert close_code_for(InboundFrameType.CURSOR_MOVE, exc) is WsCloseCode.RATE_LIMIT
