"""Guest auth and current player (contract §1.2, §1.3)."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.unit


def test_guest_login_creates_player_and_token(client: TestClient) -> None:
    response = client.post("/api/v1/auth/guest", json={"username": "Timur"})

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "Timur"
    assert body["is_new"] is True
    assert body["token"].startswith("token:")
    assert body["created_at"].endswith("Z")


def test_guest_login_repeated_nickname_is_same_account(client: TestClient) -> None:
    first_response = client.post("/api/v1/auth/guest", json={"username": "Timur"})
    second_response = client.post("/api/v1/auth/guest", json={"username": "Timur"})

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    first = first_response.json()
    second = second_response.json()

    assert second["player_id"] == first["player_id"]
    assert second["is_new"] is False


def test_guest_login_invalid_nickname_is_username_invalid(client: TestClient) -> None:
    """§1.2 promises ``USERNAME_INVALID``: the 2–20 rule lives in ``Username``
    (domain), not in the Pydantic schema."""

    response = client.post("/api/v1/auth/guest", json={"username": " "})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "USERNAME_INVALID"


def test_me_requires_a_token(client: TestClient) -> None:
    response = client.get("/api/v1/players/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_me_with_a_broken_header_is_401_not_anonymous(client: TestClient) -> None:
    """§0.1: a present-but-malformed header must not silently degrade."""

    response = client.get("/api/v1/players/me", headers={"Authorization": "Basic abc"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_me_returns_profile_with_no_current_room(client: TestClient) -> None:
    token = client.post("/api/v1/auth/guest", json={"username": "Timur"}).json()[
        "token"
    ]

    response = client.get(
        "/api/v1/players/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "Timur"
    assert body["wins"] == 0
    assert body["matches_played"] == 0
    assert body["current_room_code"] is None
