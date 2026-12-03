import os, json
from jose.utils import base64url_encode

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "example-anon-key")
os.environ.setdefault("SUPABASE_JWKS", json.dumps({
    "keys": [{"kty": "oct", "k": base64url_encode(b"test-secret-key").decode(), "alg": "HS256", "kid": "test-key"}]
}))

import pytest

@pytest.fixture(autouse=True)
def _reset_jwks_caches():
    from backend.app import auth, supabase_client
    auth._JWKS_CACHE = None
    auth._JWKS_LAST_FETCHED = None
    supabase_client._JWKS_CACHE = {}
    yield
