from fastapi.testclient import TestClient

from app.main import create_app


def test_factory_boots_with_real_dependencies_and_rejects_missing_bearer():
    app = create_app(start_background=False)
    assert {probe.name for probe in app.state.container.readiness.probes()} == {
        "postgres",
        "redis",
    }
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/api/v1/players/me").status_code == 401
