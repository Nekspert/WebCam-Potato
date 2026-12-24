"""Generate the RS256 key pair used to sign and verify JWTs.

Writes ``certs/jwt_private.pem`` (PKCS#8, backend only, chmod 600) and
``certs/jwt_public.pem`` (verification key). Both paths are gitignored.

Usage::

    python scripts/generate_keys.py [--bits 2048] [--force]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

CERTS_DIR = Path(
    os.environ.get("JWT_KEYS_DIR", Path(__file__).resolve().parent.parent / "certs")
)
PRIVATE_KEY_FILENAME = os.environ.get("JWT_PRIVATE_KEY_FILENAME", "jwt_private.pem")
PUBLIC_KEY_FILENAME = os.environ.get("JWT_PUBLIC_KEY_FILENAME", "jwt_public.pem")
PRIVATE_KEY_PATH = CERTS_DIR / PRIVATE_KEY_FILENAME
PUBLIC_KEY_PATH = CERTS_DIR / PUBLIC_KEY_FILENAME


def generate_key_pair(bits: int = 2048) -> tuple[bytes, bytes]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bits", type=int, default=2048, help="RSA key size (default: 2048)"
    )
    parser.add_argument("--force", action="store_true", help="overwrite existing keys")
    args = parser.parse_args(argv)

    if not args.force and (PRIVATE_KEY_PATH.exists() or PUBLIC_KEY_PATH.exists()):
        print(
            f"Keys already exist in {CERTS_DIR}; pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    private_pem, public_pem = generate_key_pair(args.bits)

    CERTS_DIR.mkdir(parents=True, exist_ok=True)
    PRIVATE_KEY_PATH.write_bytes(private_pem)
    PUBLIC_KEY_PATH.write_bytes(public_pem)
    PRIVATE_KEY_PATH.chmod(0o600)

    print(
        f"Wrote {PRIVATE_KEY_PATH} (keep secret) and {PUBLIC_KEY_PATH} (verification key)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
