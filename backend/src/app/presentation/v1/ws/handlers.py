"""WS v1 frame handlers (contract §2.3, §2.4).

One thin entry point per inbound frame type: build the command, call exactly
one use case, report the outcome. No rules, no state, no persistence — and
no exception handling: the ENDPOINT owns the terminality policy (§0.3), so a
single ``except`` clause in a handler would fork that policy in two places."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.application.dto.commands import (
    JoinRoomCommand,
    LeaveRoomCommand,
    ProcessCursorMoveCommand,
    ReconnectCommand,
    RelayWebRtcSignalCommand,
    SetReadyCommand,
)

from .schemas.context import WsContext
from .schemas.frames import (
    CursorMovePayload,
    EmptyPayload,
    IceCandidatePayload,
    InboundFrameType,
    JoinRoomPayload,
    WebRtcSdpPayload,
)
from .schemas.outcome import HandlerOutcome

Handler = Callable[[WsContext, Any], Awaitable[HandlerOutcome]]


async def join_room(ctx: WsContext, payload: JoinRoomPayload) -> HandlerOutcome:
    """KC-J1/J2: the use case registers the socket after all checks and
    returns the handle it superseded — the first of two open windows."""

    superseded = await ctx.container.join_room.execute(
        JoinRoomCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            avatar_mode=payload.avatar_mode,
            connection=ctx.handle,
        )
    )
    return HandlerOutcome(superseded=superseded)


async def ready(ctx: WsContext, _payload: EmptyPayload) -> HandlerOutcome:
    await ctx.container.set_ready.execute(
        SetReadyCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            ready=True,
        )
    )
    return HandlerOutcome()


async def unready(ctx: WsContext, _payload: EmptyPayload) -> HandlerOutcome:
    await ctx.container.set_ready.execute(
        SetReadyCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            ready=False,
        )
    )
    return HandlerOutcome()


async def cursor_move(ctx: WsContext, payload: CursorMovePayload) -> HandlerOutcome:
    await ctx.container.process_cursor_move.execute(
        ProcessCursorMoveCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            x=payload.x,
            y=payload.y,
        )
    )
    return HandlerOutcome()


async def ping(ctx: WsContext, _payload: EmptyPayload) -> HandlerOutcome:
    # §2.3: The server does not respond with a 'pong'. The endpoint already
    # refreshes last_seen on every inbound frame before dispatch; heartbeat
    # timeouts are the background sweep's job (FR-13/R-09).
    return HandlerOutcome()


async def webrtc_offer(ctx: WsContext, payload: WebRtcSdpPayload) -> HandlerOutcome:
    await ctx.container.relay_webrtc_signal.execute(
        RelayWebRtcSignalCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            target_player_id=payload.to,
            signal_type="webrtc_offer",  # RealtimeEventType-names
            payload={"sdp": payload.sdp},
        )
    )
    return HandlerOutcome()


async def webrtc_answer(ctx: WsContext, payload: WebRtcSdpPayload) -> HandlerOutcome:
    await ctx.container.relay_webrtc_signal.execute(
        RelayWebRtcSignalCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            target_player_id=payload.to,
            signal_type="webrtc_answer",
            payload={"sdp": payload.sdp},
        )
    )
    return HandlerOutcome()


async def ice_candidate(ctx: WsContext, payload: IceCandidatePayload) -> HandlerOutcome:
    await ctx.container.relay_webrtc_signal.execute(
        RelayWebRtcSignalCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            target_player_id=payload.to,
            signal_type="ice_candidate",
            payload={"candidate": payload.candidate},
        )
    )
    return HandlerOutcome()


async def leave_room(ctx: WsContext, _payload: EmptyPayload) -> HandlerOutcome:
    # idempotent by contract (§2.3): second/stranger leave — silent no-op

    await ctx.container.leave_room.execute(
        LeaveRoomCommand(room_code=ctx.code.value, player_id=ctx.claims.player_id.value)
    )
    return HandlerOutcome(close_normal=True)


async def reconnect(ctx: WsContext, _payload: EmptyPayload) -> HandlerOutcome:
    superseded = await ctx.container.handle_reconnect.execute(
        ReconnectCommand(
            room_code=ctx.code.value,
            player_id=ctx.claims.player_id.value,
            connection=ctx.handle,
        )
    )
    return HandlerOutcome(superseded=superseded)


DISPATCH: dict[InboundFrameType, Handler] = {
    InboundFrameType.JOIN_ROOM: join_room,
    InboundFrameType.READY: ready,
    InboundFrameType.UNREADY: unready,
    InboundFrameType.CURSOR_MOVE: cursor_move,
    InboundFrameType.PING: ping,
    InboundFrameType.WEBRTC_OFFER: webrtc_offer,
    InboundFrameType.WEBRTC_ANSWER: webrtc_answer,
    InboundFrameType.ICE_CANDIDATE: ice_candidate,
    InboundFrameType.LEAVE_ROOM: leave_room,
    InboundFrameType.RECONNECT: reconnect,
}
