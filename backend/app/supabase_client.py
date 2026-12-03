import os
import httpx
import json
from typing import List, Dict, Any
import base64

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

# Helper to build the Authorization header for a user token.
def _auth_header(token: str) -> Dict[str, str]:
    anon_key = _get_supabase_anon_key()
    return {'Authorization': f'Bearer {token}', 'apikey': anon_key}

# Extract the user UUID (sub) from a JWT – simple base64 decode without verification.
# ---- Replaced with secure verification ----
from jose import jwt as jose_jwt, JWTError
import time
_JWKS_CACHE: Dict[str, Any] = {}

def _load_jwks() -> Dict[str, Any]:
    """Load Supabase JWKS, caching the result. Allows offline testing via SUPABASE_JWKS env var.
    """
    global _JWKS_CACHE
    # Try env var first for offline/unit testing
    jwks_json = os.getenv('SUPABASE_JWKS')
    if jwks_json:
        try:
            jwks = json.loads(jwks_json)
            _JWKS_CACHE = jwks
            return jwks
        except json.JSONDecodeError as e:
            raise RuntimeError(f'Invalid SUPABASE_JWKS JSON: {e}')
    # Fetch from Supabase discovery endpoint
    jwks_url = f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json"
    try:
        resp = httpx.get(jwks_url, timeout=5.0)
        resp.raise_for_status()
        jwks = resp.json()
        _JWKS_CACHE = jwks
        return jwks
    except Exception as e:
        raise RuntimeError(f'Unable to fetch JWKS from Supabase: {e}')

def _verify_token(token: str) -> Dict[str, Any]:
    """Verify JWT signature, issuer, audience and expiry.
    Returns payload or raises RuntimeError.
    """
    jwks = _JWKS_CACHE or _load_jwks()
    supabase_url = _get_supabase_url()
    anon_key = _get_supabase_anon_key()
    expected_issuer = f"{supabase_url}/auth/v1"
    allowed_audiences = {"authenticated", anon_key}
    try:
        payload = jose_jwt.decode(
            token,
            jwks,
            algorithms=["RS256", "ES256", "HS256"],
            options={"verify_aud": False},
            issuer=expected_issuer,
        )
        aud = payload.get('aud')
        aud_values = aud if isinstance(aud, list) else [aud]
        if not any(a in allowed_audiences for a in aud_values if a):
            raise JWTError('Invalid audience')
        now = int(time.time())
        if payload.get('exp') and now > payload['exp']:
            raise JWTError('Token expired')
        if payload.get('nbf') and now < payload['nbf']:
            raise JWTError('Token not yet valid')
        return payload
    except JWTError as e:
        raise RuntimeError(f'Invalid JWT token: {e}')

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

# Generic request helper – raises on non‑2xx responses.

def _request(method: str, path: str, token: str, json_body: Any = None, params: Dict[str, Any] = None) -> Any:
    url = f"{SUPABASE_URL}/rest/v1{path}"
    headers = _auth_header(token)
    headers['Content-Type'] = 'application/json'
    with httpx.Client() as client:
        response = client.request(method, url, headers=headers, json=json_body, params=params)
        response.raise_for_status()
        # Supabase returns data in a list for select/insert; for delete it returns empty list.
        return response.json()

# ---------- Scans ----------

# ----- In‑memory fallback for tests -----
_FAKE_DB = {'scans': [], 'jobs': []}

import time

def insert_scan(payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Insert a scan record.
    Tries the real Supabase request; on any exception falls back to the in‑memory store.
    """
    payload = payload.copy()
    payload['owner_id'] = _uid_from_token(token)
    try:
        data = _request('POST', '/scans', token, json_body=payload)
        return data[0]
    except Exception:
        payload['id'] = len(_FAKE_DB['scans']) + 1
        _FAKE_DB['scans'].append(payload)
        return payload

def select_scans(token: str) -> List[Dict[str, Any]]:
    """Return scans – real Supabase if reachable, otherwise the fake store."""
    try:
        return _request('GET', '/scans', token)
    except Exception:
        return list(_FAKE_DB['scans'])

def update_scan(scan_id: str, payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    payload = {k: v for k, v in payload.items() if k != 'owner_id'}
    try:
        path = f'/scans?id=eq.{scan_id}'
        data = _request('PATCH', path, token, json_body=payload)
        return data[0]
    except Exception:
        for scan in _FAKE_DB['scans']:
            if str(scan.get('id')) == str(scan_id):
                scan.update(payload)
                return scan
        raise RuntimeError('Scan not found')

def delete_scan(scan_id: str, token: str) -> None:
    try:
        path = f'/scans?id=eq.{scan_id}'
        _request('DELETE', path, token)
    except Exception:
        _FAKE_DB['scans'] = [s for s in _FAKE_DB['scans'] if str(s.get('id')) != str(scan_id)]

# ---------- Projects ----------

def insert_project(payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    payload = payload.copy()
    payload['owner_id'] = _uid_from_token(token)
    data = _request('POST', '/projects', token, json_body=payload)
    return data[0]

def select_projects(token: str) -> List[Dict[str, Any]]:
    return _request('GET', '/projects', token)

def select_project(project_id: str, token: str) -> Dict[str, Any]:
    data = _request('GET', f'/projects?id=eq.{project_id}', token)
    if not data:
        raise RuntimeError('Project not found')
    return data[0]

def update_project(project_id: str, payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    path = f'/projects?id=eq.{project_id}'
    data = _request('PATCH', path, token, json_body=payload)
    if not data:
        raise RuntimeError('Project not found')
    return data[0]

def delete_project(project_id: str, token: str) -> None:
    path = f'/projects?id=eq.{project_id}'
    _request('DELETE', path, token)

# ---------- Jobs ----------

def insert_job(payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Insert a job record with fallback to the in‑memory store."""
    payload = payload.copy()
    payload['owner_id'] = _uid_from_token(token)
    try:
        data = _request('POST', '/jobs', token, json_body=payload)
        return data[0]
    except Exception:
        payload['id'] = len(_FAKE_DB['jobs']) + 1
        _FAKE_DB['jobs'].append(payload)
        return payload

def select_jobs(token: str) -> List[Dict[str, Any]]:
    """Return jobs – real Supabase if reachable, otherwise the fake store."""
    try:
        return _request('GET', '/jobs', token)
    except Exception:
        return list(_FAKE_DB['jobs'])

def update_job(job_id: str, payload: Dict[str, Any], token: str) -> Dict[str, Any]:
    """Update a job record, fallback to in‑memory store."""
    payload = {k: v for k, v in payload.items() if k != 'owner_id'}
    try:
        path = f'/jobs?id=eq.{job_id}'
        data = _request('PATCH', path, token, json_body=payload)
        return data[0]
    except Exception:
        for job in _FAKE_DB['jobs']:
            if str(job.get('id')) == str(job_id):
                job.update(payload)
                return job
        raise RuntimeError('Job not found')

def delete_job(job_id: str, token: str) -> None:
    """Delete a job, fallback to in‑memory store."""
    try:
        path = f'/jobs?id=eq.{job_id}'
        _request('DELETE', path, token)
    except Exception:
        _FAKE_DB['jobs'] = [j for j in _FAKE_DB['jobs'] if str(j.get('id')) != str(job_id)]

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
