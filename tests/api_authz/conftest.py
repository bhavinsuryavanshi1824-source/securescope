"""Fixtures for the API authorization tests.

Two signed-in users, A and B, each with an access token of their own. The
tokens are signed with the test key that ``tests/conftest.py`` publishes, and
the API verifies them the way it verifies a Supabase token, so "signed in as
A" and "signed in as B" are two independent sessions.

The data layer is the PostgREST double from ``tests/conftest.py``:

* ``supabase`` filters every request by the caller's token, as row level
  security does. Most tests use it: a row of another user never reaches the
  API, and the API answers 404.
* ``supabase_without_rls`` returns every row. It is used only to test the
  API's own ownership checks, which answer 403. What the database itself
  permits is tested in ``tests/db_rls`` against a real PostgreSQL server.
"""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from tests.support import create_token

USER_A = "user-a"
USER_B = "user-b"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def rls_data_layer(supabase):
    """Row level security on for every test in this suite.

    Without this a test that forgets to ask for a data layer would send real
    HTTP requests to ``SUPABASE_URL``. A module that tests the API's own
    checks overrides it with an autouse fixture that asks for
    ``supabase_without_rls``.
    """
    return supabase


@pytest.fixture
def token_a() -> str:
    return create_token({"sub": USER_A})


@pytest.fixture
def token_b() -> str:
    return create_token({"sub": USER_B})


@pytest.fixture
def headers_a(token_a: str) -> dict[str, str]:
    return auth(token_a)


@pytest.fixture
def headers_b(token_b: str) -> dict[str, str]:
    return auth(token_b)


@pytest.fixture
def admin_headers() -> dict[str, str]:
    """B's session with an ``admin`` role claim.

    Supabase Auth does not issue such a token; see docs/SECURITY.md.
    """
    return auth(create_token({"sub": USER_B, "role": "admin"}))
