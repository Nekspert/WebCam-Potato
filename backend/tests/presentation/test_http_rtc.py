"""RTC/ICE configuration (contract §1.8): camelCase alias, no null keys."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.unit


def _token(client: TestClient) -> str:
    response = client.post("/api/v1/auth/guest", json={"username": "Timur"})

    assert response.status_code == 201
    return response.json()["token"]


def test_rtc_config_requires_a_token(client: TestClient) -> None:
    response = client.get("/api/v1/rtc/config")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_rtc_config_stun_entry_has_no_null_keys(client: TestClient) -> None:
    """With TURN disabled the entry is exactly ``{"urls": [...]}``: no
    ``username``/``credential``/``credentialType``/``ttl_sec`` nulls, so the
    frontend can pass ``ice_servers`` straight into ``RTCPeerConnection``."""

    response = client.get(
        "/api/v1/rtc/config", headers={"Authorization": f"Bearer {_token(client)}"}
    )

    assert response.status_code == 200
    entry = response.json()["ice_servers"][0]
    assert entry["urls"] == ["stun:stun.l.google.com:19302"]
    assert set(entry) == {"urls"}
