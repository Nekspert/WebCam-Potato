"""HTTP v1 dependencies: the REST input contract (architecture doc §4.2).

``Authorization: Bearer`` (contract §0.1), DB session, rate limit — specific to
the HTTP transport *and* to v1. Anything unchanged in v2 belongs in
``presentation/dependencies/`` or ``v1/dependencies/``.
"""

from typing import Annotated

from fastapi import Depends

from app.application.dto.read_models import TokenClaims

from .bearer import bearer_token, optional_bearer_token
from .claims import claims, optional_claims
from .ip import client_ip

BearerDep = Annotated[str, Depends(bearer_token)]
OptionalBearerDep = Annotated[str | None, Depends(optional_bearer_token)]
ClaimsDep = Annotated[TokenClaims, Depends(claims)]
OptionalClaimsDep = Annotated[TokenClaims | None, Depends(optional_claims)]
ClientIpDep = Annotated[str, Depends(client_ip)]


__all__ = [
    "BearerDep",
    "ClaimsDep",
    "ClientIpDep",
    "OptionalBearerDep",
    "OptionalClaimsDep",
]
