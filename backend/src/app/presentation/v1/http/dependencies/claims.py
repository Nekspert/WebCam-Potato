from fastapi import Request

from app.application.dto.read_models import TokenClaims
from app.application.exceptions import UnauthenticatedError
from app.presentation.dependencies import get_container
from app.presentation.v1.http.dependencies.bearer import _parse_bearer


def claims(request: Request) -> TokenClaims:
    """Authenticate the Bearer header in one dependency level.

    Reading ``Request`` directly avoids FastAPI resolving two nested dependencies
    plus the auto-generated ``Header`` parameter on every authenticated request,
    which was measurable on hot read endpoints.
    """

    token = _parse_bearer(request.headers.get("authorization"))
    if token is None:
        raise UnauthenticatedError(message="Missing bearer token")
    return get_container(request).token_service.decode(token)


def optional_claims(request: Request) -> TokenClaims | None:
    token = _parse_bearer(request.headers.get("authorization"))
    if token is None:
        return None
    return get_container(request).token_service.decode(token)
