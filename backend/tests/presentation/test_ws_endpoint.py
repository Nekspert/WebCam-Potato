from collections.abc import MutableMapping
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from app.application.dto.realtime import CloseReason
from app.application.use_cases import JoinRoomUseCase
from app.presentation.protocol import ErrorCode

from .conftest import CountingRateLimiter

pytestmark = pytest.mark.unit


@pytest.fixture()
def rate_limiter() -> CountingRateLimiter:
    return CountingRateLimiter()


def _guest(client: TestClient, username: str) -> dict:
    response = client.post("/api/v1/auth/guest", json={"username": username})
    assert response.status_code == 201, response.text
    return response.json()


def _room(client: TestClient, token: str) -> dict:
    response = client.post(
        "/api/v1/rooms", headers={"Authorization": f"Bearer {token}"}, json={}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _ws(client: TestClient, code: str, token: str) -> WebSocketTestSession:
    return client.websocket_connect(f"/api/v1/ws/{code}?token={token}")


def _receive_until_close(ws: WebSocketTestSession) -> MutableMapping[str, Any]:
    """Drain error frames until the ASGI close message.

    A terminal error is two messages (error frame, then close). Asserting on
    the first ``receive()`` after a second error frame (JOIN_TIMEOUT after a
    VALIDATION_ERROR) reads the frame, not the close.
    """

    while True:
        message = ws.receive()
        if message["type"] == "websocket.close":
            return message


def test_missing_token_gets_error_frame_then_4401(client: TestClient) -> None:
    with _ws(client, "A7K2", token="") as ws:
        assert ws.receive_json()["data"]["code"] == ErrorCode.UNAUTHENTICATED.value

        message = _receive_until_close(ws)

    assert message["code"] == 4401


def test_silence_hits_the_join_deadline_4408(client: TestClient) -> None:
    """§2.3: no first frame within ``join_room_timeout`` closes with 4408."""

    token = _guest(client, "Timur")["token"]
    with _ws(client, "A7K2", token) as ws:
        message = _receive_until_close(ws)

    assert message["code"] == 4408


def test_wrong_first_frame_is_non_terminal_then_4408(
    client: TestClient,
) -> None:
    """A rejected first frame is non-terminal: the socket stays open until
    the join deadline fires, so the client can still send ``join_room``."""

    token = _guest(client, "Timur")["token"]
    with _ws(client, "A7K2", token) as ws:
        ws.send_json({"type": "ping", "data": {}})

        assert ws.receive_json()["data"]["code"] == ErrorCode.VALIDATION_ERROR.value

        message = _receive_until_close(ws)

    assert message["code"] == 4408


def test_join_room_registers_the_socket_and_answers_via_records(
    client: TestClient,
    connection_registry,
    realtime_gateway,
) -> None:
    host = _guest(client, "Timur")
    room = _room(client, host["token"])
    guest = _guest(client, "bob")

    with _ws(client, room["room_code"], guest["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        # leave_room is processed after join_room (one ordered loop), and its
        # normal close is the barrier: by now join_room has completed.
        ws.send_json({"type": "leave_room", "data": {}})

        message = _receive_until_close(ws)

    assert message["code"] == 1000
    assert (room["room_code"], guest["player_id"]) in {
        (code.value, player.value)
        for code, player, _handle, _now in connection_registry.added
    }
    assert realtime_gateway.sent
    assert realtime_gateway.sent[0][2].type.value == "room_joined"


def test_repeated_join_on_the_same_socket_is_not_a_supersede(
    client: TestClient,
    realtime_gateway,
) -> None:
    """KC-J2: a duplicate ``join_room`` on one socket must not close it."""

    host = _guest(client, "alice")
    room = _room(client, host["token"])

    with _ws(client, room["room_code"], host["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        # Ordered dispatch: the cursor error proves both joins completed.
        ws.send_json({"type": "cursor_move", "data": {"x": 0.5, "y": 0.5}})

        assert ws.receive_json()["data"]["code"] == ErrorCode.INVALID_ROOM_STATE.value
        assert realtime_gateway.closed_sockets == []

        ws.send_json({"type": "leave_room", "data": {}})
        assert _receive_until_close(ws)["code"] == 1000


def test_second_window_closes_the_first_socket_at_1000(
    client: TestClient,
    realtime_gateway,
) -> None:
    """KC-D3: the displaced connection closes normally, without an error frame."""

    host = _guest(client, "alice")
    room = _room(client, host["token"])

    with _ws(client, room["room_code"], host["token"]) as first:
        first.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        first.send_json({"type": "cursor_move", "data": {"x": 0.5, "y": 0.5}})
        assert (
            first.receive_json()["data"]["code"] == ErrorCode.INVALID_ROOM_STATE.value
        )

        with _ws(client, room["room_code"], host["token"]) as second:
            second.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
            second.send_json({"type": "leave_room", "data": {}})
            assert _receive_until_close(second)["code"] == 1000

    assert [
        (closed.player_id.value, closed.reason)
        for closed in realtime_gateway.closed_sockets
    ] == [(host["player_id"], CloseReason.NORMAL)]


def test_cursor_move_outside_a_match_is_non_terminal(client: TestClient) -> None:
    host = _guest(client, "alice")
    room = _room(client, host["token"])

    with _ws(client, room["room_code"], host["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "webcam"}})
        ws.send_json({"type": "cursor_move", "data": {"x": 0.5, "y": 0.5}})

        assert ws.receive_json()["data"]["code"] == ErrorCode.INVALID_ROOM_STATE.value

        # The socket is still usable: a later frame is dispatched normally.
        ws.send_json({"type": "leave_room", "data": {}})
        message = _receive_until_close(ws)

    assert message["code"] == 1000


def test_malformed_budget_is_per_player_and_survives_reconnect(
    client: TestClient,
    rate_limiter: CountingRateLimiter,
) -> None:
    host = _guest(client, "alice")
    room = _room(client, host["token"])

    with _ws(client, room["room_code"], host["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})

        for _ in range(10):
            ws.send_text("not json")
            assert ws.receive_json()["data"]["code"] == ErrorCode.VALIDATION_ERROR.value

        ws.send_text("not json")
        terminal = ws.receive_json()["data"]
        assert terminal["code"] == ErrorCode.TOO_MANY_REQUESTS.value
        assert terminal["details"] == {
            "limit": 10,
            "window_sec": 60,
            "retry_after_sec": 60,
        }
        assert _receive_until_close(ws)["code"] == 4429

    malformed_calls = [
        call for call in rate_limiter.calls if call.key.startswith("malformed:")
    ]
    assert {call.key for call in malformed_calls} == {f"malformed:{host['player_id']}"}
    assert all(call.limit == 10 and call.window_sec == 60 for call in malformed_calls)

    # Same player, new socket: the budget lives in the shared limiter, so a
    # reconnect cannot reset it.
    with _ws(client, room["room_code"], host["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        ws.send_text("not json")

        assert ws.receive_json()["data"]["code"] == ErrorCode.TOO_MANY_REQUESTS.value
        assert _receive_until_close(ws)["code"] == 4429


@pytest.mark.parametrize("raw", ["not json", '{"type":"ping"}'])
def test_malformed_budget_is_shared_between_pre_join_and_live_frames(
    client: TestClient, raw: str
) -> None:
    """§0.6: one ``malformed:{player_id}`` window covers both phases.

    Spend one frame before ``join_room`` and the remaining nine after it:
    the tenth post-join frame must trip the same counter. Separate budgets
    would allow ten more live frames instead.
    """

    host = _guest(client, "alice")
    room = _room(client, host["token"])

    with _ws(client, room["room_code"], host["token"]) as ws:
        ws.send_text(raw)
        assert ws.receive_json()["data"]["code"] == ErrorCode.VALIDATION_ERROR.value

        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        for _ in range(9):
            ws.send_text(raw)
            assert ws.receive_json()["data"]["code"] == ErrorCode.VALIDATION_ERROR.value

        ws.send_text(raw)
        assert ws.receive_json()["data"]["code"] == ErrorCode.TOO_MANY_REQUESTS.value
        assert _receive_until_close(ws)["code"] == 4429


def test_malformed_budget_is_not_shared_between_players(
    client: TestClient,
) -> None:
    alice = _guest(client, "alice")
    alice_room = _room(client, alice["token"])
    bob = _guest(client, "bob")
    bob_room = _room(client, bob["token"])

    with _ws(client, alice_room["room_code"], alice["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        for _ in range(10):
            ws.send_text("not json")
            assert ws.receive_json()["data"]["code"] == ErrorCode.VALIDATION_ERROR.value
        ws.send_text("not json")
        assert ws.receive_json()["data"]["code"] == ErrorCode.TOO_MANY_REQUESTS.value
        assert _receive_until_close(ws)["code"] == 4429

    with _ws(client, bob_room["room_code"], bob["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})
        ws.send_text("not json")

        assert ws.receive_json()["data"]["code"] == "VALIDATION_ERROR"
        ws.send_json({"type": "leave_room", "data": {}})
        assert _receive_until_close(ws)["code"] == 1000


def test_unexpected_first_frame_error_is_4500(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(_, _command) -> None:
        raise RuntimeError("dependency exploded")

    monkeypatch.setattr(JoinRoomUseCase, "execute", boom)
    host = _guest(client, "alice")
    room = _room(client, host["token"])

    with _ws(client, room["room_code"], host["token"]) as ws:
        ws.send_json({"type": "join_room", "data": {"avatar_mode": "avatar"}})

        assert ws.receive_json()["data"]["code"] == "SERVER_ERROR"
        assert _receive_until_close(ws)["code"] == 4500
