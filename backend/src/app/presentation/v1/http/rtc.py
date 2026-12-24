"""HTTP v1 — TURN/ICE configuration (contract §1.8).

``GET /rtc/config``: authenticated, stateless, short-lived ICE credentials.
The only camelCase field in the contract (``credentialType``) is the
browser's ``RTCIceServer`` key; ``response_model_exclude_none=True`` keeps
STUN entries as ``{"urls": [...]}`` exactly like the contract example.
"""

from fastapi import APIRouter

from app.presentation.dependencies import ContainerDep
from app.presentation.schemas.error import ErrorEnvelope
from app.presentation.tags import Tag
from app.presentation.v1.http.dependencies import BearerDep
from app.presentation.v1.http.schemas.rtc import RtcConfigResponse


def build_v1_http_rtc_router() -> APIRouter:
    router = APIRouter(tags=[Tag.RTC])

    @router.get(
        "/rtc/config",
        status_code=200,
        response_model=RtcConfigResponse,
        responses={401: {"model": ErrorEnvelope}},
        response_model_exclude_none=True,
    )
    async def get_rtc_config(
        _: BearerDep, container: ContainerDep
    ) -> RtcConfigResponse:
        result = await container.get_rtc_config.execute()
        return RtcConfigResponse.model_validate(result)

    return router
