from starlette.websockets import WebSocket


def client_address(websocket: WebSocket) -> str:
    return websocket.client.host if websocket.client else "unknown"
