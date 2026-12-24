from dataclasses import dataclass

from app.application.dto.read_models import TokenClaims
from app.domain.value_objects import RoomCode
from app.presentation.dependencies import AppContainer


@dataclass(frozen=True, slots=True)
class WsContext:
    code: RoomCode
    claims: TokenClaims
    handle: object
    container: AppContainer
