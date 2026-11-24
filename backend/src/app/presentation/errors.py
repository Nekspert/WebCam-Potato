"""Transport mapping for domain/application errors (contract §0.2, §0.3).

Every REST failure leaves the API as ``{"error": {"code", "message",
"details"}}``. The only place that knows HTTP statuses and WS close codes:
lower layers raise errors without transport knowledge.

This module decides *status and close code only*. Whether a WS error is
terminal for the connection is a per-frame decision (contract §2.3:
``VALIDATION_ERROR`` never closes; ``INVALID_ROOM_STATE`` closes except for
``cursor_move``) and belongs to the WS transport, next to the frame
dispatch — a close-code table cannot express it alone.
"""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..application.dto.realtime import CloseReason
from ..application.exceptions import (
    AlreadyInRoomError,
    ApplicationError,
    ForbiddenError,
    JoinTimeoutError,
    NotFoundError,
    RoomNotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
    UnauthenticatedError,
)
from ..domain.exceptions import (
    DomainError,
    InvalidAvatarModeError,
    InvalidCursorPositionError,
    InvalidFinishReasonError,
    InvalidMatchIdError,
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidRoomStateError,
    InvalidUsernameError,
    InvalidWebRtcSignalError,
    NotInRoomError,
    RoomClosedError,
    RoomFullError,
    UsernameTakenError,
)
from .protocol import ErrorCode, WsCloseCode
from .schemas.error import ErrorBody, ErrorEnvelope

logger = logging.getLogger(__name__)

# ── HTTP status mapping (domain/application errors → HTTP) ──────────────────

ERROR_TO_HTTP_STATUS: dict[type[Exception], int] = {
    # Domain errors
    InvalidUsernameError: 422,
    InvalidRoomCodeError: 422,
    InvalidPlayerIdError: 422,
    InvalidMatchIdError: 422,
    InvalidFinishReasonError: 422,
    InvalidAvatarModeError: 422,
    InvalidCursorPositionError: 422,
    InvalidWebRtcSignalError: 422,
    UsernameTakenError: 409,
    RoomFullError: 409,
    RoomClosedError: 409,
    InvalidRoomStateError: 409,
    NotInRoomError: 403,

    # Application errors
    NotFoundError: 404,
    RoomNotFoundError: 404,
    AlreadyInRoomError: 409,
    TooManyRequestsError: 429,
    ForbiddenError: 403,
    UnauthenticatedError: 401,
    JoinTimeoutError: 408,
    ServiceUnavailableError: 503,
}

# ── WebSocket close code mapping (domain/application errors → WS) ────────────

ERROR_TO_WS_CLOSE_CODE: dict[type[Exception], int] = {
    UnauthenticatedError: WsCloseCode.UNAUTHENTICATED,
    ForbiddenError: WsCloseCode.FORBIDDEN,
    NotInRoomError: WsCloseCode.FORBIDDEN,
    NotFoundError: WsCloseCode.NOT_FOUND,
    RoomNotFoundError: WsCloseCode.NOT_FOUND,
    JoinTimeoutError: WsCloseCode.JOIN_TIMEOUT,
    RoomFullError: WsCloseCode.JOIN_CONFLICT,
    RoomClosedError: WsCloseCode.JOIN_CONFLICT,
    InvalidRoomStateError: WsCloseCode.JOIN_CONFLICT,
    UsernameTakenError: WsCloseCode.JOIN_CONFLICT,
    AlreadyInRoomError: WsCloseCode.JOIN_CONFLICT,
    TooManyRequestsError: WsCloseCode.RATE_LIMIT,
}

# ── Starlette HTTPException → machine code (everything else) ────────────────

STATUS_TO_CODE: dict[int, ErrorCode] = {
    400: ErrorCode.VALIDATION_ERROR,
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    422: ErrorCode.VALIDATION_ERROR,
    429: ErrorCode.TOO_MANY_REQUESTS,
    500: ErrorCode.SERVER_ERROR,
    503: ErrorCode.SERVICE_UNAVAILABLE,
}


WS_CLOSE_CODE_FOR_REASON: dict[CloseReason, WsCloseCode] = {
    CloseReason.NORMAL: WsCloseCode.NORMAL,
    CloseReason.IDLE: WsCloseCode.IDLE_TIMEOUT,
    CloseReason.AUTH: WsCloseCode.UNAUTHENTICATED,
    CloseReason.FORBIDDEN: WsCloseCode.FORBIDDEN,
    CloseReason.NOT_FOUND: WsCloseCode.NOT_FOUND,
    CloseReason.JOIN_TIMEOUT: WsCloseCode.JOIN_TIMEOUT,
    CloseReason.JOIN_CONFLICT: WsCloseCode.JOIN_CONFLICT,
    CloseReason.RATE_LIMIT: WsCloseCode.RATE_LIMIT,
    CloseReason.SERVER_ERROR: WsCloseCode.SERVER_ERROR,
}


def _mro_lookup(mapping: Mapping[type[Exception], int], exc: Exception) -> int | None:
    """Resolve by MRO, not by exact type: subclasses inherit transport meaning."""

    for exc_type in type(exc).__mro__:
        value = mapping.get(exc_type)
        if value is not None:
            return value
    return None


def http_status_for(exc: Exception) -> int | None:
    """HTTP status for a domain/application error, or ``None`` if unmapped."""

    return _mro_lookup(ERROR_TO_HTTP_STATUS, exc)


def ws_close_code_for(exc: Exception) -> int:
    """WS close code for an error; unknown server failures are ``4500``.

    Only meaningful for errors the caller has already decided are terminal:
    non-terminal frames (``VALIDATION_ERROR``, ``INVALID_ROOM_STATE`` on
    ``cursor_move``) must not be closed at all and never reach this helper.
    """

    return _mro_lookup(ERROR_TO_WS_CLOSE_CODE, exc) or WsCloseCode.SERVER_ERROR


def error_envelope(
    code: str, message: str, details: dict[str, Any] | None = None
) -> ErrorEnvelope:
    return ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            details=jsonable_encoder(details or {}),
        )
    )


def _json_error(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=error_envelope(code, message, details).model_dump(),
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(_: Request, exc: DomainError) -> JSONResponse:
        status = http_status_for(exc)
        if status is None:
            logger.error("Unmapped domain error", exc_info=exc)
            return _json_error(500, ErrorCode.SERVER_ERROR, "Internal server error")
        return _json_error(status, exc.code, exc.message, exc.details)

    @app.exception_handler(ApplicationError)
    async def _application_error(_: Request, exc: ApplicationError) -> JSONResponse:
        status = http_status_for(exc)
        if status is None:
            logger.error("Unmapped application error", exc_info=exc)
            return _json_error(500, ErrorCode.SERVER_ERROR, "Internal server error")

        headers: dict[str, str] = {}
        if isinstance(exc, TooManyRequestsError):
            retry_after = exc.details.get("retry_after_sec")
            if retry_after is not None:
                headers["Retry-After"] = str(retry_after)
        return _json_error(status, exc.code, exc.message, exc.details, headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _json_error(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Request validation failed",
            {"errors": exc.errors()},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        # A bare 409 means the handler lost the domain error; substituting a
        # domain code here would hide a server defect (§0.2 rule 3).
        if exc.status_code == 409:
            logger.error("HTTP 409 without a domain error: %s", exc.detail)
            return _json_error(500, ErrorCode.SERVER_ERROR, "Internal server error")

        code = STATUS_TO_CODE.get(exc.status_code)
        if code is None:
            code = (
                ErrorCode.SERVER_ERROR
                if exc.status_code >= 500
                else ErrorCode.VALIDATION_ERROR
            )
        return _json_error(exc.status_code, code, str(exc.detail), headers=exc.headers)

    @app.exception_handler(Exception)
    async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return _json_error(500, ErrorCode.SERVER_ERROR, "Internal server error")
