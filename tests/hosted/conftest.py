"""Optional tests against a hosted Supabase project.

These run the real API against the real PostgREST and the real row level
security policies, with two real users signed in through Supabase Auth. They
are the only tests that prove the whole chain on Supabase itself; everything
else runs locally.

They are skipped unless a project is configured through the environment:

    SECURESCOPE_TEST_SUPABASE_URL        https://<project-ref>.supabase.co
    SECURESCOPE_TEST_SUPABASE_ANON_KEY   the project's anon (public) key
    SECURESCOPE_TEST_USER_A_EMAIL        an existing user of that project
    SECURESCOPE_TEST_USER_A_PASSWORD
    SECURESCOPE_TEST_USER_B_EMAIL        a second, unrelated user
    SECURESCOPE_TEST_USER_B_PASSWORD

The project must have ``supabase/migrations`` applied and must be disposable:
never point these tests at the production project. They create rows owned by
the two test users and delete those rows again. No service key is read or
used, so the tests can only touch what the two users already may touch.
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Callable, Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

REQUIRED_VARIABLES = (
    "SECURESCOPE_TEST_SUPABASE_URL",
    "SECURESCOPE_TEST_SUPABASE_ANON_KEY",
    "SECURESCOPE_TEST_USER_A_EMAIL",
    "SECURESCOPE_TEST_USER_A_PASSWORD",
    "SECURESCOPE_TEST_USER_B_EMAIL",
    "SECURESCOPE_TEST_USER_B_PASSWORD",
)


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _sign_in(url: str, anon_key: str, email: str, password: str) -> tuple[str, str]:
    """Sign in with a password and return the access token and the user id."""
    response = httpx.post(
        f"{url}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": anon_key},
        json={"email": email, "password": password},
        timeout=30.0,
    )
    if response.status_code != 200:
        pytest.fail(
            f"Supabase Auth answered {response.status_code} to the sign-in of "
            f"{email}. Check the test user's credentials and whether the "
            "project requires a confirmed email address."
        )
    body = response.json()
    return body["access_token"], body["user"]["id"]


@pytest.fixture(scope="session")
def hosted() -> SimpleNamespace:
    """The two signed-in users of the configured project."""
    missing = [name for name in REQUIRED_VARIABLES if not os.getenv(name)]
    if missing:
        pytest.skip(
            "hosted Supabase tests are not configured (missing "
            + ", ".join(missing)
            + "); see docs/TESTING.md"
        )

    url = os.environ["SECURESCOPE_TEST_SUPABASE_URL"].rstrip("/")
    anon_key = os.environ["SECURESCOPE_TEST_SUPABASE_ANON_KEY"]
    token_a, id_a = _sign_in(
        url,
        anon_key,
        os.environ["SECURESCOPE_TEST_USER_A_EMAIL"],
        os.environ["SECURESCOPE_TEST_USER_A_PASSWORD"],
    )
    token_b, id_b = _sign_in(
        url,
        anon_key,
        os.environ["SECURESCOPE_TEST_USER_B_EMAIL"],
        os.environ["SECURESCOPE_TEST_USER_B_PASSWORD"],
    )
    if id_a == id_b:
        pytest.fail("The two hosted test users must be different users.")
    return SimpleNamespace(
        url=url,
        anon_key=anon_key,
        id_a=id_a,
        id_b=id_b,
        token_a=token_a,
        token_b=token_b,
        headers_a=_headers(token_a),
        headers_b=_headers(token_b),
    )


@pytest.fixture(autouse=True)
def hosted_environment(monkeypatch, hosted: SimpleNamespace) -> Iterator[None]:
    """Point the API at the hosted project and verify its own tokens."""
    from backend.app import token_verification

    monkeypatch.setenv("SUPABASE_URL", hosted.url)
    monkeypatch.setenv("SUPABASE_ANON_KEY", hosted.anon_key)
    # The suite's default signing key is the test key; the hosted project
    # signs its tokens with its own keys, which the API loads from the project.
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    token_verification.reset_cache()
    try:
        yield
    finally:
        token_verification.reset_cache()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def cleanup(hosted: SimpleNamespace, client: TestClient) -> Iterator[Callable[[str, str, str], None]]:
    """Delete every row a test creates, as the user who owns it.

    Call ``cleanup(owner, kind, row_id)`` right after creating a row, with
    ``owner`` ``"a"`` or ``"b"`` and ``kind`` ``"project"``, ``"scan"`` or
    ``"job"``. Deleting a scan also deletes the jobs that produced it.
    """
    created: list[tuple[str, str, str]] = []

    def remember(owner: str, kind: str, row_id: str) -> None:
        assert owner in ("a", "b")
        assert kind in ("project", "scan", "job")
        created.append((owner, kind, row_id))

    yield remember

    for owner, kind, row_id in reversed(created):
        headers = hosted.headers_a if owner == "a" else hosted.headers_b
        path = {"project": f"/api/projects/{row_id}", "scan": f"/scans/{row_id}", "job": f"/jobs/{row_id}"}[kind]
        response = client.delete(path, headers=headers)
        assert response.status_code in (204, 404), (
            f"could not delete the {kind} {row_id} created by the test: "
            f"{response.status_code}"
        )
