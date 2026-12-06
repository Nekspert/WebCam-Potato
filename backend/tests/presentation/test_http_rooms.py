"""Rooms (contract §1.4–§1.6): create, anonymous preview, host delete."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.unit


def _login(client: TestClient, username: str = "Timur") -> dict:
    response = client.post("/api/v1/auth/guest", json={"username": username})

    assert response.status_code == 201
    return response.json()


def _create_room(client: TestClient, token: str) -> dict:
    response = client.post(
        "/api/v1/rooms", headers={"Authorization": f"Bearer {token}"}, json={}
    )

    assert response.status_code == 201
    return response.json()


def test_create_room_returns_201_with_share_url(client: TestClient) -> None:
    token = _login(client)["token"]

    body = _create_room(client, token)

    assert body["room_code"] == "A7K2"  # from FakeCodeGenerator
    assert body["status"] == "waiting"
    assert body["host_player_id"] == body["players"][0]["player_id"]  # §1.4
    assert body["share_url"].endswith("/join/A7K2")  # from FRONTEND_URL


def test_create_room_with_garbage_body_is_422(client: TestClient) -> None:
    """The body must be exactly ``{}`` (§1.4): identity never rides the body."""

    token = _login(client)["token"]

    response = client.post(
        "/api/v1/rooms",
        headers={"Authorization": f"Bearer {token}"},
        json={"player_id": "someone-else"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_create_room_requires_a_token(client: TestClient) -> None:
    response = client.post("/api/v1/rooms", json={})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_get_room_is_anonymous_200(client: TestClient) -> None:
    """§1.5: no header = anonymous preview; the link page works before WS."""

    token = _login(client)["token"]
    code = _create_room(client, token)["room_code"]

    response = client.get(f"/api/v1/rooms/{code}")

    assert response.status_code == 200
    assert response.json()["status"] == "waiting"


def test_get_room_with_a_broken_header_is_401_not_anonymous(client: TestClient) -> None:
    """§1.5: present-but-invalid header → 401, never a silent downgrade."""

    token = _login(client)["token"]
    code = _create_room(client, token)["room_code"]

    response = client.get(
        f"/api/v1/rooms/{code}", headers={"Authorization": "Basic abc"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_get_room_unknown_code_is_404(client: TestClient) -> None:
    response = client.get("/api/v1/rooms/Z9Z9")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ROOM_NOT_FOUND"


def test_delete_room_by_host_then_repeat_is_404(client: TestClient) -> None:
    """§1.6: 204 closes the room; the repeat is 404 *by design* (client
    treats both as success)."""

    token = _login(client)["token"]
    code = _create_room(client, token)["room_code"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.delete(f"/api/v1/rooms/{code}", headers=headers).status_code == 204
    repeat = client.delete(f"/api/v1/rooms/{code}", headers=headers)
    assert repeat.status_code == 404
    assert repeat.json()["error"]["code"] == "ROOM_NOT_FOUND"


def test_delete_room_requires_a_token(client: TestClient) -> None:
    response = client.delete("/api/v1/rooms/A7K2")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
