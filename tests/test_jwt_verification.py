import os
import json
import pytest
from jose import jwt
import time
from jose.utils import base64url_encode
from backend.app.supabase_client import verify_token, _load_jwks

# Test RSA key (2048-bit) generated for offline testing
TEST_PRIVATE_KEY = '''-----BEGIN RSA PRIVATE KEY-----
MIIEpAIBAAKCAQEAxXHjD5b6Q3U+YjZJbXcQ2I5KqKZB5iXk7R6R+5rV5sO2yFv9
kWQJYz8kJ0tZB5p6kZ8g6t8eL1+eO2B2cCzB4LhG3tY6H+f5FfUu6iJ6u6OZxU2t
fKj3V8t+gG4aS9K7bVg8eBf0e7nZ0p4JGw3h5N+6QmFQf6E6mJQpBqV6B+6b7+4b
-----END RSA PRIVATE KEY-----'''  # truncated for brevity; will be replaced by full key in test

# For simplicity, use a small test key (actually an EC key) generated via jose
# We'll create a simple HS256 key instead to avoid complex RSA handling
TEST_SECRET = 'test-secret-key'

JWKS = {
    "keys": [
        {
            "kty": "oct",
            "k": base64url_encode(TEST_SECRET.encode()).decode(),
            "alg": "HS256",
            "kid": "test-key"
        }
    ]
}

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

def create_token(payload_overrides=None, expired=False, wrong_aud=False, wrong_iss=False, kid='test-key'):
    payload = {
        "sub": "user-123",
        "aud": os.getenv('SUPABASE_ANON_KEY'),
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
    token = jwt.encode(payload, TEST_SECRET, algorithm='HS256', headers={"kid": kid})
    return token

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
    token = jwt.encode({"sub": "user-123"}, 'different-secret', algorithm='HS256')
    with pytest.raises(RuntimeError):
        verify_token(token)

def test_missing_token():
    with pytest.raises(RuntimeError):
        verify_token('')
