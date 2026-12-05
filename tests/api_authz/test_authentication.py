"""Who may call the API at all.

Every route that reads or writes data needs a valid access token. A request
without one, or with one that does not verify, is answered with 401 before any
row is touched. The only public routes are the root and the health check.
"""

from __future__ import annotations

import os
import time

import jwt
import pytest

from tests.support import TEST_KEY_ID, TEST_SECRET, create_token

# method, path, JSON body
PROTECTED_ROUTES = [
    ("GET", "/api/projects", None),
    ("POST", "/api/projects", {"name": "New"}),
    ("GET", "/api/projects/any-id", None),
    ("PATCH", "/api/projects/any-id", {"name": "New"}),
    ("DELETE", "/api/projects/any-id", None),
    ("GET", "/scans", None),
    ("GET", "/scans/any-id", None),
    ("PATCH", "/scans/any-id", {"target": "127.0.0.1"}),
    ("DELETE", "/scans/any-id", None),
    ("POST", "/scans/demo", {}),
    ("POST", "/scans/real", {"target": "127.0.0.1"}),
    ("GET", "/scans/any-id/findings", None),
    ("GET", "/scans/any-id/findings/0", None),
    ("GET", "/scans/any-id/report.csv", None),
    ("GET", "/scans/any-id/report.pdf", None),
    ("GET", "/jobs", None),
    ("GET", "/jobs/any-id", None),
    ("GET", "/jobs/status/any-id", None),
    ("DELETE", "/jobs/any-id", None),
    ("GET", "/api/leon/status", None),
    ("GET", "/api/leon/conversation", None),
]


def _signed_with_another_secret(kid: str) -> str:
    return jwt.encode(
        {
            "sub": "user-a",
            "aud": os.environ["SUPABASE_ANON_KEY"],
            "iss": f"{os.environ['SUPABASE_URL']}/auth/v1",
            "exp": int(time.time()) + 3600,
        },
        "another-secret-of-at-least-32-bytes",
        algorithm="HS256",
        headers={"kid": kid},
    )


def _without_subject() -> str:
    return jwt.encode(
        {
            "aud": os.environ["SUPABASE_ANON_KEY"],
            "iss": f"{os.environ['SUPABASE_URL']}/auth/v1",
            "exp": int(time.time()) + 3600,
        },
        TEST_SECRET,
        algorithm="HS256",
        headers={"kid": TEST_KEY_ID},
    )


@pytest.mark.parametrize(
    "method, path, body",
    PROTECTED_ROUTES,
    ids=[f"{method} {path}" for method, path, _ in PROTECTED_ROUTES],
)
def test_a_request_without_a_token_is_refused(client, supabase, method, path, body):
    response = client.request(method, path, json=body)

    assert response.status_code == 401
    assert supabase.requests == []


@pytest.mark.parametrize(
    "method, path, body",
    PROTECTED_ROUTES,
    ids=[f"{method} {path}" for method, path, _ in PROTECTED_ROUTES],
)
def test_a_token_that_does_not_verify_is_refused(client, supabase, method, path, body):
    response = client.request(
        method,
        path,
        json=body,
        headers={"Authorization": "Bearer not-a-jwt"},
    )

    assert response.status_code == 401
    assert supabase.requests == []


def test_an_authorization_header_that_is_not_a_bearer_token_is_refused(client, supabase):
    response = client.get("/api/projects", headers={"Authorization": "Basic dXNlcjpwYXNz"})

    assert response.status_code == 401
    assert supabase.requests == []


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("", id="empty"),
        pytest.param("not-a-jwt", id="not-a-jwt"),
        pytest.param(_signed_with_another_secret(TEST_KEY_ID), id="wrong-signature"),
        pytest.param(_signed_with_another_secret("another-key"), id="wrong-signature-unknown-key"),
        pytest.param(_without_subject(), id="no-subject"),
        pytest.param(create_token(expired=True), id="expired"),
        pytest.param(create_token(wrong_aud=True), id="wrong-audience"),
        pytest.param(create_token(wrong_iss=True), id="wrong-issuer"),
    ],
)
def test_an_invalid_token_is_refused(client, supabase, token):
    response = client.get("/api/projects", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert supabase.requests == []


def test_a_token_without_a_subject_is_refused(client, supabase):
    response = client.get("/api/projects", headers={"Authorization": f"Bearer {_without_subject()}"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Token missing 'sub' claim"}
    assert supabase.requests == []


def test_the_root_and_the_health_check_need_no_token(client, supabase):
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "healthy"}
    assert supabase.requests == []
