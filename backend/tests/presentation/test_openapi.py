"""OpenAPI surface: tag groups and the typed error envelope."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.unit


def test_tags_mirror_contract_sections(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()

    tags = {tag["name"] for tag in schema["tags"]}
    assert {"system", "auth", "players", "rooms", "leaderboard", "rtc"} <= tags


def test_documented_errors_reference_the_error_envelope(
    client: TestClient,
) -> None:
    schema = client.get("/openapi.json").json()

    create_room_responses = schema["paths"]["/api/v1/rooms"]["post"]["responses"]
    ref = create_room_responses["409"]["content"]["application/json"]["schema"]["$ref"]
    assert ref.endswith("ErrorEnvelope")

    me = schema["paths"]["/api/v1/players/me"]["get"]["responses"]
    assert me["401"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "ErrorEnvelope"
    )


def test_all_versioned_routes_live_under_api_v1(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()

    # Health intentionally lives outside the version prefix (contract §0.5);
    # everything else must be versioned.
    versioned = [path for path in schema["paths"] if not path.startswith("/health")]
    assert versioned, "no API routes discovered"
    for path in versioned:
        assert path.startswith("/api/v1/"), path
