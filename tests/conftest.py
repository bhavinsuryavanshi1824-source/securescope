import os, json
from jose.utils import base64url_encode

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "example-anon-key")
os.environ.setdefault("SUPABASE_JWKS", json.dumps({
    "keys": [{"kty": "oct", "k": base64url_encode(b"test-secret-key").decode(), "alg": "HS256", "kid": "test-key"}]
}))

import pytest

from tests.postgrest_double import FakePostgrest

@pytest.fixture(autouse=True)
def _reset_jwks_caches():
    from backend.app import token_verification
    token_verification.reset_cache()
    yield


@pytest.fixture(autouse=True)
def _reset_scan_limits():
    """Start every test with empty scan rate-limit and concurrency counters.

    The counters live in the process (``backend.app.scan_limits``), so without
    this a test that starts many scans would spend the next test's allowance.
    """
    from backend.app import scan_limits
    scan_limits.reset()
    yield
    scan_limits.reset()


def _install_postgrest(monkeypatch, rls: bool) -> FakePostgrest:
    from backend.app import supabase_client
    fake = FakePostgrest(rls=rls)
    monkeypatch.setattr(supabase_client.httpx, "Client", fake)
    return fake


@pytest.fixture
def supabase(monkeypatch):
    """Serve Supabase from the in-memory PostgREST double, with RLS on."""
    return _install_postgrest(monkeypatch, rls=True)


@pytest.fixture
def supabase_without_rls(monkeypatch):
    """The same double with RLS off, so the API's own ownership checks matter."""
    return _install_postgrest(monkeypatch, rls=False)
