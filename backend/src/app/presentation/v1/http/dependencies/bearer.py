from typing import Annotated

from fastapi import Header

from app.application.exceptions import UnauthenticatedError


def _parse_bearer(authorization: str | None) -> str | None:
    if authorization is None:
        return None

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthenticatedError(message="Invalid Authorization header")
    return token.strip()


def bearer_token(authorization: Annotated[str | None, Header()] = None) -> str:
    token = _parse_bearer(authorization)

    if token is None:
        raise UnauthenticatedError(message="Missing bearer token")
    return token


def optional_bearer_token(
    authorization: Annotated[str | None, Header()] = None,
) -> str | None:
    return _parse_bearer(authorization)
