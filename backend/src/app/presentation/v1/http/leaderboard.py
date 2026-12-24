"""HTTP v1 — leaderboard (contract §1.7).

``GET /leaderboard`` (TOP-100 by wins).
"""

from fastapi import APIRouter, Response

from app.presentation.dependencies import ContainerDep
from app.presentation.schemas.error import ErrorEnvelope
from app.presentation.tags import Tag
from app.presentation.v1.http.schemas.leaderboard import LeaderboardResponse


def build_v1_http_leaderboard_router() -> APIRouter:
    router = APIRouter(tags=[Tag.LEADERBOARD])

    @router.get(
        "/leaderboard",
        status_code=200,
        response_model=LeaderboardResponse,
        responses={
            500: {"model": ErrorEnvelope},
            503: {"model": ErrorEnvelope},
        },
    )
    async def get_leaderboard(
        container: ContainerDep, response: Response
    ) -> LeaderboardResponse:
        result = await container.get_leaderboard.execute()

        response.headers["Cache-Control"] = "public, max-age=30"

        return LeaderboardResponse.model_validate(result)

    return router
