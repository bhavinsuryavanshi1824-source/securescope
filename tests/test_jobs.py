import os, json, pytest
from jose.utils import base64url_encode

@pytest.fixture(autouse=True)
def _jwks_env(monkeypatch):
    monkeypatch.setenv('SUPABASE_JWKS', json.dumps({
        "keys": [{"kty": "oct", "k": base64url_encode(b"test-secret-key").decode(), "alg": "HS256", "kid": "test-key"}]
    }))
    monkeypatch.setenv('SUPABASE_URL', 'https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_ANON_KEY', 'example-anon-key')
import pytest
from fastapi.testclient import TestClient

# Import the FastAPI app
from backend.app.main import app

# Reuse token creation helper from test_jwt_verification
from tests.test_jwt_verification import create_token, set_jwks

client = TestClient(app)

@pytest.fixture(scope="function")
def user_token(monkeypatch):
    # Ensure env vars are set (set_jwks fixture already does this globally)
    token = create_token()
    return token

@pytest.fixture(scope="function")
def admin_token(monkeypatch):
    token = create_token(payload_overrides={"sub": "admin-1", "role": "admin"})
    return token

@pytest.fixture(scope="function")
def other_user_token(monkeypatch):
    token = create_token(payload_overrides={"sub": "user-2"})
    return token

def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

def test_job_crud_flow(user_token):
    # 1. Create a demo scan owned by the user
    resp = client.post("/scans/demo", headers=_auth_headers(user_token))
    assert resp.status_code == 200
    scan = resp.json()
    scan_id = scan["id"]

    # 2. Create a job for that scan
    job_payload = {"scan_id": scan_id, "status": "pending"}
    resp = client.post("/jobs", json=job_payload, headers=_auth_headers(user_token))
    assert resp.status_code == 201
    job = resp.json()
    job_id = job["id"]
    assert job["owner_id"] == "user-123"  # token sub from fixture

    # 3. List jobs – should contain the newly created job
    resp = client.get("/jobs", headers=_auth_headers(user_token))
    assert resp.status_code == 200
    jobs = resp.json()
    assert any(j["id"] == job_id for j in jobs)

    # 4. Retrieve the job directly
    resp = client.get(f"/jobs/{job_id}", headers=_auth_headers(user_token))
    assert resp.status_code == 200
    fetched = resp.json()
    assert fetched["id"] == job_id

    # 5. Update the job status
    resp = client.patch(f"/jobs/{job_id}", json={"status": "running"}, headers=_auth_headers(user_token))
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["status"] == "running"

    # 6. Delete the job
    resp = client.delete(f"/jobs/{job_id}", headers=_auth_headers(user_token))
    assert resp.status_code == 204

    # 7. Verify it is gone
    resp = client.get(f"/jobs/{job_id}", headers=_auth_headers(user_token))
    assert resp.status_code == 404

def test_job_cross_user_access(user_token, other_user_token, admin_token):
    # Create a scan and a job for the first user
    resp = client.post("/scans/demo", headers=_auth_headers(user_token))
    scan = resp.json()
    scan_id = scan["id"]
    job_payload = {"scan_id": scan_id, "status": "pending"}
    resp = client.post("/jobs", json=job_payload, headers=_auth_headers(user_token))
    job = resp.json()
    job_id = job["id"]

    # Other user should receive 403 when accessing the job
    resp = client.get(f"/jobs/{job_id}", headers=_auth_headers(other_user_token))
    assert resp.status_code == 403

    # Admin should be able to access the job
    resp = client.get(f"/jobs/{job_id}", headers=_auth_headers(admin_token))
    assert resp.status_code == 200
    admin_view = resp.json()
    assert admin_view["id"] == job_id
    assert admin_view["owner_id"] == "user-123"
