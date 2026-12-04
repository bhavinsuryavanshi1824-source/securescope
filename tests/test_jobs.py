"""Job API tests: the status comes from Supabase and is owned by the worker."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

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
def admin_token():
    return create_token(payload_overrides={"sub": "admin-1", "role": "admin"})


def _job(supabase, **overrides):
    row = {
        "owner_id": "user-123",
        "status": "queued",
        "scan_type": "demo",
        "target": "demo-target",
    }
    row.update(overrides)
    return supabase.seed("jobs", **row)


def test_jobs_are_listed_and_retrieved(supabase, user_token):
    job = _job(supabase)

    listed = client.get("/jobs/", headers=_auth(user_token))
    fetched = client.get(f"/jobs/{job['id']}", headers=_auth(user_token))

    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [job["id"]]
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "queued"


def test_job_list_answers_without_the_trailing_slash(supabase, user_token):
    job = _job(supabase)

    response = client.get("/jobs", headers=_auth(user_token), follow_redirects=False)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [job["id"]]


def test_jobs_are_listed_newest_first(supabase, user_token):
    # Primary keys are random UUIDs, so only created_at can order the list.
    older = _job(supabase)
    newer = _job(supabase)

    listed = client.get("/jobs/", headers=_auth(user_token)).json()

    assert [item["id"] for item in listed] == [newer["id"], older["id"]]


def test_job_status_endpoint_reads_supabase(supabase, user_token):
    job = _job(supabase, status="completed", scan_id=7)

    response = client.get(f"/jobs/status/{job['id']}", headers=_auth(user_token))

    assert response.status_code == 200
    assert response.json() == {
        "job_id": job["id"],
        "status": "completed",
        "scan_id": 7,
        "error": None,
        "started_at": None,
        "finished_at": None,
    }


def test_unknown_job_is_not_found(supabase, user_token):
    assert client.get("/jobs/999", headers=_auth(user_token)).status_code == 404
    assert client.get("/jobs/status/999", headers=_auth(user_token)).status_code == 404


def test_jobs_are_not_visible_to_other_users(supabase, user_token, other_user_token):
    job = _job(supabase)

    assert client.get("/jobs/", headers=_auth(other_user_token)).json() == []
    assert client.get(f"/jobs/{job['id']}", headers=_auth(other_user_token)).status_code == 404
    assert client.delete(f"/jobs/{job['id']}", headers=_auth(other_user_token)).status_code == 404


def test_ownership_is_enforced_without_rls(supabase_without_rls, user_token, other_user_token):
    job = _job(supabase_without_rls)

    assert client.get("/jobs/", headers=_auth(other_user_token)).json() == []
    assert client.get(f"/jobs/{job['id']}", headers=_auth(other_user_token)).status_code == 403
    assert client.delete(f"/jobs/{job['id']}", headers=_auth(other_user_token)).status_code == 403
    assert supabase_without_rls.tables["jobs"][0]["status"] == "queued"


def test_admin_may_view_another_users_job(supabase_without_rls, user_token, admin_token):
    job = _job(supabase_without_rls)

    response = client.get(f"/jobs/{job['id']}", headers=_auth(admin_token))

    assert response.status_code == 200
    assert response.json()["owner_id"] == "user-123"


def test_clients_cannot_create_or_fake_jobs(supabase, user_token):
    job = _job(supabase)

    created = client.post(
        "/jobs/",
        json={"scan_id": 1, "status": "running"},
        headers=_auth(user_token),
    )
    patched = client.patch(
        f"/jobs/{job['id']}",
        json={"status": "running"},
        headers=_auth(user_token),
    )

    assert created.status_code == 405
    assert patched.status_code == 405
    assert supabase.tables["jobs"][0]["status"] == "queued"


def test_stale_running_job_is_reported_as_failed(supabase, user_token):
    started = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    _job(supabase, status="running", started_at=started)

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert jobs[0]["status"] == "failed"
    assert "worker" in jobs[0]["error"]
    assert supabase.tables["jobs"][0]["status"] == "failed"


def test_recent_running_job_is_left_alone(supabase, user_token):
    _job(supabase, status="running", started_at=datetime.now(timezone.utc).isoformat())

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert jobs[0]["status"] == "running"
    assert supabase.tables["jobs"][0]["status"] == "running"


def test_stale_queued_job_is_reported_as_failed(supabase, user_token):
    created = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    _job(supabase, created_at=created)

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert jobs[0]["status"] == "failed"
    assert "never started" in jobs[0]["error"]
    assert jobs[0]["finished_at"]
    assert supabase.tables["jobs"][0]["status"] == "failed"


def test_recent_queued_job_is_left_alone(supabase, user_token):
    _job(supabase, created_at=datetime.now(timezone.utc).isoformat())

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert jobs[0]["status"] == "queued"
    assert supabase.tables["jobs"][0]["status"] == "queued"


def test_finished_jobs_are_never_marked_stale(supabase, user_token):
    old = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
    completed = _job(
        supabase,
        status="completed",
        created_at=old,
        started_at=old,
        finished_at=old,
        scan_id=7,
    )
    failed = _job(
        supabase,
        status="failed",
        created_at=old,
        started_at=old,
        finished_at=old,
        error="Nmap was not found.",
    )

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert {job["id"]: job["status"] for job in jobs} == {
        completed["id"]: "completed",
        failed["id"]: "failed",
    }
    assert {job["id"]: job["error"] for job in jobs}[failed["id"]] == "Nmap was not found."
    # Neither finished job was rewritten.
    assert len(supabase.requests) == 1


def test_running_job_without_a_start_time_ages_from_its_creation(supabase, user_token):
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    _job(supabase, status="running", started_at=None, created_at=old)

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert jobs[0]["status"] == "failed"
    assert "worker" in jobs[0]["error"]


def test_job_without_a_usable_timestamp_is_not_judged(supabase, user_token):
    _job(supabase, status="queued", created_at=None)
    _job(supabase, status="running", started_at=None, created_at=None)

    jobs = client.get("/jobs/", headers=_auth(user_token)).json()

    assert sorted(job["status"] for job in jobs) == ["queued", "running"]
    assert len(supabase.requests) == 1


def test_job_can_be_deleted(supabase, user_token):
    job = _job(supabase)

    assert client.delete(f"/jobs/{job['id']}", headers=_auth(user_token)).status_code == 204
    assert client.get(f"/jobs/{job['id']}", headers=_auth(user_token)).status_code == 404


def test_jobs_require_authentication(supabase):
    assert client.get("/jobs/").status_code == 401
    assert client.get("/jobs/status/1").status_code == 401


def test_job_listing_reports_a_supabase_failure(monkeypatch, user_token):
    def unreachable(token):
        raise SupabaseError("Unable to reach Supabase.", status_code=502)

    monkeypatch.setattr("backend.app.jobs.select_jobs", unreachable)

    response = client.get("/jobs/", headers=_auth(user_token))

    assert response.status_code == 502
    assert response.json() == {"detail": "Unable to reach Supabase."}
