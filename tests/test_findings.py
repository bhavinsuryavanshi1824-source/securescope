"""Findings API tests: the router is mounted and respects scan ownership."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from tests.test_jwt_verification import create_token

client = TestClient(app)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user_token():
    return create_token()


@pytest.fixture
def other_user_token():
    return create_token(payload_overrides={"sub": "user-2"})


@pytest.fixture
def scan(supabase, user_token):
    queued = client.post("/scans/demo", headers=_auth(user_token)).json()
    job = client.get(f"/jobs/{queued['id']}", headers=_auth(user_token)).json()
    return job["scan_id"]


def test_findings_are_listed_for_the_scan_owner(supabase, scan, user_token):
    response = client.get(f"/scans/{scan}/findings/", headers=_auth(user_token))

    assert response.status_code == 200
    findings = response.json()
    assert [finding["port"] for finding in findings] == [80, 443]
    assert findings[0]["risk_level"] == "LOW"
    assert findings[0]["risk_score"] == 1
    assert findings[0]["priority"] == "P3"
    assert findings[0]["explanation"]
    assert findings[0]["remediation"]
    assert findings[0]["reasons"]


def test_findings_answer_without_the_trailing_slash(supabase, scan, user_token):
    response = client.get(f"/scans/{scan}/findings", headers=_auth(user_token), follow_redirects=False)

    assert response.status_code == 200
    assert [finding["port"] for finding in response.json()] == [80, 443]


def test_single_finding_is_returned_by_index(supabase, scan, user_token):
    first = client.get(f"/scans/{scan}/findings/0", headers=_auth(user_token))
    missing = client.get(f"/scans/{scan}/findings/5", headers=_auth(user_token))
    negative = client.get(f"/scans/{scan}/findings/-1", headers=_auth(user_token))

    assert first.status_code == 200
    assert first.json()["port"] == 80
    assert missing.status_code == 404
    assert negative.status_code == 404


def test_findings_require_authentication(supabase, scan):
    assert client.get(f"/scans/{scan}/findings/").status_code == 401
    assert client.get(f"/scans/{scan}/findings/0").status_code == 401


def test_findings_of_another_user_are_not_available(supabase, scan, other_user_token):
    assert client.get(f"/scans/{scan}/findings/", headers=_auth(other_user_token)).status_code == 404
    assert client.get(f"/scans/{scan}/findings/0", headers=_auth(other_user_token)).status_code == 404


def test_findings_of_another_user_are_forbidden_without_rls(supabase_without_rls, user_token, other_user_token):
    queued = client.post("/scans/demo", headers=_auth(user_token)).json()
    scan_id = client.get(f"/jobs/{queued['id']}", headers=_auth(user_token)).json()["scan_id"]

    assert client.get(f"/scans/{scan_id}/findings/", headers=_auth(other_user_token)).status_code == 403


def test_findings_of_unknown_scan_are_not_found(supabase, user_token):
    assert client.get("/scans/999/findings/", headers=_auth(user_token)).status_code == 404


def test_malformed_findings_do_not_break_the_endpoint(supabase, user_token):
    scan = supabase.seed("scans", owner_id="user-123", target="t", findings={"not": "a list"})

    response = client.get(f"/scans/{scan['id']}/findings/", headers=_auth(user_token))

    assert response.status_code == 200
    assert response.json() == []
