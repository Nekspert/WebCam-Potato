"""HTTP v1 router aggregate (contract §1).

Resource routers (``auth``, ``rooms``, ``leaderboard``, ``rtc``) mount here and
nowhere else; ``/v1`` belongs to ``v1/router.py``. A resource module missing
from this file is silently absent from the API (architecture doc §4.2).
"""

from fastapi import APIRouter

from app.presentation.v1.http.auth import build_v1_http_auth_router
from app.presentation.v1.http.leaderboard import build_v1_http_leaderboard_router
from app.presentation.v1.http.rooms import build_v1_http_room_router
from app.presentation.v1.http.rtc import build_v1_http_rtc_router


def build_v1_http_router() -> APIRouter:
    router = APIRouter()

    router.include_router(build_v1_http_auth_router())
    router.include_router(build_v1_http_leaderboard_router())
    router.include_router(build_v1_http_room_router())
    router.include_router(build_v1_http_rtc_router())

    return router
