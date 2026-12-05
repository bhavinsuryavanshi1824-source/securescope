"""End-to-end check of SecureScope against a live Supabase project.

It signs two existing accounts in, checks that the API accepts their tokens
and refuses invalid ones, refreshes an access token, runs a demo scan, checks
that the other user cannot see or change it, downloads both reports and
deletes the scan again.

Usage (from the project root, with the backend running):

    .venv/bin/python scripts/supabase_e2e_test.py

Required in .env or the environment:
    SUPABASE_URL, SUPABASE_ANON_KEY
    E2E_USER1_EMAIL, E2E_USER1_PASSWORD
    E2E_USER2_EMAIL, E2E_USER2_PASSWORD

Optional:
    API_URL                 backend address (default http://127.0.0.1:8000)
    E2E_JOB_TIMEOUT         seconds to wait for a scan job (default 60)
    E2E_SEND_RESET_EMAIL=1  also send a password-reset email to user 1

The script exits with status 1 when any check fails. It prints only token
headers and claims, never a token, and it deletes only the scan and job it
created itself.
"""

import asyncio
import base64
import json
import os
import time
import uuid
from pathlib import Path

import httpx


# Load .env manually (no external deps). Existing environment variables win.
def load_env_file():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, val = line.split("=", 1)
            val = val.strip()
            # A value may be quoted in .env; the quotes are not part of it.
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            os.environ.setdefault(key.strip(), val)


load_env_file()

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "").rstrip("/")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")
# A trailing slash here would turn every path into "//scans/" and earn a 307.
API_URL = (os.getenv("API_URL") or "http://127.0.0.1:8000").rstrip("/")
E2E_USER1_EMAIL = os.getenv("E2E_USER1_EMAIL")
E2E_USER1_PASSWORD = os.getenv("E2E_USER1_PASSWORD")
E2E_USER2_EMAIL = os.getenv("E2E_USER2_EMAIL")
E2E_USER2_PASSWORD = os.getenv("E2E_USER2_PASSWORD")
JOB_TIMEOUT = float(os.getenv("E2E_JOB_TIMEOUT") or 60)
RESET_REDIRECT = os.getenv("E2E_RESET_REDIRECT") or "http://localhost:5173/reset-confirm"

# Every route this script calls, with the success status the API documents.
# The script checks them against the running API's OpenAPI document before it
# sends anything, so a backend from another checkout fails with a clear
# message instead of a confusing 404 or 307 later on.
EXPECTED_ROUTES = (
    ("GET", "/health", "200"),
    ("GET", "/scans/", "200"),
    ("POST", "/scans/demo", "202"),
    ("POST", "/scans/real", "202"),
    ("GET", "/scans/{scan_id}", "200"),
    ("PATCH", "/scans/{scan_id}", "200"),
    ("DELETE", "/scans/{scan_id}", "204"),
    ("GET", "/scans/{scan_id}/findings/", "200"),
    ("GET", "/scans/{scan_id}/findings/{finding_idx}", "200"),
    ("GET", "/scans/{scan_id}/report.csv", "200"),
    ("GET", "/scans/{scan_id}/report.pdf", "200"),
    ("GET", "/jobs/", "200"),
    ("GET", "/jobs/{job_id}", "200"),
    ("GET", "/jobs/status/{job_id}", "200"),
    ("DELETE", "/jobs/{job_id}", "204"),
    ("GET", "/api/projects/", "200"),
    ("POST", "/api/projects/", "201"),
    ("GET", "/api/projects/{project_id}", "200"),
    ("PATCH", "/api/projects/{project_id}", "200"),
    ("DELETE", "/api/projects/{project_id}", "204"),
)

# A row the caller may not see is hidden by row level security, so the API
# answers 404. 403 only happens when RLS is off and the API's own ownership
# check refuses the row. Both are denials; neither reveals the other user's data.
DENIED = (403, 404)


class Results:
    """Counts the checks and keeps the failure lines for the summary."""

    def __init__(self):
        self.passed = 0
        self.failures = []

    def check(self, label, condition, detail=""):
        if condition:
            self.passed += 1
            print(f"{label}: PASS")
        else:
            self.failures.append(label)
            print(f"{label}: FAIL {detail}".rstrip())
        return bool(condition)


def is_uuid(value):
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value.lower()
    except (ValueError, AttributeError, TypeError):
        return False


def describe_token(token):
    """Summarise a token's header and claims without printing the token."""
    def segment(index):
        part = token.split(".")[index]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))

    header, claims = segment(0), segment(1)
    return (
        f"alg={header.get('alg')} kid={header.get('kid')} iss={claims.get('iss')} "
        f"aud={claims.get('aud')} sub={claims.get('sub')} exp={claims.get('exp')}"
    )


def error_detail(resp):
    """Return a short error description that never contains a token."""
    location = resp.headers.get("location")
    if 300 <= resp.status_code < 400:
        return f"status {resp.status_code} redirect to {location or '?'}"
    try:
        payload = resp.json()
    except ValueError:
        return f"status {resp.status_code}"
    if isinstance(payload, dict):
        for key in ("error_description", "msg", "message", "detail"):
            if payload.get(key):
                return f"status {resp.status_code}: {payload[key]}"
    return f"status {resp.status_code}"


def body_json(resp):
    """Return the JSON body of a response, or None when it has none."""
    try:
        return resp.json()
    except ValueError:
        return None


def ids_of(resp):
    """Return the ids in a list response, or an empty list."""
    payload = body_json(resp)
    if not isinstance(payload, list):
        return []
    return [row.get("id") for row in payload if isinstance(row, dict)]


class SupabaseAuth:
    """The three Supabase Auth calls the script makes."""

    def __init__(self, client):
        self.client = client
        self.headers = {"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"}

    async def sign_in(self, email, password):
        return await self.client.post(
            f"{SUPABASE_URL}/auth/v1/token",
            params={"grant_type": "password"},
            headers=self.headers,
            json={"email": email, "password": password},
        )

    async def refresh(self, refresh_token):
        return await self.client.post(
            f"{SUPABASE_URL}/auth/v1/token",
            params={"grant_type": "refresh_token"},
            headers=self.headers,
            json={"refresh_token": refresh_token},
        )

    async def send_reset(self, email):
        return await self.client.post(
            f"{SUPABASE_URL}/auth/v1/recover",
            headers=self.headers,
            json={"email": email, "redirect_to": RESET_REDIRECT},
        )


async def check_api_contract(api, results):
    """Compare the routes this script uses with the running API."""
    response = await api.request("GET", "/openapi.json")
    if response.status_code != 200:
        results.check("API contract available", False, error_detail(response))
        return False
    paths = body_json(response).get("paths", {})
    mismatches = []
    for method, path, status in EXPECTED_ROUTES:
        operation = paths.get(path, {}).get(method.lower())
        if operation is None:
            mismatches.append(f"{method} {path} is missing")
            continue
        declared = sorted(code for code in operation.get("responses", {}) if code.startswith("2"))
        if declared != [status]:
            mismatches.append(f"{method} {path} declares {declared or 'no'} success status, expected {status}")
    if mismatches:
        for line in mismatches:
            print(f"   {line}")
        results.check(
            "API contract matches this script",
            False,
            "start the backend from the same checkout as this script",
        )
        return False
    results.check("API contract matches this script", True)
    return True


async def sign_in(auth, results, label, email, password):
    response = await auth.sign_in(email, password)
    session = body_json(response) or {}
    if not results.check(
        f"Login {label}",
        response.status_code == 200 and bool(session.get("access_token")),
        error_detail(response),
    ):
        return None
    user_id = (session.get("user") or {}).get("id")
    if not results.check(f"Login {label} returns the user id", is_uuid(user_id), f"user.id={user_id!r}"):
        return None
    print(f"   {label} token: {describe_token(session['access_token'])}")
    print(f"   {label} id: {user_id}")
    return session


async def wait_for_job(api, results, token, job_id):
    """Poll the job until it is completed or failed; return the last job row."""
    deadline = time.monotonic() + JOB_TIMEOUT
    job = None
    while time.monotonic() < deadline:
        response = await api.request("GET", f"/jobs/{job_id}", headers=_bearer(token))
        if response.status_code == 200:
            job = body_json(response) or {}
            if job.get("status") in ("completed", "failed"):
                return job
        elif response.status_code in DENIED:
            break
        await asyncio.sleep(1)
    return job


def _bearer(token):
    return {"Authorization": f"Bearer {token}"} if token else {}


async def run_checks(api, auth, results):
    # 0. The backend must be reachable and be the version this script expects.
    health = await api.request("GET", "/health")
    if not results.check("Backend health", health.status_code == 200, error_detail(health)):
        return
    if not await check_api_contract(api, results):
        return

    # 1. Sign both users in with Supabase Auth.
    user1 = await sign_in(auth, results, "user1", E2E_USER1_EMAIL, E2E_USER1_PASSWORD)
    user2 = await sign_in(auth, results, "user2", E2E_USER2_EMAIL, E2E_USER2_PASSWORD)
    if not user1 or not user2:
        return
    token1 = user1["access_token"]
    token2 = user2["access_token"]
    user1_id = user1["user"]["id"]
    if not results.check("The two accounts are different", user1_id != user2["user"]["id"]):
        return

    # 2. The backend must accept the access token and refuse everything else.
    own = await api.request("GET", "/scans/", headers=_bearer(token1))
    results.check("Protected call with the access token", own.status_code == 200, error_detail(own))
    for label, bad in (
        ("no token", None),
        ("garbage token", "not-a-token"),
        ("edited signature", token1[:-6] + "AAAAAA"),
    ):
        refused = await api.request("GET", "/scans/", headers=_bearer(bad))
        results.check(f"Refuse {label}", refused.status_code == 401, error_detail(refused))

    # 3. Refresh: the browser exchanges the refresh token before the access
    #    token expires. The new token must work in place of the old one.
    refresh1 = user1.get("refresh_token")
    if not results.check("Refresh token issued", bool(refresh1), "login response had no refresh_token"):
        return
    refreshed = await auth.refresh(refresh1)
    new_session = body_json(refreshed) or {}
    if not results.check(
        "Refresh access token",
        refreshed.status_code == 200 and bool(new_session.get("access_token")),
        error_detail(refreshed),
    ):
        return
    new_token = new_session["access_token"]
    results.check("Refreshed token differs from the old one", new_token != token1)
    print(f"   refreshed token: {describe_token(new_token)}")
    after_refresh = await api.request("GET", "/scans/", headers=_bearer(new_token))
    results.check("Protected call with the refreshed token", after_refresh.status_code == 200, error_detail(after_refresh))
    token1 = new_token

    # 4. Run a demo scan as user1. Scans are queued as jobs, so the scan id
    #    comes from the completed job, never from the queued response.
    before = set(ids_of(await api.request("GET", "/scans/", headers=_bearer(token1), params={"limit": 500})))
    queued = await api.request("POST", "/scans/demo", headers=_bearer(token1))
    if not results.check("Queue demo scan user1", queued.status_code == 202, error_detail(queued)):
        return
    job = body_json(queued) or {}
    job_id = job.get("id")
    results.check(
        "Queued response is a job owned by user1",
        is_uuid(job_id)
        and job.get("status") in ("queued", "running")
        and job.get("scan_type") == "demo"
        and job.get("owner_id") == user1_id,
        f"job={job}",
    )
    if not is_uuid(job_id):
        return

    finished = await wait_for_job(api, results, token1, job_id)
    if not results.check(
        "Demo scan job completed",
        bool(finished) and finished.get("status") == "completed",
        f"job={finished}" if finished else "no job status received",
    ):
        await delete_job(api, results, token1, job_id)
        return
    scan_id = finished.get("scan_id")
    if not results.check("Completed job carries the scan id", is_uuid(scan_id), f"scan_id={scan_id!r}"):
        await delete_job(api, results, token1, job_id)
        return

    # 5. The owner can read the scan, its findings, its job and both reports.
    scan_resp = await api.request("GET", f"/scans/{scan_id}", headers=_bearer(token1))
    if not results.check("Fetch scan details user1", scan_resp.status_code == 200, error_detail(scan_resp)):
        await delete_scan(api, results, token1, scan_id, before)
        return
    scan = body_json(scan_resp) or {}
    findings = scan.get("findings")
    summary = scan.get("summary") or {}
    results.check("Scan belongs to user1", scan.get("owner_id") == user1_id, f"owner_id={scan.get('owner_id')!r}")
    results.check(
        "Scan holds its findings and summary",
        isinstance(findings, list)
        and len(findings) > 0
        and summary.get("total_findings") == len(findings),
        f"findings={type(findings).__name__} summary={summary}",
    )
    listed = await api.request("GET", "/scans/", headers=_bearer(token1))
    results.check("Scan appears in user1's list", scan_id in ids_of(listed), error_detail(listed))
    no_slash = await api.request("GET", "/scans", headers=_bearer(token1))
    results.check("Scan list without trailing slash (no redirect)", no_slash.status_code == 200, error_detail(no_slash))

    findings_resp = await api.request("GET", f"/scans/{scan_id}/findings/", headers=_bearer(token1))
    results.check(
        "List findings user1",
        findings_resp.status_code == 200 and len(body_json(findings_resp) or []) == len(findings or []),
        error_detail(findings_resp),
    )
    one_finding = await api.request("GET", f"/scans/{scan_id}/findings/0", headers=_bearer(token1))
    results.check("Fetch one finding user1", one_finding.status_code == 200, error_detail(one_finding))

    jobs_resp = await api.request("GET", "/jobs/", headers=_bearer(token1))
    results.check("List jobs", jobs_resp.status_code == 200 and job_id in ids_of(jobs_resp), error_detail(jobs_resp))
    jobs_no_slash = await api.request("GET", "/jobs", headers=_bearer(token1))
    results.check("Job list without trailing slash (no redirect)", jobs_no_slash.status_code == 200, error_detail(jobs_no_slash))
    status_resp = await api.request("GET", f"/jobs/status/{job_id}", headers=_bearer(token1))
    status_body = body_json(status_resp) or {}
    results.check(
        "Job status",
        status_resp.status_code == 200
        and status_body.get("status") == "completed"
        and status_body.get("scan_id") == scan_id,
        error_detail(status_resp),
    )

    csv_resp = await api.request("GET", f"/scans/{scan_id}/report.csv", headers=_bearer(token1))
    results.check(
        "CSV report",
        csv_resp.status_code == 200
        and csv_resp.headers.get("content-type", "").startswith("text/csv")
        and scan_id in csv_resp.headers.get("content-disposition", "")
        and len(csv_resp.content) > 0,
        error_detail(csv_resp),
    )
    pdf_resp = await api.request("GET", f"/scans/{scan_id}/report.pdf", headers=_bearer(token1))
    results.check(
        "PDF report",
        pdf_resp.status_code == 200
        and pdf_resp.headers.get("content-type", "").startswith("application/pdf")
        and pdf_resp.content[:5] == b"%PDF-"
        and scan_id in pdf_resp.headers.get("content-disposition", ""),
        error_detail(pdf_resp),
    )

    # 6. The other user must be refused everywhere. The scan is known to exist
    #    (user1 just read it), so a refusal here cannot be a false pass.
    u2_scan = await api.request("GET", f"/scans/{scan_id}", headers=_bearer(token2))
    results.check("RLS isolation fetch scan", u2_scan.status_code in DENIED, error_detail(u2_scan))
    print(f"   other user got {u2_scan.status_code} (404 = hidden by RLS, 403 = refused by the API)")
    u2_list = await api.request("GET", "/scans/", headers=_bearer(token2))
    results.check(
        "RLS isolation scan list",
        u2_list.status_code == 200 and scan_id not in ids_of(u2_list),
        error_detail(u2_list),
    )
    u2_findings = await api.request("GET", f"/scans/{scan_id}/findings/", headers=_bearer(token2))
    results.check("RLS isolation findings", u2_findings.status_code in DENIED, error_detail(u2_findings))
    for kind in ("csv", "pdf"):
        u2_report = await api.request("GET", f"/scans/{scan_id}/report.{kind}", headers=_bearer(token2))
        results.check(f"RLS isolation {kind.upper()} report", u2_report.status_code in DENIED, error_detail(u2_report))
    u2_patch = await api.request(
        "PATCH", f"/scans/{scan_id}", headers=_bearer(token2), json={"target": "changed-by-user2"}
    )
    results.check("RLS isolation patch scan", u2_patch.status_code in DENIED, error_detail(u2_patch))
    u2_delete = await api.request("DELETE", f"/scans/{scan_id}", headers=_bearer(token2))
    results.check("RLS isolation delete scan", u2_delete.status_code in DENIED, error_detail(u2_delete))
    u2_job = await api.request("GET", f"/jobs/{job_id}", headers=_bearer(token2))
    results.check("RLS isolation job", u2_job.status_code in DENIED, error_detail(u2_job))
    unchanged = await api.request("GET", f"/scans/{scan_id}", headers=_bearer(token1))
    results.check(
        "Scan unchanged after the other user's attempts",
        unchanged.status_code == 200 and (body_json(unchanged) or {}).get("target") == scan.get("target"),
        error_detail(unchanged),
    )

    # 7. Password reset (trigger email). Opt in, because it sends a real email.
    if os.getenv("E2E_SEND_RESET_EMAIL") == "1":
        reset_resp = await auth.send_reset(E2E_USER1_EMAIL)
        results.check("Password reset email", reset_resp.status_code == 200, error_detail(reset_resp))
    else:
        print("Password reset email: skipped (set E2E_SEND_RESET_EMAIL=1 to send one)")

    # 8. Cleanup: delete the demo scan and prove nothing else was touched.
    await delete_scan(api, results, token1, scan_id, before, job_id=job_id)


async def delete_job(api, results, token, job_id):
    """Remove a job this run created when no scan was produced."""
    response = await api.request("DELETE", f"/jobs/{job_id}", headers=_bearer(token))
    results.check("Delete leftover job", response.status_code == 204, error_detail(response))
    if response.status_code != 204:
        print(f"   job {job_id} was left in Supabase; delete it by that id")


async def delete_scan(api, results, token, scan_id, scans_before, job_id=None):
    """Delete the scan this run created and verify the user's other scans."""
    deleted = await api.request("DELETE", f"/scans/{scan_id}", headers=_bearer(token))
    results.check("Delete scan", deleted.status_code == 204, error_detail(deleted))
    if deleted.status_code != 204:
        print(f"   scan {scan_id} was left in Supabase; delete it by that id")
        return
    gone = await api.request("GET", f"/scans/{scan_id}", headers=_bearer(token))
    results.check("Deleted scan is gone", gone.status_code == 404, error_detail(gone))
    if job_id:
        job_gone = await api.request("GET", f"/jobs/{job_id}", headers=_bearer(token))
        results.check("Job is gone with its scan", job_gone.status_code == 404, error_detail(job_gone))
    after = set(ids_of(await api.request("GET", "/scans/", headers=_bearer(token), params={"limit": 500})))
    results.check(
        "No other scan was deleted",
        after == scans_before,
        f"before={sorted(scans_before)} after={sorted(after)}",
    )


async def main():
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise RuntimeError("Supabase URL or anon key not set in .env")

    if not all([E2E_USER1_EMAIL, E2E_USER1_PASSWORD, E2E_USER2_EMAIL, E2E_USER2_PASSWORD]):
        raise RuntimeError(
            "E2E test requires environment variables: E2E_USER1_EMAIL, E2E_USER1_PASSWORD, "
            "E2E_USER2_EMAIL, E2E_USER2_PASSWORD. Create these test accounts in Supabase Dashboard "
            "or via the UI before running the script."
        )

    results = Results()
    # Redirects are not followed: a 307 means the script and the API disagree
    # about a URL, which is a failure and must not be hidden.
    async with httpx.AsyncClient(base_url=API_URL, follow_redirects=False, timeout=30.0) as api:
        async with httpx.AsyncClient(follow_redirects=False, timeout=30.0) as auth_client:
            try:
                await run_checks(api, SupabaseAuth(auth_client), results)
            except httpx.RequestError as exc:
                results.check("Requests completed", False, f"{type(exc).__name__}: {exc}")

    total = results.passed + len(results.failures)
    print(f"\n{results.passed} of {total} checks passed.")
    if results.failures:
        print("Failed: " + ", ".join(results.failures))
        print("E2E FAILED")
        return 1
    print("All E2E steps completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
