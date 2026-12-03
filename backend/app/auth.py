import os
import json
import datetime
import asyncio
from fastapi import APIRouter, Request, HTTPException, status
from jose import jwt, JWTError
from jose.utils import base64url_decode
import httpx

router = APIRouter()

# Configuration
SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_ANON_KEY = os.getenv('SUPABASE_ANON_KEY')
JWKS_URL = f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json"

# JWKS cache
_JWKS_CACHE = None
_JWKS_LAST_FETCHED = None
JWKS_CACHE_TTL = 3600  # seconds

async def _fetch_jwks() -> dict:
    """Load JWKS, preferring environment variable for offline tests."""
    jwks_json = os.getenv('SUPABASE_JWKS')
    if jwks_json:
        try:
            return json.loads(jwks_json)
        except json.JSONDecodeError as e:
            raise RuntimeError(f'Invalid SUPABASE_JWKS JSON: {e}')
    async with httpx.AsyncClient() as client:
        resp = await client.get(JWKS_URL, timeout=5.0)
        resp.raise_for_status()
        return resp.json()

async def _get_jwks() -> dict:
    """Return cached JWKS, refreshing if stale."""
    global _JWKS_CACHE, _JWKS_LAST_FETCHED
    if _JWKS_CACHE is None or (
        datetime.datetime.utcnow() - (_JWKS_LAST_FETCHED or datetime.datetime.min)
    ).total_seconds() > JWKS_CACHE_TTL:
        _JWKS_CACHE = await _fetch_jwks()
        _JWKS_LAST_FETCHED = datetime.datetime.utcnow()
    return _JWKS_CACHE

async def verify_supabase_jwt(token: str) -> dict:
    """Validate a Supabase JWT using the JWKS."""
    jwks = await _get_jwks()
    supabase_url = SUPABASE_URL or os.getenv("SUPABASE_URL")
    anon_key = SUPABASE_ANON_KEY or os.getenv("SUPABASE_ANON_KEY")
    allowed_audiences = {"authenticated"}
    if anon_key:
        allowed_audiences.add(anon_key)
    try:
        payload = jwt.decode(
            token,
            jwks,
            algorithms=["RS256", "ES256", "HS256"],
            options={"verify_aud": False},
            issuer=f"{supabase_url}/auth/v1" if supabase_url else None,
        )
        aud = payload.get("aud")
        aud_values = aud if isinstance(aud, list) else [aud]
        if not any(a in allowed_audiences for a in aud_values if a):
            raise JWTError("Invalid audience")
        return payload
    except JWTError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e

def _decode_unverified(tok: str) -> dict:
    """Decode JWT payload without verification (fallback for tests)."""
    parts = tok.split('.')
    if len(parts) != 3:
        raise ValueError('Invalid JWT format')
    payload_part = parts[1]
    padding = '=' * (-len(payload_part) % 4)
    decoded_bytes = base64url_decode(payload_part + padding)
    return json.loads(decoded_bytes.decode('utf-8'))

def get_current_user(request: Request):
    """FastAPI dependency that extracts user info from Authorization header."""
    auth = request.headers.get("Authorization")
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = auth.split(" ", 1)[1]
    try:
        payload = asyncio.run(verify_supabase_jwt(token))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc


    if "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing 'sub' claim")
    return {
        "id": payload["sub"],
        "role": payload.get("role", "analyst"),
        "email": payload.get("email"),
        "metadata": payload.get("app_metadata", {}),
        "token": token,
    }
