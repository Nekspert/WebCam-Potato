from typing import Annotated

from fastapi import Depends

from app.application.dto.read_models import TokenClaims
from app.presentation.dependencies import ContainerDep
from app.presentation.v1.http.dependencies.bearer import (
    bearer_token,
    optional_bearer_token,
)


def claims(
    container: ContainerDep, token: Annotated[str, Depends(bearer_token)]
) -> TokenClaims:
    return container.token_service.decode(token)


def optional_claims(
    container: ContainerDep,
    token: Annotated[str | None, Depends(optional_bearer_token)],
) -> TokenClaims | None:
    return container.token_service.decode(token) if token is not None else None
