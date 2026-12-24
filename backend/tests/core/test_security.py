from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core import security as security_module
from app.core.config import SecurityConfig
from app.core.security import (
    TokenError,
    create_access_token,
    decode_token,
    reset_key_cache,
)

pytestmark = pytest.mark.unit


@pytest.fixture()
def security_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[SecurityConfig]:
    """Generate a throwaway RSA pair and point the config at it."""

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    (tmp_path / "jwt_private.pem").write_bytes(private_pem)
    (tmp_path / "jwt_public.pem").write_bytes(public_pem)

    config = SecurityConfig(jwt_keys_dir=tmp_path)
    monkeypatch.setattr(security_module, "get_security_config", lambda: config)
    reset_key_cache()

    yield config

    reset_key_cache()


class TestDecodeToken:
    def test_round_trip_returns_claims(self, security_keys: SecurityConfig) -> None:
        token = create_access_token({"sub": "player-1", "username": "alice"})

        claims = decode_token(token)

        assert claims["sub"] == "player-1"
        assert claims["username"] == "alice"
        assert claims["iss"] == security_keys.jwt_issuer
        assert claims["aud"] == security_keys.jwt_audience

    def test_rejects_malformed_token(self, security_keys: SecurityConfig) -> None:
        with pytest.raises(TokenError):
            decode_token("not-a-jwt")
