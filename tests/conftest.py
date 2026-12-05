import os, json, pathlib
from jose.utils import base64url_encode

# The suites that run by default must never reach a real Supabase project,
# whatever is exported in the shell or written in .env, so these three
# variables are replaced rather than defaulted. tests/hosted sets its own
# project's values for the duration of its own tests.
os.environ["SUPABASE_URL"] = "https://example.supabase.co"
os.environ["SUPABASE_ANON_KEY"] = "example-anon-key"
os.environ["SUPABASE_JWKS"] = json.dumps({
    "keys": [{"kty": "oct", "k": base64url_encode(b"test-secret-key").decode(), "alg": "HS256", "kid": "test-key"}]
})
# No test in the default suites may hold a service key.
os.environ.pop("SUPABASE_SERVICE_KEY", None)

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


def pytest_collection_modifyitems(config, items):
    """Give every test the marker of the suite it belongs to.

    The suites are directories: ``tests/unit``, ``tests/api_authz``,
    ``tests/db_rls`` and ``tests/hosted`` (see ``pytest.ini``).
    """
    for item in items:
        parts = pathlib.Path(str(item.path)).parts
        for suite in ("unit", "api_authz", "db_rls", "hosted"):
            if suite in parts:
                item.add_marker(getattr(pytest.mark, suite))
                break
