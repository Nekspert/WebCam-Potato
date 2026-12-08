"""Exercise the browser's entry point from inside an isolated Compose project."""

import json
from time import monotonic
from urllib.request import Request, urlopen
from uuid import uuid4

from websockets.sync.client import connect


def request(path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(path, data=data, headers=headers), timeout=5) as response:
        return json.load(response)


def receive_until(socket, kind):
    deadline = monotonic() + 8
    while monotonic() < deadline:
        frame = json.loads(socket.recv(timeout=max(0.01, deadline - monotonic())))
        if frame["type"] == "error":
            raise AssertionError(frame["data"])
        if frame["type"] == kind:
            return frame["data"]
    raise TimeoutError(f"Missing WebSocket event {kind}")


def check_match(origin="http://web", *, check_spa=True):
    def api(path, body=None, token=None):
        return request(origin + "/api/v1" + path, body, token)

    ready = request(origin + "/health/ready")
    assert ready["status"] == "ok" and ready["checks"] == {
        "postgres": "ok",
        "redis": "ok",
    }, ready
    host, guest = [
        api("/auth/guest", {"username": "smoke_" + uuid4().hex[:8]}) for _ in range(2)
    ]
    code = api("/rooms", {}, host["token"])["room_code"]
    if check_spa:
        with urlopen(f"{origin}/join/{code}", timeout=5) as page:
            assert (
                page.headers.get_content_type() == "text/html"
                and b'id="root"' in page.read()
            )

    endpoint = origin.replace("http", "ws", 1) + f"/api/v1/ws/{code}?token="
    with (
        connect(endpoint + host["token"], open_timeout=5) as first,
        connect(endpoint + guest["token"], open_timeout=5) as second,
    ):
        for ws in (first, second):
            ws.send(
                json.dumps({"type": "join_room", "data": {"avatar_mode": "avatar"}})
            )
            receive_until(ws, "room_joined")
        for ws in (first, second):
            ws.send(json.dumps({"type": "ready", "data": {}}))
        receive_until(first, "game_started")
        receive_until(second, "game_state")
        second.send(json.dumps({"type": "leave_room", "data": {}}))
        result = receive_until(first, "match_finished")
        assert (
            result["reason"] == "forfeit" and result["winner_id"] == host["player_id"]
        )

    profile = api("/players/me", token=host["token"])
    assert profile["wins"] == 1 and profile["matches_played"] == 1
    assert any(
        item["player_id"] == host["player_id"] for item in api("/leaderboard")["items"]
    )
    print(
        "PASS: readiness, two guest logins, room, WebSocket match, forfeit result and leaderboard"
    )


if __name__ == "__main__":
    check_match()
