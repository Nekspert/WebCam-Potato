"""The enums are the gate: every mapped literal must be a contract member.

These tests are the payoff of ``presentation/protocol.py``: a new exception
whose ``code`` drifted from ``docs/api-contract.md`` §0.3 fails here at
lookup, instead of silently reaching a browser with an unknown string.
"""

import pytest

from app.application.dto.realtime import CloseReason
from app.presentation.errors import (
    ERROR_TO_HTTP_STATUS,
    ERROR_TO_WS_CLOSE_CODE,
    WS_CLOSE_CODE_FOR_REASON,
)
from app.presentation.protocol import ErrorCode, WsCloseCode

pytestmark = pytest.mark.unit


def _contract_codes() -> set[str]:
    return {member.value for member in ErrorCode}


def test_every_close_reason_has_a_close_code() -> None:
    assert set(WS_CLOSE_CODE_FOR_REASON) == set(CloseReason)


def test_close_code_table_only_uses_contract_close_codes() -> None:
    contract = {int(member) for member in WsCloseCode}
    for code in WS_CLOSE_CODE_FOR_REASON.values():
        assert int(code) in contract


def test_every_ws_mapped_error_carries_a_contract_code() -> None:
    for exc_type in ERROR_TO_WS_CLOSE_CODE:
        code = exc_type().code
        assert code in _contract_codes(), f"{exc_type.__name__} drifted: {code!r}"


def test_every_http_mapped_error_carries_a_contract_code() -> None:
    for exc_type in ERROR_TO_HTTP_STATUS:
        code = exc_type().code
        assert code in _contract_codes(), f"{exc_type.__name__} drifted: {code!r}"
