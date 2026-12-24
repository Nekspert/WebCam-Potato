"""v1 router aggregate: mounts both transports of this version.

The version prefix lives here and nowhere else; sibling packages read it from
``core.config`` (architecture doc §4.2, правило 3).
"""

from collections.abc import Callable

from fastapi import APIRouter
from starlette.websockets import WebSocket

from app.core.config import get_api_config
from app.presentation.v1.http.router import build_v1_http_router
from app.presentation.v1.ws.router import build_v1_ws_router


def build_v1_router(make_handle: Callable[[WebSocket], object]) -> APIRouter:
    router = APIRouter(prefix=get_api_config().v1.prefix)
    router.include_router(build_v1_http_router())
    router.include_router(build_v1_ws_router(make_handle))

    return router
