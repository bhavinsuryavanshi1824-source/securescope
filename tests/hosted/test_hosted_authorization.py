"""Two real users against a real Supabase project.

The flows are the ones ``tests/api_authz`` runs against the local double; here
every request goes through Supabase Auth, PostgREST and the policies the
migrations created. The project is configured as described in ``conftest.py``;
without it every test here is skipped.
"""

from __future__ import annotations

from tests.api_authz.support import create_project, run_demo_scan


def _ids(rows) -> list[str]:
    return [row["id"] for row in rows]


def test_each_user_sees_only_their_own_projects(hosted, client, cleanup):
    project_a = create_project(client, hosted.headers_a, "Hosted project A")
    cleanup("a", "project", project_a["id"])
    project_b = create_project(client, hosted.headers_b, "Hosted project B")
    cleanup("b", "project", project_b["id"])

    listed_a = _ids(client.get("/api/projects", headers=hosted.headers_a).json())
    listed_b = _ids(client.get("/api/projects", headers=hosted.headers_b).json())

    assert project_a["owner_id"] == hosted.id_a
    assert project_b["owner_id"] == hosted.id_b
    assert project_a["id"] in listed_a
    assert project_b["id"] not in listed_a
    assert project_b["id"] in listed_b
    assert project_a["id"] not in listed_b


def test_a_user_cannot_read_change_or_delete_another_users_project(hosted, client, cleanup):
    project_a = create_project(client, hosted.headers_a, "Hosted project A")
    cleanup("a", "project", project_a["id"])
    path = f"/api/projects/{project_a['id']}"

    read = client.get(path, headers=hosted.headers_b)
    changed = client.patch(path, json={"name": "Taken"}, headers=hosted.headers_b)
    deleted = client.delete(path, headers=hosted.headers_b)

    assert read.status_code == 404
    assert changed.status_code == 404
    assert deleted.status_code == 404
    kept = client.get(path, headers=hosted.headers_a)
    assert kept.status_code == 200
    assert kept.json()["name"] == "Hosted project A"


def test_a_user_can_read_change_and_delete_their_own_project(hosted, client, cleanup):
    project_a = create_project(client, hosted.headers_a, "Hosted project A")
    cleanup("a", "project", project_a["id"])
    path = f"/api/projects/{project_a['id']}"

    changed = client.patch(path, json={"name": "Hosted project A renamed"}, headers=hosted.headers_a)
    deleted = client.delete(path, headers=hosted.headers_a)

    assert changed.status_code == 200
    assert changed.json()["name"] == "Hosted project A renamed"
    assert deleted.status_code == 204
    assert client.get(path, headers=hosted.headers_a).status_code == 404


def test_each_user_sees_only_their_own_scans_and_jobs(hosted, client, cleanup):
    job_a = run_demo_scan(client, hosted.headers_a)
    cleanup("a", "scan", job_a["scan_id"])
    job_b = run_demo_scan(client, hosted.headers_b)
    cleanup("b", "scan", job_b["scan_id"])

    scans_a = _ids(client.get("/scans", headers=hosted.headers_a).json())
    scans_b = _ids(client.get("/scans", headers=hosted.headers_b).json())
    jobs_a = _ids(client.get("/jobs", headers=hosted.headers_a).json())
    jobs_b = _ids(client.get("/jobs", headers=hosted.headers_b).json())

    assert job_a["owner_id"] == hosted.id_a
    assert job_b["owner_id"] == hosted.id_b
    assert job_a["scan_id"] in scans_a and job_b["scan_id"] not in scans_a
    assert job_b["scan_id"] in scans_b and job_a["scan_id"] not in scans_b
    assert job_a["id"] in jobs_a and job_b["id"] not in jobs_a
    assert job_b["id"] in jobs_b and job_a["id"] not in jobs_b


def test_a_user_cannot_read_change_or_delete_another_users_scan_or_job(hosted, client, cleanup):
    job_a = run_demo_scan(client, hosted.headers_a)
    cleanup("a", "scan", job_a["scan_id"])
    scan_id = job_a["scan_id"]

    for method, path, body in (
        ("GET", f"/scans/{scan_id}", None),
        ("GET", f"/scans/{scan_id}/findings", None),
        ("GET", f"/scans/{scan_id}/findings/0", None),
        ("GET", f"/scans/{scan_id}/report.csv", None),
        ("GET", f"/scans/{scan_id}/report.pdf", None),
        ("PATCH", f"/scans/{scan_id}", {"target": "10.0.0.1"}),
        ("DELETE", f"/scans/{scan_id}", None),
        ("GET", f"/jobs/{job_a['id']}", None),
        ("GET", f"/jobs/status/{job_a['id']}", None),
        ("DELETE", f"/jobs/{job_a['id']}", None),
    ):
        refused = client.request(method, path, json=body, headers=hosted.headers_b)
        assert refused.status_code == 404, f"{method} {path} answered {refused.status_code}"

    kept = client.get(f"/scans/{scan_id}", headers=hosted.headers_a)
    assert kept.status_code == 200
    assert kept.json()["target"] == "demo-target"
    assert client.get(f"/jobs/{job_a['id']}", headers=hosted.headers_a).status_code == 200


def test_a_user_can_read_their_own_scan_findings_and_reports(hosted, client, cleanup):
    job_a = run_demo_scan(client, hosted.headers_a)
    cleanup("a", "scan", job_a["scan_id"])
    scan_id = job_a["scan_id"]

    scan = client.get(f"/scans/{scan_id}", headers=hosted.headers_a)
    findings = client.get(f"/scans/{scan_id}/findings", headers=hosted.headers_a)
    csv_report = client.get(f"/scans/{scan_id}/report.csv", headers=hosted.headers_a)
    pdf_report = client.get(f"/scans/{scan_id}/report.pdf", headers=hosted.headers_a)

    assert scan.status_code == 200
    assert scan.json()["owner_id"] == hosted.id_a
    assert len(findings.json()) == 2
    assert csv_report.status_code == 200
    assert pdf_report.status_code == 200


def test_a_user_can_attach_a_scan_to_their_own_project(hosted, client, cleanup):
    project_a = create_project(client, hosted.headers_a, "Hosted project A")
    cleanup("a", "project", project_a["id"])

    job = run_demo_scan(client, hosted.headers_a, project_id=project_a["id"])
    cleanup("a", "scan", job["scan_id"])

    assert job["project_id"] == project_a["id"]
    scan = client.get(f"/scans/{job['scan_id']}", headers=hosted.headers_a)
    assert scan.status_code == 200
    assert scan.json()["project_id"] == project_a["id"]


def test_a_user_cannot_attach_a_scan_to_another_users_project(hosted, client, cleanup):
    project_a = create_project(client, hosted.headers_a, "Hosted project A")
    cleanup("a", "project", project_a["id"])
    jobs_before = _ids(client.get("/jobs", headers=hosted.headers_b).json())

    refused = client.post(
        "/scans/demo",
        json={"project_id": project_a["id"]},
        headers=hosted.headers_b,
    )

    assert refused.status_code == 404
    assert _ids(client.get("/jobs", headers=hosted.headers_b).json()) == jobs_before


def test_requests_without_a_token_are_refused(hosted, client):
    for path in ("/api/projects", "/scans", "/jobs", "/api/leon/status"):
        assert client.get(path).status_code == 401, path


def test_a_token_of_another_project_is_refused(hosted, client):
    # The suite's own test token is signed with the test key, which the hosted
    # project does not know.
    from tests.support import create_token

    response = client.get(
        "/api/projects",
        headers={"Authorization": f"Bearer {create_token({'sub': hosted.id_b})}"},
    )

    assert response.status_code == 401
