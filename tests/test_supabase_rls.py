import os
import uuid
import pytest
import httpx
from backend.app.supabase_client import (
    insert_scan,
    select_scans,
    update_scan,
    delete_scan,
    admin_create_user,
    SUPABASE_URL,
    SUPABASE_ANON_KEY,
    SUPABASE_SERVICE_KEY,
)

# Helper to sign up a user via Supabase Auth (anon key)
def _signup_user(email: str, password: str) -> dict:
    url = f"{SUPABASE_URL}/auth/v1/signup"
    headers = {"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    resp = httpx.post(url, json={"email": email, "password": password}, headers=headers)
    resp.raise_for_status()
    return resp.json()

# Helper to obtain a JWT token for a user (login)
def _login_user(email: str, password: str) -> str:
    url = f"{SUPABASE_URL}/auth/v1/token"
    headers = {"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    data = {
        "email": email,
        "password": password,
        "grant_type": "password",
    }
    resp = httpx.post(url, json=data, headers=headers)
    resp.raise_for_status()
    return resp.json()["access_token"]

# Helper to create a random user via Supabase Auth (anon sign‑up).
# Helper to create a random user via Supabase Auth (anon sign‑up) and obtain token.
def _create_user() -> tuple:
    email = f"test_{uuid.uuid4().hex[:8]}@example.com"
    password = "TestPass123!"
    # Sign up (returns user + session)
    resp = _signup_user(email, password)
    token = resp.get("access_token") or resp["session"]["access_token"]
    uid = resp["user"]["id"] if "user" in resp else resp["id"]
    return uid, token




@pytest.fixture(scope="module")
def service_client():
    url = os.getenv("SUPABASE_URL")
    service = os.getenv("SUPABASE_SERVICE_KEY")
    if not url or not service:
        return None
    return create_client(url, service)

def test_user_isolation():
    # Create two normal users.
    uid_a, token_a = _create_user()
    uid_b, token_b = _create_user()

    # User A inserts a scan.
    scan_a = insert_scan({"target": "127.0.0.1", "findings": [], "status": "queued"}, token_a)
    assert scan_a["owner_id"] == uid_a

    # User B inserts a scan.
    scan_b = insert_scan({"target": "127.0.0.2", "findings": [], "status": "queued"}, token_b)
    assert scan_b["owner_id"] == uid_b

    # Each user should only see their own scan.
    scans_a = select_scans(token_a)
    assert any(s["id"] == scan_a["id"] for s in scans_a)
    assert not any(s["id"] == scan_b["id"] for s in scans_a)

    scans_b = select_scans(token_b)
    assert any(s["id"] == scan_b["id"] for s in scans_b)
    assert not any(s["id"] == scan_a["id"] for s in scans_b)

    # User A attempts to update User B's scan – should raise an exception.
    with pytest.raises(Exception):
        update_scan(scan_b["id"], {"status": "completed"}, token_a)

    # Cleanup: delete own scans.
    delete_scan(scan_a["id"], token_a)
    delete_scan(scan_b["id"], token_b)

    # Create two normal users.
    uid_a, token_a = _create_user(supabase_client)
    uid_b, token_b = _create_user(supabase_client)

    # User A inserts a scan.
    scan_a = insert_scan({"target": "127.0.0.1", "findings": [], "status": "queued"}, token_a)
    assert scan_a["owner_id"] == uid_a

    # User B inserts a scan.
    scan_b = insert_scan({"target": "127.0.0.2", "findings": [], "status": "queued"}, token_b)
    assert scan_b["owner_id"] == uid_b

    # Each user should only see their own scan.
    scans_a = select_scans(token_a)
    assert any(s["id"] == scan_a["id"] for s in scans_a)
    assert not any(s["id"] == scan_b["id"] for s in scans_a)

    scans_b = select_scans(token_b)
    assert any(s["id"] == scan_b["id"] for s in scans_b)
    assert not any(s["id"] == scan_a["id"] for s in scans_b)

    # User A attempts to update User B's scan – should raise an exception.
    with pytest.raises(Exception):
        update_scan(scan_b["id"], {"status": "completed"}, token_a)

    # Cleanup: delete own scans.
    delete_scan(scan_a["id"], token_a)
    delete_scan(scan_b["id"], token_b)

def test_admin_can_access_all():
    if not SUPABASE_SERVICE_KEY:
        pytest.skip("Service role key not configured – admin tests skipped")
    # Create an admin user via admin helper.
    admin_email = f"admin_{uuid.uuid4().hex[:8]}@example.com"
    admin_password = "AdminPass123!"
    admin_user = admin_create_user(admin_email, admin_password, role="admin")
    admin_uid = admin_user["id"] if "id" in admin_user else admin_user.get("user", {}).get("id")
    # Login admin to obtain token.
    admin_token = _login_user(admin_email, admin_password)

    # Normal user creates a scan.
    uid, token = _create_user()
    scan = insert_scan({"target": "127.0.0.3", "findings": [], "status": "queued"}, token)

    # Admin should be able to read, update, and delete the scan.
    scans = select_scans(admin_token)
    assert any(s["id"] == scan["id"] for s in scans)

    updated = update_scan(scan["id"], {"status": "completed"}, admin_token)
    assert updated["status"] == "completed"

    # Delete works.
    delete_scan(scan["id"], admin_token)

    # Clean up admin user.
    # Use service role to delete user.
    url = f"{SUPABASE_URL}/auth/v1/admin/users/{admin_uid}"
    resp = httpx.delete(url, headers={"apikey": SUPABASE_SERVICE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}"})
    resp.raise_for_status()
    if service_client is None:
        pytest.skip("Service role key not configured – admin tests skipped")
    # Create an admin user via the service client.
    admin_email = f"admin_{uuid.uuid4().hex[:8]}@example.com"
    admin_password = "AdminPass123!"
    admin_res = service_client.auth.sign_up(admin_email, admin_password)
    if admin_res.error:
        raise Exception(admin_res.error.message)
    admin_uid = admin_res.user.id
    # Promote to admin via metadata.
    meta_res = service_client.auth.api.update_user_by_id(
        admin_uid, {"app_metadata": {"role": "admin"}}
    )
    if meta_res.error:
        raise Exception(meta_res.error.message)
    admin_token = admin_res.session.access_token

    # Normal user creates a scan.
    uid, token = _create_user(supabase_client)
    scan = insert_scan({"target": "127.0.0.3", "findings": [], "status": "queued"}, token)

    # Admin should be able to read, update, and delete the scan.
    scans = select_scans(admin_token)
    assert any(s["id"] == scan["id"] for s in scans)

    updated = update_scan(scan["id"], {"status": "completed"}, admin_token)
    assert updated["status"] == "completed"

    # Delete works.
    delete_scan(scan["id"], admin_token)

    # Clean up admin user (optional).
    service_client.auth.api.delete_user(admin_uid)
