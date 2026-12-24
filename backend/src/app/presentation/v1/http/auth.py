"""HTTP v1 — guest auth and current player (contract §1.2, §1.3).

``POST /auth/guest``, ``GET /players/me``.
"""

from fastapi import APIRouter

from app.application.dto.commands import CreateGuestPlayerCommand, GetCurrentPlayerQuery
from app.presentation.dependencies import ContainerDep
from app.presentation.schemas.error import ErrorEnvelope
from app.presentation.tags import Tag
from app.presentation.v1.http.dependencies import ClaimsDep, ClientIpDep
from app.presentation.v1.http.schemas.auth import (
    GuestLoginRequest,
    GuestPlayerResponse,
    PlayerProfileResponse,
)


def build_v1_http_auth_router() -> APIRouter:
    router = APIRouter(tags=[Tag.AUTH])

    @router.post(
        "/auth/guest",
        status_code=201,
        response_model=GuestPlayerResponse,
        responses={422: {"model": ErrorEnvelope}, 429: {"model": ErrorEnvelope}},
    )
    async def guest(
        body: GuestLoginRequest, ip: ClientIpDep, container: ContainerDep
    ) -> GuestPlayerResponse:
        result = await container.create_guest_player.execute(
            CreateGuestPlayerCommand(username=body.username, client_ip=ip)
        )
        return GuestPlayerResponse.model_validate(result)

    @router.get(
        "/players/me",
        status_code=200,
        response_model=PlayerProfileResponse,
        responses={401: {"model": ErrorEnvelope}},
    )
    async def me(claims: ClaimsDep, container: ContainerDep) -> PlayerProfileResponse:
        result = await container.get_current_player.execute(
            GetCurrentPlayerQuery(player_id=claims.player_id.value)
        )
        return PlayerProfileResponse.model_validate(result)

    return router
