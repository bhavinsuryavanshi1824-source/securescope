"""Limits on starting scans: request rate, active jobs, duplicates and slots.

Every refusal answers 429 and creates no job. The limits are described in
``backend.app.scan_limits``; they must not get in the way of ordinary use, so
the tests also cover a plain loopback scan and a scan repeated after the
first one finished.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.app import scan_limits
from backend.app.main import app
from backend.app.supabase_client import SupabaseError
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
def fake_nmap(monkeypatch):
    """Answer a real scan with one finding instead of running Nmap."""
    monkeypatch.setattr(
        "backend.app.jobs.run_nmap_scan",
        lambda target: [{"port": 23, "service": "TELNET", "encrypted": False}],
    )


def _active_job(supabase, **overrides):
    """Seed a job that is queued or running and was created just now."""
    row = {
        "owner_id": "user-123",
        "status": "queued",
        "scan_type": "demo",
        "target": "demo-target",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    row.update(overrides)
    return supabase.seed("jobs", **row)


# --- Request rate -----------------------------------------------------------


def test_scan_requests_are_rate_limited(supabase, user_token):
    for _ in range(scan_limits.SCAN_RATE_LIMIT):
        assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 202

    refused = client.post("/scans/demo", headers=_auth(user_token))

    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) >= 1
    assert "Too many scan requests" in refused.json()["detail"]
    # The refused request created nothing.
    assert len(supabase.tables["jobs"]) == scan_limits.SCAN_RATE_LIMIT


def test_the_rate_limit_is_counted_per_user(supabase, user_token, other_user_token):
    for _ in range(scan_limits.SCAN_RATE_LIMIT):
        client.post("/scans/demo", headers=_auth(user_token))

    assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 429
    assert client.post("/scans/demo", headers=_auth(other_user_token)).status_code == 202


def test_the_rate_limit_window_expires():
    for _ in range(scan_limits.SCAN_RATE_LIMIT):
        scan_limits.check_rate_limit("user-1", now=1000.0)

    with pytest.raises(scan_limits.RateLimitExceeded) as excinfo:
        scan_limits.check_rate_limit("user-1", now=1030.0)
    assert excinfo.value.retry_after == 30

    # A minute after the first request the window is empty again.
    scan_limits.check_rate_limit("user-1", now=1060.0)


def test_a_refused_target_does_not_spend_the_rate_limit(supabase, user_token, fake_nmap):
    for _ in range(scan_limits.SCAN_RATE_LIMIT + 5):
        refused = client.post(
            "/scans/real",
            json={"target": "192.168.1.10"},
            headers=_auth(user_token),
        )
        assert refused.status_code == 403

    accepted = client.post(
        "/scans/real",
        json={"target": "127.0.0.1"},
        headers=_auth(user_token),
    )

    assert accepted.status_code == 202
    assert supabase.tables["jobs"][0]["target"] == "127.0.0.1"


# --- Active scans per user --------------------------------------------------


def test_only_a_limited_number_of_scans_may_be_active(supabase, user_token):
    # Two real scans, so the refusal is about the count and not a duplicate.
    _active_job(supabase, scan_type="real", target="127.0.0.1")
    _active_job(supabase, scan_type="real", target="::1")

    refused = client.post("/scans/demo", headers=_auth(user_token))

    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) >= 1
    assert "scans in progress" in refused.json()["detail"]
    assert len(supabase.tables["jobs"]) == 2


def test_a_running_scan_counts_as_active(supabase, user_token):
    started = datetime.now(timezone.utc).isoformat()
    _active_job(supabase, status="running", scan_type="real", target="127.0.0.1", started_at=started)
    _active_job(supabase, status="running", scan_type="real", target="::1", started_at=started)

    assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 429


def test_active_scans_of_other_users_do_not_count(supabase, user_token):
    _active_job(supabase, owner_id="user-2")
    _active_job(supabase, owner_id="user-2", scan_type="real", target="127.0.0.1")

    assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 202


def test_active_scans_of_other_users_do_not_count_without_rls(
    supabase_without_rls, user_token
):
    _active_job(supabase_without_rls, owner_id="user-2")
    _active_job(
        supabase_without_rls,
        owner_id="user-2",
        scan_type="real",
        target="127.0.0.1",
    )

    assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 202


def test_finished_scans_do_not_count_as_active(supabase, user_token):
    _active_job(supabase, status="completed")
    _active_job(supabase, status="failed", scan_type="real", target="127.0.0.1")

    assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 202


def test_stale_jobs_do_not_block_new_scans(supabase, user_token):
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    _active_job(supabase, created_at=old)
    _active_job(supabase, scan_type="real", target="127.0.0.1", created_at=old)

    accepted = client.post("/scans/demo", headers=_auth(user_token))

    assert accepted.status_code == 202
    stale = [
        job for job in supabase.tables["jobs"] if job["id"] != accepted.json()["id"]
    ]
    assert [job["status"] for job in stale] == ["failed", "failed"]
    assert all("never started" in job["error"] for job in stale)


# --- Duplicates -------------------------------------------------------------


def test_an_identical_scan_is_refused_while_one_is_active(supabase, user_token):
    _active_job(supabase)

    refused = client.post("/scans/demo", headers=_auth(user_token))

    assert refused.status_code == 429
    assert "identical" in refused.json()["detail"]
    assert len(supabase.tables["jobs"]) == 1


def test_a_scan_of_another_kind_or_project_is_not_a_duplicate(
    supabase, user_token, fake_nmap
):
    project = client.post(
        "/api/projects/",
        json={"name": "Lab"},
        headers=_auth(user_token),
    ).json()
    _active_job(supabase)

    same_project = client.post(
        "/scans/demo",
        json={"project_id": project["id"]},
        headers=_auth(user_token),
    )
    other_kind = client.post(
        "/scans/real",
        json={"target": "127.0.0.1"},
        headers=_auth(user_token),
    )

    assert same_project.status_code == 202
    assert other_kind.status_code == 202


def test_the_same_scan_may_be_repeated_once_the_first_one_finished(supabase, user_token):
    first = client.post("/scans/demo", headers=_auth(user_token))
    second = client.post("/scans/demo", headers=_auth(user_token))

    assert first.status_code == 202
    assert second.status_code == 202
    assert second.json()["id"] != first.json()["id"]
    assert len(supabase.tables["jobs"]) == 2


# --- Process-wide slots -----------------------------------------------------


def test_the_process_wide_limit_refuses_further_scans(supabase, user_token, monkeypatch):
    monkeypatch.setattr(scan_limits, "MAX_ACTIVE_SCANS_TOTAL", 1)
    # A worker that never returns keeps the only slot taken.
    monkeypatch.setattr("backend.app.jobs.run_scan_job", lambda *args: None)

    first = client.post("/scans/demo", headers=_auth(user_token))
    second = client.post("/scans/demo", headers=_auth(user_token))

    assert first.status_code == 202
    assert second.status_code == 429
    assert "busy" in second.json()["detail"]
    assert len(supabase.tables["jobs"]) == 1


def test_the_slot_is_released_when_a_scan_finishes(supabase, user_token):
    assert client.post("/scans/demo", headers=_auth(user_token)).status_code == 202

    assert scan_limits.active_total() == 0


def test_the_slot_is_released_when_a_scan_fails(supabase, user_token, monkeypatch):
    def missing_nmap(target):
        raise RuntimeError("Nmap was not found. Install Nmap or configure its PATH.")

    monkeypatch.setattr("backend.app.jobs.run_nmap_scan", missing_nmap)

    response = client.post(
        "/scans/real",
        json={"target": "127.0.0.1"},
        headers=_auth(user_token),
    )

    assert response.status_code == 202
    assert scan_limits.active_total() == 0


def test_the_slot_is_released_when_the_job_cannot_be_created(
    supabase, user_token, monkeypatch
):
    def unreachable(payload, token):
        raise SupabaseError("Unable to reach Supabase.", status_code=502)

    monkeypatch.setattr("backend.app.jobs.insert_job", unreachable)

    response = client.post("/scans/demo", headers=_auth(user_token))

    assert response.status_code == 502
    assert scan_limits.active_total() == 0
