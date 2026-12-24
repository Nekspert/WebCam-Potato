"""Leaderboard (contract §1.7): public, cacheable, deterministic TOP-100."""

import pytest
from fastapi.testclient import TestClient

from app.domain.value_objects import PlayerId, Username
from tests.application.fakes import LeaderboardEntry

pytestmark = pytest.mark.unit


def test_leaderboard_is_public_and_cacheable(
    client: TestClient, leaderboard_repository
) -> None:
    leaderboard_repository.seed(
        LeaderboardEntry(
            player_id=PlayerId.generate(),
            username=Username("Player1"),
            wins=3,
            losses=1,
        )
    )

    response = client.get("/api/v1/leaderboard")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=30"
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["rank"] == 1


def test_leaderboard_needs_no_authorization(client: TestClient) -> None:
    """§1.7 / FR-12: no auth — pinned by the §0.6 doc fix."""

    assert client.get("/api/v1/leaderboard").status_code == 200
