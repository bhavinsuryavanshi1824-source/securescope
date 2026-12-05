import os

from fastapi import APIRouter, Request, HTTPException, status

from backend.app.token_verification import (
    SigningKeysUnavailable,
    TokenError,
    verify_access_token,
)

router = APIRouter()


def verify_supabase_jwt(token: str) -> dict:
    """Validate a Supabase access token and return its claims.

    The signature, issuer, audience and expiry are checked against the
    project's signing keys. Raises TokenError when the token is not valid and
    SigningKeysUnavailable when the signing keys cannot be loaded.
    """
    return verify_access_token(
        token,
        supabase_url=os.getenv('SUPABASE_URL') or '',
        anon_key=os.getenv('SUPABASE_ANON_KEY'),
    )


def get_current_user(request: Request):
    """FastAPI dependency that extracts user info from Authorization header."""
    auth = request.headers.get("Authorization")
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = auth.split(" ", 1)[1]
    try:
        payload = verify_supabase_jwt(token)
    except SigningKeysUnavailable as exc:
        # The caller did nothing wrong, so this must not look like a rejected
        # token: the client would sign the user out for a server-side outage.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is temporarily unavailable.",
        ) from exc
    except TokenError as exc:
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
