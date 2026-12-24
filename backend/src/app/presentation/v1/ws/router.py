"""WebSocket v1 endpoint (contract §2.1–§2.3): the socket's whole lifecycle.

``accept()`` comes FIRST: a failed upgrade shows the browser no reason, so
every rejection travels INSIDE the socket — an error frame, then close.
The endpoint is a translator (frames ⇄ application commands) and the single
owner of the terminality policy call-site; handlers translate, use cases
decide business, this file decides transport."""

import asyncio
import logging
from collections.abc import Callable

from fastapi import APIRouter
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.application.dto.commands import HandleDisconnectCommand
from app.application.exceptions import ApplicationError, UnauthenticatedError
from app.core.config import get_api_config
from app.domain.exceptions import DomainError, InvalidRoomCodeError
from app.domain.value_objects import RoomCode
from app.presentation.dependencies import ContainerDep
from app.presentation.protocol import ErrorCode, WsCloseCode

from .dependencies import token_from_query
from .errors import (
    close_code_for,
    send_error,
    send_error_and_close,
)
from .handlers import DISPATCH, WsContext
from .malformed import reject_malformed_frame
from .schemas.frames import (
    FrameValidationError,
    InboundFrameType,
    parse_frame,
)
from .supersede import close_superseded

logger = logging.getLogger(__name__)

_FIRST_FRAME_TYPES = frozenset({InboundFrameType.JOIN_ROOM, InboundFrameType.RECONNECT})


def build_v1_ws_router(make_handle: Callable[[WebSocket], object]) -> APIRouter:
    """``make_handle`` is the adapter seam: the composition root passes the
    realtime adapter's handle type; fake-backed tests get the
    passthrough default. Presentation never imports infrastructure."""

    router = APIRouter(prefix=get_api_config().v1.ws_prefix)

    @router.websocket("/{room_code}")
    async def ws_room(
        websocket: WebSocket, room_code: str, container: ContainerDep
    ) -> None:
        loop = asyncio.get_running_loop()
        await websocket.accept()

        token = token_from_query(websocket)
        try:
            claims = container.token_service.decode(token or "")
        except UnauthenticatedError:
            await send_error(
                websocket, ErrorCode.UNAUTHENTICATED, "Bad or missing token"
            )
            await websocket.close(int(WsCloseCode.UNAUTHENTICATED))
            return

        try:
            code = RoomCode(room_code)
        except InvalidRoomCodeError:
            await send_error(websocket, ErrorCode.ROOM_NOT_FOUND, "Room not found")
            await websocket.close(int(WsCloseCode.NOT_FOUND))
            return

        deadline = loop.time() + float(container.rules.join_room_timeout)
        handle: object | None = None

        try:
            while handle is None:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    await send_error(
                        websocket, ErrorCode.JOIN_TIMEOUT, "No join_room frame"
                    )
                    await websocket.close(int(WsCloseCode.JOIN_TIMEOUT))
                    return
                try:
                    raw = await asyncio.wait_for(
                        websocket.receive_text(), timeout=remaining
                    )
                except TimeoutError:
                    await send_error(
                        websocket, ErrorCode.JOIN_TIMEOUT, "No join_room frame"
                    )
                    await websocket.close(int(WsCloseCode.JOIN_TIMEOUT))
                    return
                except WebSocketDisconnect:
                    return

                try:
                    frame = parse_frame(raw)
                except FrameValidationError as exc:
                    if not await reject_malformed_frame(
                        container.rules,
                        container.rate_limiter,
                        websocket,
                        claims.player_id,
                        exc.message,
                        exc.details,
                    ):
                        return
                    continue

                if frame.type not in _FIRST_FRAME_TYPES:
                    if not await reject_malformed_frame(
                        container.rules,
                        container.rate_limiter,
                        websocket,
                        claims.player_id,
                        "First frame must be join_room or reconnect",
                    ):
                        return
                    continue

                candidate = make_handle(websocket)
                ctx = WsContext(
                    code=code, claims=claims, handle=candidate, container=container
                )

                try:
                    outcome = await DISPATCH[frame.type](ctx, frame.payload)
                except (DomainError, ApplicationError) as exc:
                    close = close_code_for(frame.type, exc)
                    if close is None:
                        await send_error(websocket, exc.code, exc.message, exc.details)
                        continue
                    await send_error_and_close(
                        websocket, exc.code, exc.message, exc.details, close=close
                    )
                    return

                handle = candidate
                await close_superseded(container, code, claims.player_id, outcome)

            while True:
                try:
                    raw = await websocket.receive_text()
                except WebSocketDisconnect:
                    return

                try:
                    frame = parse_frame(raw)
                except FrameValidationError as exc:
                    if not await reject_malformed_frame(
                        container.rules,
                        container.rate_limiter,
                        websocket,
                        claims.player_id,
                        exc.message,
                        exc.details,
                    ):
                        return
                    continue

                container.connections.touch(
                    code, claims.player_id, now=container.clock.now()
                )
                ctx = WsContext(
                    code=code, claims=claims, handle=handle, container=container
                )

                try:
                    outcome = await DISPATCH[frame.type](ctx, frame.payload)
                except (DomainError, ApplicationError) as exc:
                    close = close_code_for(frame.type, exc)
                    if close is None:
                        await send_error(websocket, exc.code, exc.message, exc.details)
                        continue
                    await send_error_and_close(
                        websocket, exc.code, exc.message, exc.details, close=close
                    )
                    return
                except Exception:
                    logger.exception("Unhandled error on ws frame %s", frame.type)
                    await send_error(
                        websocket, ErrorCode.SERVER_ERROR, "Internal server error"
                    )
                    await websocket.close(int(WsCloseCode.SERVER_ERROR))
                    return

                await close_superseded(container, code, claims.player_id, outcome)
                if outcome.close_normal:
                    await websocket.close(int(WsCloseCode.NORMAL))
                    return
        except Exception:
            logger.exception("Unhandled error on ws %s", code.value)
            try:
                await send_error(
                    websocket, ErrorCode.SERVER_ERROR, "Internal server error"
                )
                await websocket.close(int(WsCloseCode.SERVER_ERROR))
            except Exception:
                logger.exception("Failed to report 4500 on ws %s", code.value)
        finally:
            if handle is not None:
                try:
                    await container.handle_disconnect.execute(
                        HandleDisconnectCommand(
                            room_code=code.value,
                            player_id=claims.player_id.value,
                            reason="left",
                            connection=handle,
                        )
                    )
                except Exception:
                    logger.exception("Disconnect handling failed for ws %s", code.value)

    return router
