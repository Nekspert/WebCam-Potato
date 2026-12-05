"""WS transport policy: which error ends the socket (contract §0.3, §2.3).

The root ``presentation/errors.py`` answers "which status/close-code for an
exception CLASS"; only here can the answer depend on the FRAME it happened
on — the root has no notion of a frame and stays version-agnostic."""

from fastapi.encoders import jsonable_encoder
from starlette.websockets import WebSocket

from app.application.exceptions import ApplicationError
from app.domain.exceptions import DomainError
from app.presentation.errors import ws_close_code_for
from app.presentation.protocol import ErrorCode, WsCloseCode
from app.presentation.v1.ws.schemas.frames import InboundFrameType

# §2.3: a bit of form — fixed within the window; the connection remains active
NON_TERMINAL_CODES: frozenset[str] = frozenset({ErrorCode.VALIDATION_ERROR.value})

# §2.3: cursor's samples after match_finished — expected noise, not a client bug
NON_TERMINAL_BY_FRAME: frozenset[tuple[InboundFrameType, str]] = frozenset(
    {
        (InboundFrameType.CURSOR_MOVE, ErrorCode.INVALID_ROOM_STATE.value),
    }
)

# §0.3: exceptions to the error-before-close rule
NO_ERROR_FRAME_CLOSES: frozenset[WsCloseCode] = frozenset(
    {
        WsCloseCode.NORMAL,  # 1000 — standard shutdown
        WsCloseCode.IDLE_TIMEOUT,  # 4001 — heartbeat-timeout
    }
)


def terminality(frame_type: InboundFrameType, exc: Exception) -> bool:
    code = getattr(exc, "code", None) or ErrorCode.SERVER_ERROR.value
    return (
        code not in NON_TERMINAL_CODES
        and (frame_type, code) not in NON_TERMINAL_BY_FRAME
    )


def close_code_for(frame_type: InboundFrameType, exc: Exception) -> WsCloseCode | None:
    """``None`` = send the error frame, keep the socket open."""
    if not terminality(frame_type, exc):
        return None
    if isinstance(exc, (DomainError, ApplicationError)):
        return WsCloseCode(ws_close_code_for(exc))
    return WsCloseCode.SERVER_ERROR


async def send_error(
    ws: WebSocket,
    code: ErrorCode | str,
    message: str,
    details: dict | None = None,
) -> None:
    await ws.send_json(
        {
            "type": "error",
            "data": {
                "code": str(code),
                "message": message,
                "details": jsonable_encoder(details or {}),
            },
        }
    )


async def send_error_and_close(
    ws: WebSocket,
    code: ErrorCode | str,
    message: str,
    details: dict | None = None,
    *,
    close: WsCloseCode,
) -> None:
    if close not in NO_ERROR_FRAME_CLOSES:
        await send_error(ws, code, message, details)
    await ws.close(int(close))
