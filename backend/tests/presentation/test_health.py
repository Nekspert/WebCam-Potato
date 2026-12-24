"""Health endpoints (contract §1.1): liveness never consults externals."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_project_config
from tests.presentation.conftest import FakeReadinessSource, StubProbe

pytestmark = pytest.mark.unit


def test_health_and_health_live_are_the_same_liveness(client: TestClient) -> None:
    version = get_project_config().project_version

    health = client.get("/health")
    live = client.get("/health/live")

    assert health.status_code == 200
    assert live.status_code == 200
    assert health.json() == {"status": "ok", "version": version}
    assert live.json() == {"status": "ok", "version": version}


def test_ready_with_no_registered_probes_is_vacuously_ok(client: TestClient) -> None:
    """The empty-probe caveat: production ``build_container`` must register
    real probes, otherwise readiness lies with ``checks: {}``."""

    response = client.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {}


def test_ready_is_503_when_a_probe_fails(client_factory) -> None:
    """All probes run and report; the failing one names the dependency."""

    with client_factory(
        FakeReadinessSource(
            (
                StubProbe("postgres", ok=True),
                StubProbe("redis", ok=False, detail="TimeoutError"),
            )
        )
    ) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["checks"] == {"postgres": "ok", "redis": "TimeoutError"}


def test_ready_is_not_the_error_envelope(client: TestClient) -> None:
    """§0.2 rule 5 exception: the orchestrator needs probe names, not a code."""

    response = client.get("/health/ready")
    body = response.json()

    assert response.status_code == 200
    assert "error" not in body
