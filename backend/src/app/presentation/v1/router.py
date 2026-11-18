"""v1 router aggregate: mounts both transports of this version.

The version prefix lives here and nowhere else; sibling packages read it from
``core.config`` (architecture doc §4.2, правило 3).
"""

from fastapi import APIRouter

from ...core.config import get_api_config
from .http.router import router as http_v1_router
from .ws.router import router as ws_v1_router


def build_v1_router() -> APIRouter:
    router = APIRouter(prefix=get_api_config().v1.prefix)
    router.include_router(http_v1_router)
    router.include_router(ws_v1_router)

    return router
