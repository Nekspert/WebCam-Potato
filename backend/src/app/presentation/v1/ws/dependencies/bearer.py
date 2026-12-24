from starlette.websockets import WebSocket


def token_from_query(websocket: WebSocket) -> str | None:
    return websocket.query_params.get("token")
