"""The API's admin branch.

A token whose ``role`` claim is ``admin`` passes the API's ownership checks.
The data layer used here returns every row, so these tests show what the API
does with a row of another user once it has it.

Whether the database returns such a row is a different question, answered by
the policies and tested in ``tests/db_rls``: the ``*_admin`` policies cover
``projects`` only, and no scan or job of another user is returned to an admin
claim. Supabase Auth does not issue tokens with a ``role`` claim of ``admin``;
see docs/SECURITY.md.
"""

from __future__ import annotations

import pytest

from tests.api_authz.conftest import USER_A, USER_B, auth
from tests.api_authz.support import create_project, run_demo_scan
from tests.support import create_token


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


def test_an_admin_token_lists_every_project_scan_and_job(
    client, admin_headers, project_a, project_b, job_a, job_b
):
    assert sorted(_ids(client.get("/api/projects", headers=admin_headers).json())) == sorted(
        [project_a["id"], project_b["id"]]
    )
    assert sorted(_ids(client.get("/scans", headers=admin_headers).json())) == sorted(
        [job_a["scan_id"], job_b["scan_id"]]
    )
    assert sorted(_ids(client.get("/jobs", headers=admin_headers).json())) == sorted(
        [job_a["id"], job_b["id"]]
    )


def test_an_admin_token_can_read_change_and_delete_another_users_project(
    client, admin_headers, project_a
):
    path = f"/api/projects/{project_a['id']}"

    read = client.get(path, headers=admin_headers)
    changed = client.patch(path, json={"name": "Renamed by admin"}, headers=admin_headers)
    deleted = client.delete(path, headers=admin_headers)

    assert read.status_code == 200
    assert read.json()["owner_id"] == USER_A
    assert changed.status_code == 200
    assert changed.json()["name"] == "Renamed by admin"
    assert deleted.status_code == 204
    assert client.get(path, headers=admin_headers).status_code == 404


def test_an_admin_token_can_read_change_and_delete_another_users_scan(
    client, admin_headers, job_a
):
    scan_id = job_a["scan_id"]

    read = client.get(f"/scans/{scan_id}", headers=admin_headers)
    findings = client.get(f"/scans/{scan_id}/findings", headers=admin_headers)
    csv_report = client.get(f"/scans/{scan_id}/report.csv", headers=admin_headers)
    pdf_report = client.get(f"/scans/{scan_id}/report.pdf", headers=admin_headers)
    changed = client.patch(f"/scans/{scan_id}", json={"target": "127.0.0.1"}, headers=admin_headers)
    deleted = client.delete(f"/scans/{scan_id}", headers=admin_headers)

    assert read.status_code == 200
    assert read.json()["owner_id"] == USER_A
    assert findings.status_code == 200
    assert csv_report.status_code == 200
    assert pdf_report.status_code == 200
    assert changed.status_code == 200
    assert deleted.status_code == 204


def test_an_admin_token_can_read_and_delete_another_users_job(client, admin_headers, job_a):
    job_id = job_a["id"]

    read = client.get(f"/jobs/{job_id}", headers=admin_headers)
    status = client.get(f"/jobs/status/{job_id}", headers=admin_headers)
    deleted = client.delete(f"/jobs/{job_id}", headers=admin_headers)

    assert read.status_code == 200
    assert read.json()["owner_id"] == USER_A
    assert status.status_code == 200
    assert deleted.status_code == 204


def test_an_admin_token_can_start_a_scan_for_another_users_project(
    client, admin_headers, project_a
):
    queued = client.post("/scans/demo", json={"project_id": project_a["id"]}, headers=admin_headers)
    finished = client.get(f"/jobs/{queued.json()['id']}", headers=admin_headers)

    assert queued.status_code == 202
    assert finished.status_code == 200
    assert finished.json()["status"] == "completed"
    # The scan belongs to the caller, not to the owner of the project.
    assert finished.json()["owner_id"] == USER_B
    assert finished.json()["project_id"] == project_a["id"]


def test_the_admin_role_is_the_role_claim_of_the_verified_token(client, headers_b, project_a):
    # ``app_metadata.role`` is what ``supabase_client.admin_create_user`` sets
    # on a user. It is not the claim the API reads, so such a user is an
    # ordinary user here.
    metadata_headers = auth(create_token({"sub": USER_B, "app_metadata": {"role": "admin"}}))
    path = f"/api/projects/{project_a['id']}"

    assert client.get(path, headers=metadata_headers).status_code == 403
    assert client.get(path, headers=headers_b).status_code == 403
