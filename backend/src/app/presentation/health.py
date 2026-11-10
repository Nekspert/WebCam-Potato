"""Health endpoints (contract §1.1).

* ``GET /health/live`` — the process is up; nothing external is consulted.
* ``GET /health/ready`` — PostgreSQL and Redis answer; this is what
  ``depends_on: {condition: service_healthy}`` gates on.
* ``GET /health`` — alias of ``live``, not of ``ready``: silently changing the
  meaning of a polled route would make every orchestrator report a false green.
"""

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field

from ..application.readiness import ReadinessReport, ReadinessSource, check_readiness
from ..core.config import get_project_config


class HealthResponse(BaseModel):
    status: str
    version: str


class ReadinessResponse(HealthResponse):
    checks: dict[str, str] = Field(default_factory=dict)


def build_health_router(readiness: ReadinessSource) -> APIRouter:
    """Build the health router bound to a readiness source."""
    router = APIRouter(tags=["system"])

    @router.get("/health/live", response_model=HealthResponse, summary="Liveness")
    @router.get(
        "/health",
        response_model=HealthResponse,
        summary="Liveness (alias of /health/live)",
    )
    async def liveness() -> HealthResponse:
        return HealthResponse(status="ok", version=get_project_config().project_version)

    @router.get(
        "/health/ready",
        response_model=ReadinessResponse,
        summary="Readiness (PostgreSQL + Redis)",
        responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
    )
    async def ready(response: Response) -> ReadinessResponse:
        report = await check_readiness(readiness.probes())
        if not report.ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return _to_response(report)

    return router


def _to_response(report: ReadinessReport) -> ReadinessResponse:
    return ReadinessResponse(
        status="ok" if report.ready else "unavailable",
        version=get_project_config().project_version,
        checks=report.as_details(),
    )
