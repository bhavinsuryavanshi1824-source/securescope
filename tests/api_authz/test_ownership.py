"""Which signed-in user may reach which row.

User A and user B each own a project, a scan and the job that produced it. The
data layer is the PostgREST double with row level security on, so a row of
another user never reaches the API and the API answers 404. The API's own
ownership checks, which answer 403 when the data layer does return the row,
are in ``test_api_ownership_checks.py``.
"""

from __future__ import annotations

import pytest

from tests.api_authz.conftest import USER_A, USER_B
from tests.api_authz.support import create_project, run_demo_scan


@pytest.fixture
def project_a(client, headers_a):
    return create_project(client, headers_a, "A project")


@pytest.fixture
def project_b(client, headers_b):
    return create_project(client, headers_b, "B project")


@pytest.fixture
def job_a(client, headers_a):
    return run_demo_scan(client, headers_a)


@pytest.fixture
def job_b(client, headers_b):
    return run_demo_scan(client, headers_b)


def _ids(rows):
    return [row["id"] for row in rows]


# -- projects ----------------------------------------------------------------


def test_a_project_belongs_to_the_user_who_created_it(project_a, project_b):
    assert project_a["owner_id"] == USER_A
    assert project_b["owner_id"] == USER_B


def test_a_client_cannot_choose_the_owner_of_a_project(client, headers_a, headers_b):
    created = client.post(
        "/api/projects",
        json={"name": "Forged", "owner_id": USER_B},
        headers=headers_a,
    )

    assert created.status_code == 201
    assert created.json()["owner_id"] == USER_A
    assert client.get("/api/projects", headers=headers_b).json() == []


def test_each_user_lists_only_their_own_projects(client, headers_a, headers_b, project_a, project_b):
    assert _ids(client.get("/api/projects", headers=headers_a).json()) == [project_a["id"]]
    assert _ids(client.get("/api/projects", headers=headers_b).json()) == [project_b["id"]]


def test_a_user_cannot_read_another_users_project(client, headers_a, headers_b, project_a):
    refused = client.get(f"/api/projects/{project_a['id']}", headers=headers_b)
    allowed = client.get(f"/api/projects/{project_a['id']}", headers=headers_a)

    assert refused.status_code == 404
    assert refused.json() == {"detail": "Project not found."}
    assert allowed.status_code == 200
    assert allowed.json()["name"] == "A project"


def test_a_user_cannot_rename_another_users_project(client, headers_a, headers_b, project_a):
    refused = client.patch(
        f"/api/projects/{project_a['id']}",
        json={"name": "Taken"},
        headers=headers_b,
    )

    assert refused.status_code == 404
    assert client.get(f"/api/projects/{project_a['id']}", headers=headers_a).json()["name"] == "A project"


def test_a_user_cannot_delete_another_users_project(client, headers_a, headers_b, project_a):
    refused = client.delete(f"/api/projects/{project_a['id']}", headers=headers_b)

    assert refused.status_code == 404
    assert client.get(f"/api/projects/{project_a['id']}", headers=headers_a).status_code == 200


def test_a_user_can_read_rename_and_delete_their_own_project(client, headers_a, headers_b, project_a):
    renamed = client.patch(
        f"/api/projects/{project_a['id']}",
        json={"name": "Renamed"},
        headers=headers_a,
    )
    deleted = client.delete(f"/api/projects/{project_a['id']}", headers=headers_a)

    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Renamed"
    assert deleted.status_code == 204
    assert client.get(f"/api/projects/{project_a['id']}", headers=headers_a).status_code == 404
    assert client.get("/api/projects", headers=headers_b).json() == []


# -- scans, findings and reports ----------------------------------------------


def test_a_scan_and_its_job_belong_to_the_user_who_started_them(client, headers_a, job_a):
    scan = client.get(f"/scans/{job_a['scan_id']}", headers=headers_a)

    assert job_a["owner_id"] == USER_A
    assert scan.status_code == 200
    assert scan.json()["owner_id"] == USER_A


def test_each_user_lists_only_their_own_scans_and_jobs(client, headers_a, headers_b, job_a, job_b):
    assert _ids(client.get("/scans", headers=headers_a).json()) == [job_a["scan_id"]]
    assert _ids(client.get("/scans", headers=headers_b).json()) == [job_b["scan_id"]]
    assert _ids(client.get("/jobs", headers=headers_a).json()) == [job_a["id"]]
    assert _ids(client.get("/jobs", headers=headers_b).json()) == [job_b["id"]]


def test_a_user_cannot_read_another_users_scan_findings_or_reports(client, headers_a, headers_b, job_a):
    scan_id = job_a["scan_id"]
    for path in (
        f"/scans/{scan_id}",
        f"/scans/{scan_id}/findings",
        f"/scans/{scan_id}/findings/0",
        f"/scans/{scan_id}/report.csv",
        f"/scans/{scan_id}/report.pdf",
    ):
        assert client.get(path, headers=headers_b).status_code == 404, path
        assert client.get(path, headers=headers_a).status_code == 200, path


def test_a_user_cannot_change_or_delete_another_users_scan(client, headers_a, headers_b, job_a):
    scan_id = job_a["scan_id"]

    changed = client.patch(f"/scans/{scan_id}", json={"target": "10.0.0.1"}, headers=headers_b)
    deleted = client.delete(f"/scans/{scan_id}", headers=headers_b)

    assert changed.status_code == 404
    assert deleted.status_code == 404
    kept = client.get(f"/scans/{scan_id}", headers=headers_a)
    assert kept.status_code == 200
    assert kept.json()["target"] == "demo-target"


def test_a_user_can_read_change_and_delete_their_own_scan(client, headers_a, job_a):
    scan_id = job_a["scan_id"]

    changed = client.patch(f"/scans/{scan_id}", json={"target": "127.0.0.1"}, headers=headers_a)
    deleted = client.delete(f"/scans/{scan_id}", headers=headers_a)

    assert changed.status_code == 200
    assert changed.json()["target"] == "127.0.0.1"
    assert deleted.status_code == 204
    assert client.get(f"/scans/{scan_id}", headers=headers_a).status_code == 404
    # The job that produced the scan is removed with it.
    assert client.get(f"/jobs/{job_a['id']}", headers=headers_a).status_code == 404


# -- jobs --------------------------------------------------------------------


def test_a_user_cannot_read_or_delete_another_users_job(client, headers_a, headers_b, job_a):
    job_id = job_a["id"]

    for method, path in (
        ("GET", f"/jobs/{job_id}"),
        ("GET", f"/jobs/status/{job_id}"),
        ("DELETE", f"/jobs/{job_id}"),
    ):
        assert client.request(method, path, headers=headers_b).status_code == 404, path
    assert client.get(f"/jobs/{job_id}", headers=headers_a).json()["status"] == "completed"


def test_a_user_can_read_and_delete_their_own_job(client, headers_a, job_a):
    job_id = job_a["id"]

    status = client.get(f"/jobs/status/{job_id}", headers=headers_a)
    deleted = client.delete(f"/jobs/{job_id}", headers=headers_a)

    assert status.status_code == 200
    assert status.json()["status"] == "completed"
    assert status.json()["scan_id"] == job_a["scan_id"]
    assert deleted.status_code == 204
    assert client.get(f"/jobs/{job_id}", headers=headers_a).status_code == 404


# -- a scan and the project it is attached to ---------------------------------


def test_a_user_can_attach_a_scan_to_their_own_project(client, headers_a, project_a):
    job = run_demo_scan(client, headers_a, project_id=project_a["id"])

    assert job["project_id"] == project_a["id"]
    assert client.get(f"/scans/{job['scan_id']}", headers=headers_a).json()["project_id"] == project_a["id"]


def test_a_user_cannot_attach_a_scan_to_another_users_project(client, headers_b, project_a):
    refused = client.post("/scans/demo", json={"project_id": project_a["id"]}, headers=headers_b)

    assert refused.status_code == 404
    assert refused.json() == {"detail": "Project not found"}
    assert client.get("/jobs", headers=headers_b).json() == []
    assert client.get("/scans", headers=headers_b).json() == []


def test_a_user_cannot_move_their_scan_to_another_users_project(client, headers_a, job_a, project_b):
    refused = client.patch(
        f"/scans/{job_a['scan_id']}",
        json={"project_id": project_b["id"]},
        headers=headers_a,
    )

    assert refused.status_code == 404
    assert client.get(f"/scans/{job_a['scan_id']}", headers=headers_a).json()["project_id"] is None


# -- isolation between tests --------------------------------------------------


def test_a_test_that_creates_rows(client, headers_a, project_a, job_a, supabase):
    assert len(supabase.tables["projects"]) == 1
    assert len(supabase.tables["scans"]) == 1
    assert len(supabase.tables["jobs"]) == 1


def test_the_test_after_it_starts_with_no_rows(client, headers_a, headers_b, supabase):
    # pytest runs the tests of a module in the order they are written. The
    # rows created by the previous test are gone because every test gets its
    # own data layer; neither user can see anything.
    assert supabase.tables == {"scans": [], "jobs": [], "projects": []}
    assert client.get("/api/projects", headers=headers_a).json() == []
    assert client.get("/scans", headers=headers_b).json() == []
    assert client.get("/jobs", headers=headers_b).json() == []
