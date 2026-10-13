#!/bin/bash

# RS256 key pair for JWT: private stays on the backend (chmod 600), public verifies.
set -euo pipefail

CERTS_DIR="${JWT_KEYS_DIR:-./certs}"
PRIVATE_KEY="$CERTS_DIR/${JWT_PRIVATE_KEY_FILENAME:-jwt_private.pem}"
PUBLIC_KEY="$CERTS_DIR/${JWT_PUBLIC_KEY_FILENAME:-jwt_public.pem}"

mkdir -p "$CERTS_DIR"

openssl genpkey -algorithm RSA -out "$PRIVATE_KEY" -pkeyopt rsa_keygen_bits:2048
openssl rsa -pubout -in "$PRIVATE_KEY" -out "$PUBLIC_KEY"

chmod 600 "$PRIVATE_KEY"
chmod 644 "$PUBLIC_KEY"

echo "✅ Keys written to $CERTS_DIR"