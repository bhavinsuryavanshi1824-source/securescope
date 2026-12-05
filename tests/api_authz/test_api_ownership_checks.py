"""The API's own ownership checks.

These tests use the PostgREST double with row level security off, so the data
layer returns every row to everybody. That is the situation the API's checks
defend against: a row of another user does reach the route, and the route has
to refuse it with 403.

This is not a test of row level security. Which rows the database itself
returns is tested in ``tests/db_rls`` against a real PostgreSQL server.
"""

from __future__ import annotations

import pytest

from tests.api_authz.conftest import USER_A
from tests.api_authz.support import create_project, run_demo_scan


@pytest.fixture
def project_a(client, headers_a, supabase_without_rls):
    return create_project(client, headers_a, "A project")


@pytest.fixture
def project_b(client, headers_b, supabase_without_rls):
    return create_project(client, headers_b, "B project")


@pytest.fixture
def job_a(client, headers_a, supabase_without_rls):
    return run_demo_scan(client, headers_a)


@pytest.fixture
def job_b(client, headers_b, supabase_without_rls):
    return run_demo_scan(client, headers_b)


@pytest.fixture(autouse=True)
def unfiltered_data_layer(supabase_without_rls):
    """The data layer returns every row to everybody, for every test here."""
    return supabase_without_rls


def _ids(rows):
    return [row["id"] for row in rows]


def test_the_data_layer_returns_every_row_to_everybody(supabase_without_rls, project_a, project_b):
    # What makes the checks below necessary.
    assert supabase_without_rls.rls is False
    assert len(supabase_without_rls.tables["projects"]) == 2


def test_the_api_refuses_another_users_project(client, headers_a, headers_b, project_a):
    for method, body in (("GET", None), ("PATCH", {"name": "Taken"}), ("DELETE", None)):
        refused = client.request(
            method,
            f"/api/projects/{project_a['id']}",
            json=body,
            headers=headers_b,
        )
        assert refused.status_code == 403, method
        assert refused.json() == {"detail": "Forbidden"}

    kept = client.get(f"/api/projects/{project_a['id']}", headers=headers_a)
    assert kept.status_code == 200
    assert kept.json()["name"] == "A project"


def test_the_api_refuses_another_users_scan_findings_and_reports(client, headers_a, headers_b, job_a):
    scan_id = job_a["scan_id"]
    for path in (
        f"/scans/{scan_id}",
        f"/scans/{scan_id}/findings",
        f"/scans/{scan_id}/findings/0",
        f"/scans/{scan_id}/report.csv",
        f"/scans/{scan_id}/report.pdf",
    ):
        assert client.get(path, headers=headers_b).status_code == 403, path
        assert client.get(path, headers=headers_a).status_code == 200, path


def test_the_api_refuses_to_change_or_delete_another_users_scan(client, headers_a, headers_b, job_a):
    scan_id = job_a["scan_id"]

    changed = client.patch(f"/scans/{scan_id}", json={"target": "10.0.0.1"}, headers=headers_b)
    deleted = client.delete(f"/scans/{scan_id}", headers=headers_b)

    assert changed.status_code == 403
    assert deleted.status_code == 403
    kept = client.get(f"/scans/{scan_id}", headers=headers_a)
    assert kept.status_code == 200
    assert kept.json()["target"] == "demo-target"


def test_the_api_refuses_another_users_job(client, headers_a, headers_b, job_a):
    job_id = job_a["id"]

    for method, path in (
        ("GET", f"/jobs/{job_id}"),
        ("GET", f"/jobs/status/{job_id}"),
        ("DELETE", f"/jobs/{job_id}"),
    ):
        assert client.request(method, path, headers=headers_b).status_code == 403, path
    assert client.get(f"/jobs/{job_id}", headers=headers_a).json()["status"] == "completed"


def test_the_api_lists_only_the_callers_rows(client, headers_a, headers_b, project_a, project_b, job_a, job_b):
    assert _ids(client.get("/api/projects", headers=headers_a).json()) == [project_a["id"]]
    assert _ids(client.get("/api/projects", headers=headers_b).json()) == [project_b["id"]]
    assert _ids(client.get("/scans", headers=headers_a).json()) == [job_a["scan_id"]]
    assert _ids(client.get("/scans", headers=headers_b).json()) == [job_b["scan_id"]]
    assert _ids(client.get("/jobs", headers=headers_a).json()) == [job_a["id"]]
    assert _ids(client.get("/jobs", headers=headers_b).json()) == [job_b["id"]]


def test_the_api_refuses_to_attach_a_scan_to_another_users_project(
    client, headers_b, project_a, supabase_without_rls
):
    refused = client.post("/scans/demo", json={"project_id": project_a["id"]}, headers=headers_b)

    assert refused.status_code == 403
    assert refused.json() == {"detail": "Forbidden"}
    assert supabase_without_rls.tables["jobs"] == []


def test_the_api_refuses_to_move_a_scan_to_another_users_project(client, headers_a, job_a, project_b):
    refused = client.patch(
        f"/scans/{job_a['scan_id']}",
        json={"project_id": project_b["id"]},
        headers=headers_a,
    )

    assert refused.status_code == 403
    assert client.get(f"/scans/{job_a['scan_id']}", headers=headers_a).json()["project_id"] is None


def test_ownership_is_decided_by_the_verified_token_not_by_a_request_parameter(
    client, headers_b, project_a, job_a
):
    # Nothing a caller sends can name another user: the id comes from the
    # token, and a query parameter only narrows the caller's own rows.
    listed = client.get("/scans", params={"project_id": project_a["id"]}, headers=headers_b)
    listed_by_owner = client.get("/scans", params={"owner_id": USER_A}, headers=headers_b)

    assert listed.status_code == 200
    assert listed.json() == []
    assert listed_by_owner.json() == []
