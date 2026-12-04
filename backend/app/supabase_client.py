import os
import httpx
from typing import List, Dict, Any
import base64

from backend.app.token_verification import get_jwks, verify_access_token

# Load .env file (if present) to set environment variables
import pathlib
env_path = pathlib.Path(__file__).parents[2] / '.env'
if env_path.is_file():
    with open(env_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                key, val = line.split('=', 1)
                os.environ.setdefault(key, val)

# Lazy environment variable access functions – allows test monkeypatching after import.

def _get_supabase_url() -> str:
    url = os.getenv('SUPABASE_URL')
    if not url:
        raise RuntimeError('SUPABASE_URL not set')
    return url

def _get_supabase_anon_key() -> str:
    key = os.getenv('SUPABASE_ANON_KEY')
    if not key:
        raise RuntimeError('SUPABASE_ANON_KEY not set')
    return key

SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_ANON_KEY = os.getenv('SUPABASE_ANON_KEY')
SUPABASE_SERVICE_KEY = os.getenv('SUPABASE_SERVICE_KEY')  # optional, for admin ops

# Runtime checks moved to runtime functions to allow test monkeypatching

# Upstream statuses that describe the caller's own request and are relayed as-is.
# Everything else (5xx, unreachable host) is reported as 502 Bad Gateway.
_RELAYED_STATUSES = {400, 401, 403, 404, 409, 422}

# PostgREST answers every write with Prefer: return=minimal (no body) unless
# asked otherwise, so writes must request the affected rows explicitly.
_WRITE_METHODS = {'POST', 'PATCH', 'PUT', 'DELETE'}

# Upper bound for list queries; PostgREST would otherwise return every row.
DEFAULT_LIST_LIMIT = 100

# Newest rows first. Primary keys are random UUIDs, so their order says nothing
# about age; created_at is the timestamp the database sets on insert. The id is
# only a tiebreaker, so rows created in the same instant keep a stable order.
_NEWEST_FIRST = 'created_at.desc,id.desc'

# PostgREST/PostgreSQL codes that mean a table or column the application uses
# is missing from the database.
_SCHEMA_ERROR_CODES = {'PGRST204', 'PGRST205', '42703'}


class SupabaseError(Exception):
    """A Supabase/PostgREST operation failed.

    ``status_code`` is the HTTP status the API should return to the caller,
    ``upstream_status`` is what Supabase replied with (if anything) and
    ``code`` is the PostgREST/PostgreSQL error code when one was supplied.
    """

    def __init__(
        self,
        message: str,
        status_code: int = 502,
        upstream_status: int | None = None,
        code: str | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.upstream_status = upstream_status
        self.code = code


def _supabase_error(response: httpx.Response) -> SupabaseError:
    """Build a SupabaseError from an error response.

    Only the PostgREST ``message`` and ``code`` are kept; ``details`` and
    ``hint`` can contain row values and are never forwarded.
    """
    upstream = response.status_code
    message = f'Supabase request failed with status {upstream}.'
    code = None
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        raw_code = payload.get('code')
        if isinstance(raw_code, str) and raw_code:
            code = raw_code
        upstream_message = payload.get('message')
        if isinstance(upstream_message, str) and upstream_message:
            message = upstream_message
    if code:
        message = f'{message} ({code})'
    if code in _SCHEMA_ERROR_CODES:
        message = (
            f'{message} The database is missing a table or column this '
            'application expects; run the SQL in supabase/migrations.'
        )
    return SupabaseError(
        message,
        status_code=upstream if upstream in _RELAYED_STATUSES else 502,
        upstream_status=upstream,
        code=code,
    )


def _rows(data: Any, resource: str) -> List[Dict[str, Any]]:
    """Validate that Supabase returned a list of rows."""
    if not isinstance(data, list):
        raise SupabaseError(
            f'Supabase returned an unexpected response for {resource}.',
            status_code=502,
        )
    return data


def _first_row(data: Any, resource: str, status_code: int, message: str) -> Dict[str, Any]:
    """Return the single row Supabase should have returned, or raise."""
    rows = _rows(data, resource)
    if not rows or not isinstance(rows[0], dict):
        raise SupabaseError(message, status_code=status_code)
    return rows[0]


# Helper to build the Authorization header for a user token.
def _auth_header(token: str) -> Dict[str, str]:
    anon_key = _get_supabase_anon_key()
    return {'Authorization': f'Bearer {token}', 'apikey': anon_key}

# ---------- Token verification ----------
# Tokens are verified by backend.app.token_verification, the same module the
# API's auth dependency uses, so a token is accepted or rejected identically
# on every path.

def _load_jwks() -> Dict[str, Any]:
    """Return the project's signing keys, fetching them again."""
    return get_jwks(force=True)


def _verify_token(token: str) -> Dict[str, Any]:
    """Verify JWT signature, issuer, audience and expiry.

    Returns the claims, or raises TokenError (a RuntimeError) when the token
    is not valid.
    """
    return verify_access_token(
        token,
        supabase_url=_get_supabase_url(),
        anon_key=_get_supabase_anon_key(),
    )

# Expose verification for testing

def verify_token(token: str) -> Dict[str, Any]:
    """Public wrapper for JWT verification used in unit tests."""
    return _verify_token(token)

# Helper to extract owner_id (sub) from a verified JWT token.

def _uid_from_token(token: str) -> str:
    """Extract the user ID ('sub') from a verified JWT token."""
    payload = verify_token(token)
    sub = payload.get('sub')
    if not sub:
        raise RuntimeError('Token does not contain sub claim')
    return sub

    """Extract the 'sub' claim from a JWT token.
    Attempts unverified decode first (suitable for test tokens),
    falling back to full verification for production tokens.
    """
    # First try unverified decoding – works for simple test tokens.
    try:
        from backend.app.auth import _decode_unverified
        payload = _decode_unverified(token)
        sub = payload.get('sub')
        if sub:
            return sub
    except Exception:
        pass
    # If that fails, fall back to verification.
    try:
        payload = verify_token(token)
        sub = payload.get('sub')
        if not sub:
            raise RuntimeError('Token does not contain sub claim')
        return sub
    except Exception as e:
        raise RuntimeError(f'Unable to extract sub from token: {e}')

    """Return the 'sub' claim from a JWT token.
    Falls back to unverified decoding for test tokens.
    """
    try:
        payload = verify_token(token)
        sub = payload.get('sub')
        if not sub:
            raise RuntimeError('Token does not contain sub claim')
        return sub
    except Exception:
        # Fallback: decode without verification
        try:
            from backend.app.auth import _decode_unverified
            payload = _decode_unverified(token)
            sub = payload.get('sub')
            if not sub:
                raise RuntimeError('Fallback token missing sub')
            return sub
        except Exception as e:
            raise RuntimeError(f'Unable to extract sub from token: {e}')

    """Return the 'sub' claim from a verified JWT token.
    Raises RuntimeError if token is invalid or missing 'sub'.
    """
    payload = verify_token(token)
    sub = payload.get('sub')
    if not sub:
        raise RuntimeError('Token does not contain sub claim')
    return sub

# Generic request helper – raises SupabaseError when Supabase cannot serve the request.

def _request(method: str, path: str, token: str, json_body: Any = None, params: Dict[str, Any] = None) -> Any:
    """Perform a Supabase REST request and return the decoded JSON body.

    Returns a list of rows (empty when Supabase replies without a body).
    Raises SupabaseError when Supabase is unreachable or answers with a status
    outside the 2xx range.
    """
    try:
        base_url = _get_supabase_url()
        headers = _auth_header(token)
    except RuntimeError as exc:
        raise SupabaseError('Supabase is not configured.', status_code=500) from exc

    url = f"{base_url}/rest/v1{path}"
    headers['Content-Type'] = 'application/json'
    if method.upper() in _WRITE_METHODS:
        headers['Prefer'] = 'return=representation'

    try:
        with httpx.Client() as client:
            response = client.request(method, url, headers=headers, json=json_body, params=params)
    except httpx.RequestError as exc:
        raise SupabaseError('Unable to reach Supabase.', status_code=502) from exc

    # Only 2xx answers are successful. httpx does not follow redirects by
    # default, so a bodyless 3xx would otherwise look like an empty result and
    # turn a redirect into a false success: an empty read, or a 204 for a
    # DELETE that never happened.
    if not 200 <= response.status_code < 300:
        raise _supabase_error(response)

    # Supabase returns rows in a list; a write that matched nothing answers 204.
    if response.status_code == 204 or not response.content:
        return []
    try:
        return response.json()
    except ValueError as exc:
        raise SupabaseError(
            'Supabase returned an unreadable response.',
            status_code=502,
            upstream_status=response.status_code,
        ) from exc

# ---------- Scans ----------

def insert_scan(payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Insert a scan record in Supabase and return the stored row."""
    payload = payload.copy()
    payload['owner_id'] = _uid_from_token(token)
    data = _request('POST', '/scans', token, json_body=payload)
    return _first_row(data, 'scans', 502, 'Supabase did not return the created scan.')

def select_scans(token: str, project_id: str | None = None, limit: int = DEFAULT_LIST_LIMIT) -> List[Dict[str, Any]]:
    """Return the scans visible to this token, newest first."""
    params: Dict[str, Any] = {'order': _NEWEST_FIRST, 'limit': limit}
    if project_id is not None:
        params['project_id'] = f'eq.{project_id}'
    return _rows(_request('GET', '/scans', token, params=params), 'scans')

def select_scan(scan_id: str, token: str) -> Dict[str, Any]:
    """Return one scan, or raise a 404 SupabaseError when it is not visible."""
    params = {'id': f'eq.{scan_id}', 'limit': 1}
    return _first_row(_request('GET', '/scans', token, params=params), 'scans', 404, 'Scan not found')

def update_scan(scan_id: str, payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Update a scan and return the stored row."""
    payload = {k: v for k, v in payload.items() if k != 'owner_id'}
    data = _request('PATCH', '/scans', token, json_body=payload, params={'id': f'eq.{scan_id}'})
    return _first_row(data, 'scans', 404, 'Scan not found.')

def delete_scan(scan_id: str, token: str) -> None:
    """Delete a scan."""
    _request('DELETE', '/scans', token, params={'id': f'eq.{scan_id}'})

# ---------- Projects ----------

def insert_project(payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Insert a project in Supabase and return the stored row."""
    payload = payload.copy()
    payload['owner_id'] = _uid_from_token(token)
    data = _request('POST', '/projects', token, json_body=payload)
    return _first_row(data, 'projects', 502, 'Supabase did not return the created project.')

def select_projects(token: str, limit: int = DEFAULT_LIST_LIMIT) -> List[Dict[str, Any]]:
    """Return the projects visible to this token, ordered by name."""
    params: Dict[str, Any] = {'order': 'name.asc', 'limit': limit}
    return _rows(_request('GET', '/projects', token, params=params), 'projects')

def select_project(project_id: str, token: str) -> Dict[str, Any]:
    """Return one project, or raise RuntimeError when it does not exist."""
    params = {'id': f'eq.{project_id}', 'limit': 1}
    rows = _rows(_request('GET', '/projects', token, params=params), 'projects')
    if not rows:
        raise RuntimeError('Project not found')
    return rows[0]

def update_project(project_id: str, payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Update a project and return the stored row."""
    params = {'id': f'eq.{project_id}'}
    rows = _rows(_request('PATCH', '/projects', token, json_body=payload, params=params), 'projects')
    if not rows:
        raise RuntimeError('Project not found')
    return rows[0]

def delete_project(project_id: str, token: str) -> None:
    """Delete a project."""
    _request('DELETE', '/projects', token, params={'id': f'eq.{project_id}'})

# ---------- Jobs ----------

def insert_job(payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Insert a job record in Supabase and return the stored row."""
    payload = payload.copy()
    payload['owner_id'] = _uid_from_token(token)
    data = _request('POST', '/jobs', token, json_body=payload)
    return _first_row(data, 'jobs', 502, 'Supabase did not return the created job.')

def select_jobs(token: str, limit: int = DEFAULT_LIST_LIMIT) -> List[Dict[str, Any]]:
    """Return the jobs visible to this token, newest first."""
    params: Dict[str, Any] = {'order': _NEWEST_FIRST, 'limit': limit}
    return _rows(_request('GET', '/jobs', token, params=params), 'jobs')

def select_active_jobs(token: str, limit: int = DEFAULT_LIST_LIMIT) -> List[Dict[str, Any]]:
    """Return the caller's jobs that are queued or running, newest first.

    Only the columns the scan limits look at are requested, and the status
    filter is applied by PostgREST, so the limit does not depend on how many
    finished jobs the caller has.
    """
    params: Dict[str, Any] = {
        'status': 'in.(queued,running)',
        'order': _NEWEST_FIRST,
        'limit': limit,
        'select': 'id,owner_id,scan_type,target,project_id,status,created_at,started_at',
    }
    return _rows(_request('GET', '/jobs', token, params=params), 'jobs')

def select_job(job_id: str, token: str) -> Dict[str, Any]:
    """Return one job, or raise a 404 SupabaseError when it is not visible."""
    params = {'id': f'eq.{job_id}', 'limit': 1}
    return _first_row(_request('GET', '/jobs', token, params=params), 'jobs', 404, 'Job not found')

def update_job(job_id: str, payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Update a job record and return the stored row."""
    payload = {k: v for k, v in payload.items() if k != 'owner_id'}
    data = _request('PATCH', '/jobs', token, json_body=payload, params={'id': f'eq.{job_id}'})
    return _first_row(data, 'jobs', 404, 'Job not found.')

def delete_job(job_id: str, token: str) -> None:
    """Delete a job."""
    _request('DELETE', '/jobs', token, params={'id': f'eq.{job_id}'})

def delete_jobs_for_scan(scan_id: str, token: str) -> None:
    """Delete the jobs that produced a scan."""
    _request('DELETE', '/jobs', token, params={'scan_id': f'eq.{scan_id}'})

# ---------- Admin helper (requires service role key) ----------
if SUPABASE_SERVICE_KEY:
    def _admin_header() -> Dict[str, str]:
        return {'apikey': SUPABASE_SERVICE_KEY, 'Authorization': f'Bearer {SUPABASE_SERVICE_KEY}'}

    def admin_create_user(email: str, password: str, role: str = 'admin') -> Dict[str, Any]:
        """Create a user with the service key, then set app_metadata.role.
        This is **server‑side only** and must never be exposed to the client.
        """
        url = f"{SUPABASE_URL}/auth/v1/signup"
        payload = {'email': email, 'password': password}
        with httpx.Client() as client:
            resp = client.post(url, headers=_admin_header(), json=payload)
            resp.raise_for_status()
            user = resp.json()['user']
            uid = user['id']
        meta_url = f"{SUPABASE_URL}/auth/v1/admin/users/{uid}"
        meta_payload = {'app_metadata': {'role': role}}
        with httpx.Client() as client:
            meta_resp = client.put(meta_url, headers=_admin_header(), json=meta_payload)
            meta_resp.raise_for_status()
            return meta_resp.json()
else:
    admin_create_user = None  # type: ignore
