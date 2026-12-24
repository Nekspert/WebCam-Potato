import datetime as dt
from functools import lru_cache
from typing import Any, Final

import jwt

from .config import get_security_config

# - "sub"      (Subject)   — user identifier (who owns the token)
# - "username" (Private)   — username (convenient for stateless logic)
# - "iat"      (Issued At) — time the token was issued (Unix timestamp, UTC)
# - "exp"      (Expiration)— time the token expires (Unix timestamp, UTC)
# - "iss"      (Issuer)    — token issuer (must match jwt_issuer)
# - "aud"      (Audience)  — token audience (must match jwt_audience)
REQUIRED_CLAIMS: Final[tuple[str, ...]] = (
    "sub",
    "username",
    "iat",
    "exp",
    "iss",
    "aud",
)


class TokenError(Exception):
    """Missing, malformed, expired, or wrongly signed token."""


class SigningKeysMissingError(RuntimeError):
    """The RS256 key pair files do not exist (fatal unless DEBUG=true)."""


@lru_cache(maxsize=1)
def _private_key() -> str:
    path = get_security_config().jwt_private_key_path

    if not path.is_file():
        raise SigningKeysMissingError(
            f"JWT private key not found: {path}. "
            "Run `python scripts/generate_keys.py` (or scripts/generate_keys.sh).",
        )
    return path.read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _public_key() -> str:
    path = get_security_config().jwt_public_key_path

    if not path.is_file():
        raise SigningKeysMissingError(
            f"JWT public key not found: {path}. "
            "Run 'python scripts/generate_keys.py' (or scripts/generate_keys.sh).",
        )
    return path.read_text(encoding="utf-8")


def signing_keys_present() -> bool:
    """True when both PEM files exists used by the startup check."""
    return get_security_config().keys_present


def create_access_token(payload: dict[str, Any]) -> str:
    """Sign ``payload`` (``sub``/``username``) and add registered claims."""

    now = dt.datetime.now(dt.UTC)

    claims: dict[str, Any] = {
        **payload,
        "iat": now,
        "exp": now + dt.timedelta(seconds=get_security_config().jwt_ttl_seconds),
        "iss": get_security_config().jwt_issuer,
        "aud": get_security_config().jwt_audience,
    }

    return jwt.encode(
        claims, key=_private_key(), algorithm=get_security_config().jwt_algorithm
    )


def decode_token(token: str) -> dict[str, Any]:
    """Verify signature, issuer, audience and expiry return the claims."""

    try:
        return jwt.decode(
            token,
            key=_public_key(),
            algorithms=[get_security_config().jwt_algorithm],
            issuer=get_security_config().jwt_issuer,
            audience=get_security_config().jwt_audience,
            leeway=get_security_config().jwt_leeway_seconds,
            options={"require": list(REQUIRED_CLAIMS)},
        )
    except jwt.PyJWTError as exc:
        # PyHWTError include: InvalidSignatureError, ExpiredSignatureError,
        # InvalidIssuerError, InvalidAudienceError, MissingRequiredClaimError,
        # InvalidAlgorithmError, DecodeError, InvalidTokenError and so on.
        raise TokenError(str(exc)) from exc


def reset_key_cache() -> None:
    """Drop cached PEM contents; used by tests and key rotation."""

    _public_key.cache_clear()
    _private_key.cache_clear()
