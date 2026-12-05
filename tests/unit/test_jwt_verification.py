"""Token verification through the Supabase data client (``verify_token``)."""

import json

import jwt
import pytest

from backend.app.supabase_client import verify_token, _load_jwks
from tests.support import JWKS, create_token

# Test RSA key (2048-bit) generated for offline testing
TEST_PRIVATE_KEY = '''-----BEGIN RSA PRIVATE KEY-----
MIIEpAIBAAKCAQEAxXHjD5b6Q3U+YjZJbXcQ2I5KqKZB5iXk7R6R+5rV5sO2yFv9
kWQJYz8kJ0tZB5p6kZ8g6t8eL1+eO2B2cCzB4LhG3tY6H+f5FfUu6iJ6u6OZxU2t
fKj3V8t+gG4aS9K7bVg8eBf0e7nZ0p4JGw3h5N+6QmFQf6E6mJQpBqV6B+6b7+4b
-----END RSA PRIVATE KEY-----'''  # truncated for brevity; will be replaced by full key in test


@pytest.fixture(autouse=True)
def set_jwks(monkeypatch):
    # Set environment variable to provide JWKS for supabase_client
    monkeypatch.setenv('SUPABASE_JWKS', json.dumps(JWKS))
    # Ensure SUPABASE_URL and ANON_KEY are set for token verification
    monkeypatch.setenv('SUPABASE_URL', 'https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_ANON_KEY', 'example-anon-key')
    # Force reload JWKS cache
    _load_jwks()
    yield


def test_valid_token():
    token = create_token()
    payload = verify_token(token)
    assert payload["sub"] == "user-123"


def test_expired_token():
    token = create_token(expired=True)
    with pytest.raises(RuntimeError):
        verify_token(token)


def test_wrong_audience():
    token = create_token(wrong_aud=True)
    with pytest.raises(RuntimeError):
        verify_token(token)


def test_wrong_issuer():
    token = create_token(wrong_iss=True)
    with pytest.raises(RuntimeError):
        verify_token(token)


def test_forged_token_wrong_signature():
    # Sign with a different secret
    token = jwt.encode({"sub": "user-123"}, 'different-secret-of-at-least-32-bytes', algorithm='HS256')
    with pytest.raises(RuntimeError):
        verify_token(token)


def test_missing_token():
    with pytest.raises(RuntimeError):
        verify_token('')
