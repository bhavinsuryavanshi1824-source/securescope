"""Supabase client tests: real failures must surface, never fall back silently."""

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import supabase_client
from backend.app.main import app
from backend.app.supabase_client import (
    SupabaseError,
    delete_job,
    delete_jobs_for_scan,
    delete_project,
    delete_scan,
    insert_job,
    insert_project,
    insert_scan,
    select_active_jobs,
    select_job,
    select_jobs,
    select_project,
    select_projects,
    select_scan,
    select_scans,
    update_job,
    update_project,
    update_scan,
)
from tests.test_jwt_verification import create_token

client = TestClient(app)


class _FakeClient:
    """Stand-in for httpx.Client that records the request and replays one result."""

    def __init__(self, result):
        self._result = result
        self.requests = []

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def request(self, method, url, headers=None, json=None, params=None):
        self.requests.append(
            {
                "method": method,
                "url": url,
                "headers": headers or {},
                "json": json,
                "params": params,
            }
        )
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def _supabase_replies(monkeypatch, result):
    """Make every Supabase HTTP call return (or raise) ``result``."""
    fake = _FakeClient(result)
    monkeypatch.setattr(supabase_client.httpx, "Client", lambda *args, **kwargs: fake)
    return fake


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# Every operation that used to fall back to an in-memory store.
OPERATIONS = [
    pytest.param(lambda token: insert_scan({"target": "127.0.0.1", "findings": []}, token), id="insert_scan"),
    pytest.param(lambda token: select_scans(token), id="select_scans"),
    pytest.param(lambda token: update_scan("1", {"status": "completed"}, token), id="update_scan"),
    pytest.param(lambda token: delete_scan("1", token), id="delete_scan"),
    pytest.param(lambda token: insert_job({"scan_id": 1, "status": "pending"}, token), id="insert_job"),
    pytest.param(lambda token: select_jobs(token), id="select_jobs"),
    pytest.param(lambda token: update_job("1", {"status": "running"}, token), id="update_job"),
    pytest.param(lambda token: delete_job("1", token), id="delete_job"),
]


def test_in_memory_fallback_store_is_removed():
    assert not hasattr(supabase_client, "_FAKE_DB")


@pytest.mark.parametrize("operation", OPERATIONS)
def test_unreachable_supabase_is_reported(monkeypatch, operation):
    _supabase_replies(monkeypatch, httpx.ConnectError("network down"))

    with pytest.raises(SupabaseError) as excinfo:
        operation(create_token())

    assert excinfo.value.status_code == 502
    assert excinfo.value.upstream_status is None
    assert excinfo.value.message == "Unable to reach Supabase."


@pytest.mark.parametrize("operation", OPERATIONS)
def test_postgrest_error_is_reported(monkeypatch, operation):
    _supabase_replies(
        monkeypatch,
        httpx.Response(
            400,
            json={
                "code": "PGRST204",
                "message": "Could not find the 'summary' column of 'scans' in the schema cache",
                "details": "sensitive row value",
                "hint": "sensitive hint",
            },
        ),
    )

    with pytest.raises(SupabaseError) as excinfo:
        operation(create_token())

    error = excinfo.value
    assert error.status_code == 400
    assert error.upstream_status == 400
    assert error.code == "PGRST204"
    assert "summary" in error.message
    assert "sensitive" not in error.message


def test_insert_scan_returns_the_stored_row(monkeypatch):
    row = {"id": 7, "target": "127.0.0.1", "owner_id": "user-123", "findings": []}
    fake = _supabase_replies(monkeypatch, httpx.Response(201, json=[row]))

    created = insert_scan(
        {"target": "127.0.0.1", "findings": [], "owner_id": "attacker"},
        create_token(),
    )

    assert created == row
    request = fake.requests[0]
    assert request["method"] == "POST"
    assert request["url"] == "https://example.supabase.co/rest/v1/scans"
    # PostgREST returns no body for writes unless the rows are requested.
    assert request["headers"]["Prefer"] == "return=representation"
    assert request["headers"]["apikey"] == "example-anon-key"
    assert request["headers"]["Authorization"].startswith("Bearer ")
    # The owner comes from the verified token, never from the request body.
    assert request["json"]["owner_id"] == "user-123"


def test_select_scans_returns_rows(monkeypatch):
    rows = [{"id": 1}, {"id": 2}]
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=rows))

    assert select_scans(create_token()) == rows
    assert "Prefer" not in fake.requests[0]["headers"]
    # Lists are bounded and ordered instead of returning every row.
    assert fake.requests[0]["params"] == {"order": "created_at.desc,id.desc", "limit": 100}


def test_select_jobs_requests_newest_first(monkeypatch):
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[]))

    select_jobs(create_token())

    # Sorting by the random UUID key would return rows in an arbitrary order.
    assert fake.requests[0]["params"] == {"order": "created_at.desc,id.desc", "limit": 100}


def test_select_active_jobs_asks_postgrest_for_unfinished_jobs(monkeypatch):
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[]))

    assert select_active_jobs(create_token()) == []

    request = fake.requests[0]
    assert request["method"] == "GET"
    assert request["url"] == "https://example.supabase.co/rest/v1/jobs"
    # PostgREST applies the status filter, so finished jobs are never counted.
    assert request["params"] == {
        "status": "in.(queued,running)",
        "order": "created_at.desc,id.desc",
        "limit": 100,
        "select": "id,owner_id,scan_type,target,project_id,status,created_at,started_at",
    }


def test_update_scan_returns_the_stored_row(monkeypatch):
    row = {"id": 7, "status": "completed", "owner_id": "user-123"}
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[row]))

    updated = update_scan("7", {"status": "completed", "owner_id": "attacker"}, create_token())

    assert updated == row
    assert fake.requests[0]["method"] == "PATCH"
    assert fake.requests[0]["url"] == "https://example.supabase.co/rest/v1/scans"
    assert fake.requests[0]["params"] == {"id": "eq.7"}
    assert fake.requests[0]["json"] == {"status": "completed"}


def test_update_scan_without_a_matching_row_is_not_found(monkeypatch):
    _supabase_replies(monkeypatch, httpx.Response(204))

    with pytest.raises(SupabaseError) as excinfo:
        update_scan("7", {"status": "completed"}, create_token())

    assert excinfo.value.status_code == 404


def test_delete_scan_accepts_an_empty_response(monkeypatch):
    fake = _supabase_replies(monkeypatch, httpx.Response(204))

    assert delete_scan("7", create_token()) is None
    assert fake.requests[0]["method"] == "DELETE"
    assert fake.requests[0]["params"] == {"id": "eq.7"}


def test_insert_job_returns_the_stored_row(monkeypatch):
    row = {"id": 3, "scan_id": 7, "status": "pending", "owner_id": "user-123"}
    fake = _supabase_replies(monkeypatch, httpx.Response(201, json=[row]))

    assert insert_job({"scan_id": 7, "status": "pending"}, create_token()) == row
    assert fake.requests[0]["url"] == "https://example.supabase.co/rest/v1/jobs"
    assert fake.requests[0]["json"]["owner_id"] == "user-123"


def test_update_job_without_a_matching_row_is_not_found(monkeypatch):
    _supabase_replies(monkeypatch, httpx.Response(204))

    with pytest.raises(SupabaseError) as excinfo:
        update_job("3", {"status": "running"}, create_token())

    assert excinfo.value.status_code == 404


def test_delete_job_accepts_an_empty_response(monkeypatch):
    _supabase_replies(monkeypatch, httpx.Response(204))

    assert delete_job("3", create_token()) is None


def test_project_operations_report_supabase_failures(monkeypatch):
    _supabase_replies(monkeypatch, httpx.ConnectError("network down"))
    token = create_token()

    with pytest.raises(SupabaseError):
        insert_project({"name": "P"}, token)
    with pytest.raises(SupabaseError):
        select_projects(token)
    with pytest.raises(SupabaseError):
        select_project("uuid-1", token)
    with pytest.raises(SupabaseError):
        update_project("uuid-1", {"name": "New"}, token)
    with pytest.raises(SupabaseError):
        delete_project("uuid-1", token)


def test_missing_project_still_raises_runtime_error(monkeypatch):
    _supabase_replies(monkeypatch, httpx.Response(200, json=[]))

    with pytest.raises(RuntimeError):
        select_project("uuid-1", create_token())


def test_missing_supabase_url_is_a_configuration_error(monkeypatch):
    token = create_token()
    monkeypatch.delenv("SUPABASE_URL", raising=False)

    with pytest.raises(SupabaseError) as excinfo:
        select_scans(token)

    assert excinfo.value.status_code == 500


def test_unreadable_response_is_reported(monkeypatch):
    _supabase_replies(monkeypatch, httpx.Response(200, text="<html>not json</html>"))

    with pytest.raises(SupabaseError) as excinfo:
        select_scans(create_token())

    assert excinfo.value.status_code == 502


@pytest.mark.parametrize(
    "upstream, expected",
    [
        (400, 400),
        (401, 401),
        (403, 403),
        (404, 404),
        (409, 409),
        (422, 422),
        (500, 502),
        (503, 502),
    ],
)
def test_api_returns_the_status_that_matches_the_supabase_failure(monkeypatch, upstream, expected):
    _supabase_replies(
        monkeypatch,
        httpx.Response(upstream, json={"code": "XX000", "message": "upstream failure"}),
    )

    response = client.post("/scans/demo", headers=_auth(create_token()))

    assert response.status_code == expected
    assert "upstream failure" in response.json()["detail"]


def test_api_reports_an_unreachable_supabase(monkeypatch):
    _supabase_replies(monkeypatch, httpx.ConnectError("network down"))

    response = client.post("/scans/demo", headers=_auth(create_token()))

    assert response.status_code == 502
    assert response.json() == {"detail": "Unable to reach Supabase."}


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("POST", "/api/projects", {"name": "P"}),
        ("PATCH", "/api/projects/uuid-1", {"name": "New"}),
        ("DELETE", "/api/projects/uuid-1", None),
    ],
)
def test_project_routes_do_not_report_supabase_outages_as_bad_requests(monkeypatch, method, path, body):
    _supabase_replies(monkeypatch, httpx.Response(503, json={"message": "Database connection error"}))

    response = client.request(method, path, json=body, headers=_auth(create_token()))

    assert response.status_code == 502


def test_project_update_and_delete_do_not_mask_supabase_failures(monkeypatch):
    # The lookup succeeds, so the failure happens inside the write handlers.
    monkeypatch.setattr(
        "backend.app.routers.projects.select_project",
        lambda project_id, token: {"id": project_id, "name": "P", "owner_id": "user-123"},
    )
    _supabase_replies(monkeypatch, httpx.Response(503, json={"message": "Database connection error"}))
    headers = _auth(create_token())

    patch_response = client.patch("/api/projects/uuid-1", json={"name": "New"}, headers=headers)
    delete_response = client.delete("/api/projects/uuid-1", headers=headers)

    assert patch_response.status_code == 502
    assert delete_response.status_code == 502


def test_select_scan_returns_the_row_or_reports_it_missing(monkeypatch):
    row = {"id": 7, "target": "127.0.0.1"}
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[row]))

    assert select_scan("7", create_token()) == row
    assert fake.requests[0]["params"] == {"id": "eq.7", "limit": 1}

    _supabase_replies(monkeypatch, httpx.Response(200, json=[]))
    with pytest.raises(SupabaseError) as excinfo:
        select_scan("7", create_token())

    assert excinfo.value.status_code == 404
    assert excinfo.value.message == "Scan not found"


def test_select_scans_can_be_filtered_by_project(monkeypatch):
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[]))

    select_scans(create_token(), project_id="uuid-1", limit=25)

    assert fake.requests[0]["params"] == {
        "order": "created_at.desc,id.desc",
        "limit": 25,
        "project_id": "eq.uuid-1",
    }


def test_filter_values_cannot_inject_extra_parameters(monkeypatch):
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[]))

    with pytest.raises(SupabaseError):
        select_scan("7&owner_id=eq.someone-else", create_token())

    request = fake.requests[0]
    # The whole value stays inside one parameter, which httpx URL-encodes.
    assert request["url"] == "https://example.supabase.co/rest/v1/scans"
    assert request["params"] == {"id": "eq.7&owner_id=eq.someone-else", "limit": 1}


def test_select_job_and_delete_jobs_for_scan(monkeypatch):
    row = {"id": 3, "status": "queued"}
    fake = _supabase_replies(monkeypatch, httpx.Response(200, json=[row]))

    assert select_job("3", create_token()) == row
    assert fake.requests[0]["params"] == {"id": "eq.3", "limit": 1}

    _supabase_replies(monkeypatch, httpx.Response(200, json=[]))
    with pytest.raises(SupabaseError) as excinfo:
        select_job("3", create_token())
    assert excinfo.value.status_code == 404

    fake = _supabase_replies(monkeypatch, httpx.Response(204))
    delete_jobs_for_scan("7", create_token())
    assert fake.requests[0]["method"] == "DELETE"
    assert fake.requests[0]["params"] == {"scan_id": "eq.7"}


def test_missing_database_objects_point_at_the_migrations(monkeypatch):
    _supabase_replies(
        monkeypatch,
        httpx.Response(
            400,
            json={
                "code": "PGRST204",
                "message": "Could not find the 'project_id' column of 'scans' in the schema cache",
            },
        ),
    )

    with pytest.raises(SupabaseError) as excinfo:
        insert_scan({"target": "t", "findings": []}, create_token())

    assert excinfo.value.status_code == 400
    assert "supabase/migrations" in excinfo.value.message


# --- Redirects and other non-2xx statuses -----------------------------------
# httpx does not follow redirects by default, so a redirect must be reported
# as an error instead of being read as an empty, successful response.


def _redirect(status, **kwargs):
    return httpx.Response(
        status,
        headers={"location": "https://elsewhere.example/rest/v1/scans"},
        **kwargs,
    )


# Reads, inserts, updates and deletes on every table the client touches.
REDIRECT_OPERATIONS = [
    pytest.param(lambda token: select_scans(token), id="read-scans"),
    pytest.param(lambda token: select_projects(token), id="read-projects"),
    pytest.param(lambda token: select_jobs(token), id="read-jobs"),
    pytest.param(lambda token: select_project("uuid-1", token), id="read-project"),
    pytest.param(lambda token: insert_scan({"target": "127.0.0.1", "findings": []}, token), id="insert-scan"),
    pytest.param(lambda token: insert_project({"name": "P"}, token), id="insert-project"),
    pytest.param(lambda token: insert_job({"scan_id": 1, "status": "pending"}, token), id="insert-job"),
    pytest.param(lambda token: update_scan("1", {"status": "completed"}, token), id="update-scan"),
    pytest.param(lambda token: update_project("uuid-1", {"name": "New"}, token), id="update-project"),
    pytest.param(lambda token: update_job("1", {"status": "running"}, token), id="update-job"),
    pytest.param(lambda token: delete_scan("1", token), id="delete-scan"),
    pytest.param(lambda token: delete_project("uuid-1", token), id="delete-project"),
    pytest.param(lambda token: delete_job("1", token), id="delete-job"),
]

REDIRECT_STATUSES = [301, 302, 303, 307, 308]


@pytest.mark.parametrize("status", REDIRECT_STATUSES)
@pytest.mark.parametrize("operation", REDIRECT_OPERATIONS)
def test_redirect_is_never_a_successful_response(monkeypatch, operation, status):
    _supabase_replies(monkeypatch, _redirect(status))

    with pytest.raises(SupabaseError) as excinfo:
        operation(create_token())

    error = excinfo.value
    assert error.status_code == 502
    assert error.upstream_status == status
    assert error.code is None
    # The redirect target is not echoed back to the caller.
    assert error.message == f"Supabase request failed with status {status}."


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(lambda token: select_scans(token), id="read"),
        pytest.param(lambda token: insert_scan({"target": "127.0.0.1", "findings": []}, token), id="insert"),
        pytest.param(lambda token: update_scan("1", {"status": "completed"}, token), id="update"),
        pytest.param(lambda token: delete_scan("1", token), id="delete"),
    ],
)
def test_redirect_with_a_body_is_an_error(monkeypatch, operation):
    _supabase_replies(monkeypatch, _redirect(302, text="<html>Moved</html>"))

    with pytest.raises(SupabaseError) as excinfo:
        operation(create_token())

    error = excinfo.value
    assert error.status_code == 502
    assert error.upstream_status == 302
    # Neither the redirect target nor the body is echoed back to the caller.
    assert error.message == "Supabase request failed with status 302."


@pytest.mark.parametrize("status", [100, 199, 300, 304])
def test_statuses_outside_2xx_are_errors(monkeypatch, status):
    _supabase_replies(monkeypatch, httpx.Response(status))

    with pytest.raises(SupabaseError) as excinfo:
        select_scans(create_token())

    assert excinfo.value.status_code == 502
    assert excinfo.value.upstream_status == status


@pytest.mark.parametrize("status", [200, 201, 202, 204, 299])
def test_2xx_statuses_are_still_successful(monkeypatch, status):
    rows = [] if status == 204 else [{"id": 1}]
    _supabase_replies(monkeypatch, httpx.Response(status, json=rows))

    assert select_scans(create_token()) == rows


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", "/scans/", None),
        ("POST", "/scans/demo", None),
    ],
)
def test_api_does_not_report_a_redirect_as_success(monkeypatch, method, path, body):
    _supabase_replies(monkeypatch, _redirect(302))

    response = client.request(method, path, json=body, headers=_auth(create_token()))

    assert response.status_code == 502
    assert response.json() == {"detail": "Supabase request failed with status 302."}


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("PATCH", "/scans/1", {"target": "renamed"}),
        ("DELETE", "/scans/1", None),
    ],
)
def test_api_does_not_report_a_redirected_write_as_success(monkeypatch, method, path, body):
    # The ownership lookup succeeds, so only the write itself is redirected.
    monkeypatch.setattr(
        "backend.app.routers.scans.select_scan",
        lambda scan_id, token: {"id": scan_id, "target": "127.0.0.1", "owner_id": "user-123"},
    )
    _supabase_replies(monkeypatch, _redirect(302))

    response = client.request(method, path, json=body, headers=_auth(create_token()))

    assert response.status_code == 502
    assert response.json() == {"detail": "Supabase request failed with status 302."}
