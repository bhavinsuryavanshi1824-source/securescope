"""Scan workflow tests: queued jobs, persisted results, projects and ownership."""

import pytest
from fastapi.testclient import TestClient

from backend.app.jobs import run_scan_job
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


def _run_demo_scan(token, **body):
    """Queue a demo scan and return its job as the worker left it."""
    response = client.post("/scans/demo", json=body or None, headers=_auth(token))
    assert response.status_code == 202
    queued = response.json()
    assert queued["status"] == "queued"
    finished = client.get(f"/jobs/{queued['id']}", headers=_auth(token))
    assert finished.status_code == 200
    return finished.json()


def _finished_job(token, queued):
    finished = client.get(f"/jobs/{queued['id']}", headers=_auth(token))
    assert finished.status_code == 200
    return finished.json()


def test_demo_scan_is_queued_and_completed(supabase, user_token):
    job = _run_demo_scan(user_token)

    assert job["status"] == "completed"
    assert job["scan_type"] == "demo"
    assert job["target"] == "demo-target"
    assert job["owner_id"] == "user-123"

    scan = client.get(f"/scans/{job['scan_id']}", headers=_auth(user_token)).json()

    assert scan["target"] == "demo-target"
    assert scan["owner_id"] == "user-123"
    assert scan["project_id"] is None
    assert scan["summary"] == {"total_findings": 2, "high": 0, "medium": 0, "low": 1, "info": 1}

    http, https = scan["findings"]
    assert (http["port"], http["service"], http["encrypted"]) == (80, "http", False)
    assert http["risk_level"] == "LOW"
    assert http["risk_score"] == 1
    assert http["priority"] == "P3"
    assert http["explanation"] and http["remediation"]
    assert (https["port"], https["encrypted"], https["risk_level"]) == (443, True, "INFO")


def test_job_status_transitions_are_written_in_order(supabase, user_token):
    _run_demo_scan(user_token)

    job_writes = [
        request
        for request in supabase.requests
        if request["url"].endswith("/jobs") and request["method"] in {"POST", "PATCH"}
    ]

    assert [request["method"] for request in job_writes] == ["POST", "PATCH", "PATCH"]
    assert job_writes[0]["json"]["status"] == "queued"
    assert job_writes[1]["json"]["status"] == "running"
    assert job_writes[1]["json"]["started_at"]
    assert job_writes[2]["json"]["status"] == "completed"
    assert job_writes[2]["json"]["finished_at"]
    assert job_writes[2]["json"]["scan_id"] == supabase.tables["scans"][0]["id"]


def test_real_scan_result_is_persisted(supabase, user_token, monkeypatch):
    monkeypatch.setattr(
        "backend.app.jobs.run_nmap_scan",
        lambda target: [{"port": 23, "service": "TELNET", "encrypted": False}],
    )

    response = client.post(
        "/scans/real",
        json={"target": "127.0.0.1"},
        headers=_auth(user_token),
    )
    assert response.status_code == 202
    job = _finished_job(user_token, response.json())
    assert job["status"] == "completed"
    assert job["scan_type"] == "real"

    scan = client.get(f"/scans/{job['scan_id']}", headers=_auth(user_token)).json()

    assert scan["target"] == "127.0.0.1"
    assert scan["findings"][0]["risk_level"] == "HIGH"
    assert scan["findings"][0]["risk_score"] == 4
    assert scan["findings"][0]["priority"] == "P1"
    assert scan["summary"]["high"] == 1


def test_failed_scan_marks_the_job_failed(supabase, user_token, monkeypatch):
    def missing_nmap(target):
        raise RuntimeError("Nmap was not found. Install Nmap or configure its PATH.")

    monkeypatch.setattr("backend.app.jobs.run_nmap_scan", missing_nmap)

    response = client.post(
        "/scans/real",
        json={"target": "127.0.0.1"},
        headers=_auth(user_token),
    )

    assert response.status_code == 202
    job = _finished_job(user_token, response.json())
    assert job["status"] == "failed"
    assert "Nmap" in job["error"]
    assert job["scan_id"] is None
    assert job["finished_at"]
    assert supabase.tables["scans"] == []


def test_real_scan_rejects_targets_that_are_not_loopback(supabase, user_token):
    outside = client.post(
        "/scans/real",
        json={"target": "192.168.1.10"},
        headers=_auth(user_token),
    )
    invalid = client.post(
        "/scans/real",
        json={"target": "not-an-ip"},
        headers=_auth(user_token),
    )

    assert outside.status_code == 403
    assert invalid.status_code == 400
    assert supabase.tables["jobs"] == []


def test_worker_refuses_a_non_loopback_job(supabase, user_token, monkeypatch):
    def must_not_run(target):
        raise AssertionError("nmap must not run against a non-loopback target")

    monkeypatch.setattr("backend.app.jobs.run_nmap_scan", must_not_run)
    job = supabase.seed(
        "jobs",
        owner_id="user-123",
        status="queued",
        scan_type="real",
        target="192.168.1.10",
    )

    run_scan_job(job["id"], "real", "192.168.1.10", None, user_token)

    assert supabase.tables["jobs"][0]["status"] == "failed"
    assert "restricted to 127.0.0.1" in supabase.tables["jobs"][0]["error"]
    assert supabase.tables["scans"] == []


def test_scan_can_be_associated_with_a_project(supabase, user_token):
    project = client.post(
        "/api/projects/",
        json={"name": "Lab"},
        headers=_auth(user_token),
    ).json()

    job = _run_demo_scan(user_token, project_id=project["id"])
    scan = client.get(f"/scans/{job['scan_id']}", headers=_auth(user_token)).json()

    assert scan["project_id"] == project["id"]
    assert job["project_id"] == project["id"]

    in_project = client.get(
        "/scans/",
        params={"project_id": project["id"]},
        headers=_auth(user_token),
    ).json()
    other_project = client.get(
        "/scans/",
        params={"project_id": "some-other-project"},
        headers=_auth(user_token),
    ).json()
    assert [item["id"] for item in in_project] == [scan["id"]]
    assert other_project == []


def test_scan_list_answers_without_the_trailing_slash(supabase, user_token):
    scan_id = _run_demo_scan(user_token)["scan_id"]

    response = client.get("/scans", headers=_auth(user_token), follow_redirects=False)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [scan_id]


def test_scans_are_listed_newest_first(supabase, user_token):
    # Primary keys are random UUIDs, so only created_at can order the history.
    older = _run_demo_scan(user_token)["scan_id"]
    newer = _run_demo_scan(user_token)["scan_id"]

    listed = client.get("/scans/", headers=_auth(user_token)).json()

    assert [item["id"] for item in listed] == [newer, older]


def test_scan_for_unknown_project_is_rejected(supabase, user_token):
    response = client.post(
        "/scans/demo",
        json={"project_id": "missing"},
        headers=_auth(user_token),
    )

    assert response.status_code == 404
    assert supabase.tables["jobs"] == []


def test_scan_can_be_moved_to_a_project_and_deleted(supabase, user_token):
    project = client.post(
        "/api/projects/",
        json={"name": "Lab"},
        headers=_auth(user_token),
    ).json()
    scan_id = _run_demo_scan(user_token)["scan_id"]

    moved = client.patch(
        f"/scans/{scan_id}",
        json={"project_id": project["id"]},
        headers=_auth(user_token),
    )
    unsupported = client.patch(
        f"/scans/{scan_id}",
        json={"findings": []},
        headers=_auth(user_token),
    )
    deleted = client.delete(f"/scans/{scan_id}", headers=_auth(user_token))

    assert moved.status_code == 200
    assert moved.json()["project_id"] == project["id"]
    assert unsupported.status_code == 400
    assert deleted.status_code == 204
    assert client.get(f"/scans/{scan_id}", headers=_auth(user_token)).status_code == 404
    # The job that produced the scan is removed with it.
    assert supabase.tables["jobs"] == []


def test_scans_are_not_visible_to_other_users(supabase, user_token, other_user_token):
    scan_id = _run_demo_scan(user_token)["scan_id"]

    assert client.get("/scans/", headers=_auth(other_user_token)).json() == []
    assert client.get(f"/scans/{scan_id}", headers=_auth(other_user_token)).status_code == 404
    assert client.get(f"/scans/{scan_id}/findings/", headers=_auth(other_user_token)).status_code == 404
    assert client.get(f"/scans/{scan_id}/report.csv", headers=_auth(other_user_token)).status_code == 404
    assert client.delete(f"/scans/{scan_id}", headers=_auth(other_user_token)).status_code == 404
    assert len(supabase.tables["scans"]) == 1


def test_ownership_is_enforced_without_rls(supabase_without_rls, user_token, other_user_token):
    scan_id = _run_demo_scan(user_token)["scan_id"]

    assert client.get("/scans/", headers=_auth(other_user_token)).json() == []
    assert client.get(f"/scans/{scan_id}", headers=_auth(other_user_token)).status_code == 403
    assert client.get(f"/scans/{scan_id}/findings/", headers=_auth(other_user_token)).status_code == 403
    assert client.get(f"/scans/{scan_id}/report.pdf", headers=_auth(other_user_token)).status_code == 403
    assert client.delete(f"/scans/{scan_id}", headers=_auth(other_user_token)).status_code == 403
    assert len(supabase_without_rls.tables["scans"]) == 1


def test_scans_require_authentication(supabase):
    assert client.get("/scans/").status_code == 401
    assert client.post("/scans/demo").status_code == 401
    assert client.post("/scans/real", json={"target": "127.0.0.1"}).status_code == 401
    assert client.get("/scans/1").status_code == 401
