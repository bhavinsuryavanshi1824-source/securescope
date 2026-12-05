"""Helpers shared by the test suites.

``create_token`` mints an HS256 access token with the test signing key
``TEST_SECRET``, which ``tests/conftest.py`` publishes through
``SUPABASE_JWKS``. The API verifies it the way it verifies a Supabase token,
so a test acts as any user by setting ``sub`` and, for the admin
authorization path, ``role``.
"""

from __future__ import annotations

import os
import time

import jwt
from jwt.utils import base64url_encode

# The key tests/conftest.py publishes as SUPABASE_JWKS. It exists only so the
# suite can verify tokens offline; it is not a key of any project. It is at
# least 32 bytes long, the shortest secret the verifier accepts for HS256.
TEST_SECRET = "test-secret-key-of-at-least-32-bytes"
TEST_KEY_ID = "test-key"

JWKS = {
    "keys": [
        {
            "kty": "oct",
            "k": base64url_encode(TEST_SECRET.encode()).decode(),
            "alg": "HS256",
            "kid": TEST_KEY_ID,
        }
    ]
}


def create_token(
    payload_overrides: dict | None = None,
    expired: bool = False,
    wrong_aud: bool = False,
    wrong_iss: bool = False,
    kid: str = TEST_KEY_ID,
) -> str:
    """Return a signed token for ``user-123`` unless ``payload_overrides`` says otherwise."""
    payload = {
        "sub": "user-123",
        "aud": os.getenv("SUPABASE_ANON_KEY"),
        "iss": f"{os.getenv('SUPABASE_URL')}/auth/v1",
        "exp": int(time.time()) + 3600,
        "nbf": int(time.time()) - 10,
    }
    if payload_overrides:
        payload.update(payload_overrides)
    if expired:
        payload["exp"] = int(time.time()) - 10
    if wrong_aud:
        payload["aud"] = "wrong-audience"
    if wrong_iss:
        payload["iss"] = "https://malicious.com/auth/v1"
    return jwt.encode(payload, TEST_SECRET, algorithm="HS256", headers={"kid": kid})
