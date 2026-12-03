import os
import json
import asyncio
from pathlib import Path

# Load .env manually (no external deps)
def load_env_file():
    env_path = Path(__file__).resolve().parents[1] / '.env'
    if not env_path.is_file():
        return
    for line in env_path.read_text().splitlines():
        if line.strip() and not line.startswith('#') and '=' in line:
            key, val = line.split('=', 1)
            os.environ.setdefault(key.strip(), val.strip())

load_env_file()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
# Load dedicated test accounts (must exist in Supabase Dashboard)
E2E_USER1_EMAIL = os.getenv("E2E_USER1_EMAIL")
E2E_USER1_PASSWORD = os.getenv("E2E_USER1_PASSWORD")
E2E_USER2_EMAIL = os.getenv("E2E_USER2_EMAIL")
E2E_USER2_PASSWORD = os.getenv("E2E_USER2_PASSWORD")

import httpx

# Helper to print concise success/failure
def ok(label: str, condition: bool, detail: str = ""):
    # Print concise result; include detail only for failures
    mark = "✅" if condition else "❌"
    print(f"{label}: {mark}{' ' + detail if detail and not condition else ''}")
    return condition


async def supabase_post(path: str, json_body: dict):
    async with httpx.AsyncClient() as client:
        # Ensure proper Supabase signup payload
        payload = json_body.copy()
        # Include empty options if not provided to avoid 400 errors
        payload.setdefault("options", {"data": {}})
        resp = await client.post(
            f"{SUPABASE_URL}{path}",
            headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
            json=payload,
        )
        return resp

async def supabase_signin(email: str, password: str):
    async with httpx.AsyncClient() as client:
        # Some Supabase deployments require the grant_type as a query param
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
            json={"email": email, "password": password},
        )
        return resp

async def supabase_reset(email: str):
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/recover",
            headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
            json={"email": email, "redirect_to": "http://localhost:5173/reset-confirm"},
        )
        return resp

async def api_request(method: str, path: str, token: str = None, json_body: dict = None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient() as client:
        resp = await client.request(method, f"{API_URL}{path}", headers=headers, json=json_body)
        return resp

async def main():
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise RuntimeError("Supabase URL or anon key not set in .env")

    if not all([E2E_USER1_EMAIL, E2E_USER1_PASSWORD, E2E_USER2_EMAIL, E2E_USER2_PASSWORD]):
        raise RuntimeError(
            "E2E test requires environment variables: E2E_USER1_EMAIL, E2E_USER1_PASSWORD, "
            "E2E_USER2_EMAIL, E2E_USER2_PASSWORD. Create these test accounts in Supabase Dashboard "
            "or via the UI before running the script."
        )

    # 0. Verify backend is reachable
    try:
        health = await api_request('GET', '/health')
    except httpx.RequestError:
        health = None
    if not health or health.status_code != 200:
        print('Backend health check failed. Start the FastAPI server with:')
        print('  uvicorn backend.app.main:app --reload')
        raise SystemExit(1)
    # 1. Use dedicated test accounts (must exist in Supabase Dashboard)
    user1 = {"email": E2E_USER1_EMAIL, "password": E2E_USER1_PASSWORD}
    user2 = {"email": E2E_USER2_EMAIL, "password": E2E_USER2_PASSWORD}
    # No signup performed to avoid email rate limits; proceed directly to login
    # 2. Login both users to obtain JWTs
    token1 = token2 = None
    for (u, label) in [(user1, "user1"), (user2, "user2")]:
        resp = await supabase_signin(u["email"], u["password"])
        if not ok(f"Login {label}", resp.status_code == 200 and "access_token" in resp.json(), resp.text[:200]):
            raise SystemExit(1)
        if label == "user1":
            token1 = resp.json()["access_token"]
        else:
            token2 = resp.json()["access_token"]
    # Remaining steps unchanged ...
    # 3. RLS isolation: user2 should not see user1 scan
    # Run a demo scan as user1
    scan_resp = await api_request("POST", "/scans/demo", token=token1)
    ok("Demo scan user1", scan_resp.status_code == 200, f"{scan_resp.status_code}")
    scan_id = scan_resp.json().get("id")

    # User2 tries to fetch the same scan – should be 403
    fetch_resp_u2 = await api_request("GET", f"/scans/{scan_id}", token=token2)
    ok("RLS isolation fetch scan", fetch_resp_u2.status_code == 403, f"{fetch_resp_u2.status_code}")

    # 4. Verify findings are present for user1
    fetch_resp_u1 = await api_request("GET", f"/scans/{scan_id}", token=token1)
    ok("Fetch scan details user1", fetch_resp_u1.status_code == 200, f"{fetch_resp_u1.status_code}")

    # 5. Check jobs endpoint (list jobs)
    jobs_resp = await api_request("GET", "/jobs", token=token1)
    ok("List jobs", jobs_resp.status_code == 200, f"{jobs_resp.status_code}")
    if jobs_resp.status_code == 200 and jobs_resp.json():
        job_id = jobs_resp.json()[0]["id"]
        job_detail = await api_request("GET", f"/jobs/{job_id}", token=token1)
        ok("Job detail", job_detail.status_code == 200, f"{job_detail.status_code}")

    # 6. Download reports (CSV & PDF)
    csv_resp = await api_request("GET", f"/scans/{scan_id}/report.csv", token=token1)
    ok("CSV report", csv_resp.status_code == 200, f"{csv_resp.status_code}")
    pdf_resp = await api_request("GET", f"/scans/{scan_id}/report.pdf", token=token1)
    ok("PDF report", pdf_resp.status_code == 200, f"{pdf_resp.status_code}")

    # 7. Password reset (trigger email)
    reset_resp = await supabase_reset(user1["email"])
    ok("Password reset email", reset_resp.status_code == 200, f"{reset_resp.status_code}")

    # 8. Cleanup: delete the demo scan
    del_resp = await api_request("DELETE", f"/scans/{scan_id}", token=token1)
    ok("Delete scan", del_resp.status_code in (200, 204), f"{del_resp.status_code}")

    print("All E2E steps completed.")

if __name__ == "__main__":
    asyncio.run(main())
