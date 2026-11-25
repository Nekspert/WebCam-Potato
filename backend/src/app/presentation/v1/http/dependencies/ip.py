from starlette.requests import HTTPConnection


def client_ip(connection: HTTPConnection) -> str:
    return connection.client.host if connection.client else "unknown"
