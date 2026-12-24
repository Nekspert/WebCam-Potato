"""HTTP v1 — rooms (contract §1.4, §1.5, §1.6).

``POST /rooms``, ``GET /rooms/{room_code}``, room leave/delete.
"""

from fastapi import APIRouter

from app.application.dto.commands import (
    CreateRoomCommand,
    DeleteRoomCommand,
    GetRoomQuery,
)
from app.presentation.dependencies import ContainerDep
from app.presentation.schemas.error import ErrorEnvelope
from app.presentation.tags import Tag
from app.presentation.v1.http.dependencies import (
    ClaimsDep,
    ClientIpDep,
    OptionalClaimsDep,
)
from app.presentation.v1.http.schemas.rooms import (
    RoomCreatedResponse,
    RoomCreateRequest,
    RoomResponse,
)


def build_v1_http_room_router() -> APIRouter:
    router = APIRouter(tags=[Tag.ROOMS])

    @router.post(
        "/rooms",
        status_code=201,
        response_model=RoomCreatedResponse,
        responses={
            401: {"model": ErrorEnvelope},
            429: {"model": ErrorEnvelope},
            409: {"model": ErrorEnvelope},
        },
    )
    async def create_room(
        claims: ClaimsDep, _: RoomCreateRequest, container: ContainerDep
    ) -> RoomCreatedResponse:
        result = await container.create_room.execute(
            CreateRoomCommand(player_id=claims.player_id.value)
        )
        return RoomCreatedResponse.model_validate(result)

    @router.get(
        "/rooms/{room_code}",
        status_code=200,
        response_model=RoomResponse,
        responses={
            404: {"model": ErrorEnvelope},
            401: {"model": ErrorEnvelope},
            422: {"model": ErrorEnvelope},
            429: {"model": ErrorEnvelope},
        },
    )
    async def get_room(
        room_code: str,
        optional_claims: OptionalClaimsDep,
        ip: ClientIpDep,
        container: ContainerDep,
    ) -> RoomResponse:
        result = await container.get_room.execute(
            GetRoomQuery(
                room_code=room_code,
                client_ip=ip,
                player_id=(
                    optional_claims.player_id.value
                    if optional_claims is not None
                    else None
                ),
            )
        )
        return RoomResponse.model_validate(result)

    @router.delete(
        "/rooms/{room_code}",
        status_code=204,
        response_model=None,
        responses={
            401: {"model": ErrorEnvelope},
            403: {"model": ErrorEnvelope},
            404: {"model": ErrorEnvelope},
        },
    )
    async def delete_room(
        room_code: str, claims: ClaimsDep, container: ContainerDep
    ) -> None:
        await container.delete_room.execute(
            DeleteRoomCommand(room_code=room_code, player_id=claims.player_id.value)
        )

    return router
