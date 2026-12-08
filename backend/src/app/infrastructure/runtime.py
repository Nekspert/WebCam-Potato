from datetime import UTC, datetime

from app.application.dto.read_models import TokenClaims
from app.application.exceptions import UnauthenticatedError
from app.core.security import TokenError, create_access_token, decode_token
from app.domain.exceptions import DomainError
from app.domain.value_objects import PlayerId, RoomCode, Username


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class RoomCodes:
    def next_code(self) -> RoomCode:
        return RoomCode.generate()


class JwtTokenService:
    def issue(self, *, player_id: PlayerId, username: Username) -> str:
        return create_access_token({"sub": player_id.value, "username": username.value})

    def decode(self, token: str) -> TokenClaims:
        try:
            claims = decode_token(token)
            subject, name = claims["sub"], claims["username"]
            if not isinstance(subject, str) or not isinstance(name, str):
                raise TokenError("Malformed identity claims")
            return TokenClaims(player_id=PlayerId(subject), username=Username(name))
        except (TokenError, DomainError) as exc:
            raise UnauthenticatedError("Invalid or expired token") from exc
