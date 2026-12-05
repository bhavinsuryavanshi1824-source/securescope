"""Verification of Supabase access tokens against the project's signing keys.

Supabase signs access tokens with the project's current signing key and
publishes the matching public keys as a JWK set at
``{SUPABASE_URL}/auth/v1/.well-known/jwks.json``. Newer projects use an
asymmetric key (ES256 or RS256); older ones use a shared secret (HS256).

The API's auth dependency (``backend.app.auth``) and the Supabase data client
(``backend.app.supabase_client``) both verify tokens here, so a token is
accepted or rejected the same way on every path.
"""

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional

import httpx
import jwt as pyjwt
from jwt import PyJWK
from jwt.exceptions import InvalidKeyError, PyJWTError

JWKS_PATH = '/auth/v1/.well-known/jwks.json'
JWKS_TIMEOUT_SECONDS = 5.0

# Signing keys change rarely, so a fetched key set is reused for an hour.
JWKS_CACHE_TTL_SECONDS = 3600

# A token that names a key which is not cached triggers one more fetch, in
# case the key was promoted after the cache was filled. The fetch is allowed
# at most this often, so unknown key ids from clients cannot be used to make
# the server hammer Supabase.
JWKS_MIN_REFRESH_INTERVAL_SECONDS = 60

# The algorithms each JWK key type may be used with. A token's algorithm has
# to match the type of the key that verifies it, which is what stops a token
# signed with some other algorithm from being accepted.
_ALGORITHMS_BY_KEY_TYPE = {
    'EC': ('ES256', 'ES384', 'ES512'),
    'RSA': ('RS256', 'RS384', 'RS512'),
    'oct': ('HS256', 'HS384', 'HS512'),
}

# The algorithms Supabase issues access tokens with.
_SUPPORTED_ALGORITHMS = ('ES256', 'RS256', 'HS256')


class TokenError(RuntimeError):
    """The token is not a valid access token for this project."""


class SigningKeysUnavailable(TokenError):
    """The project's signing keys could not be loaded.

    This is a server-side problem, not the caller's, so callers should answer
    with a server error rather than with "unauthorized".
    """


_cache: Optional[Dict[str, Any]] = None
_cached_at = 0.0
# When the key set was last fetched again for a key id it did not hold.
# "Never" is minus infinity: time.monotonic() counts from the machine's
# start, so 0.0 would read as "a moment ago" on a machine that has just
# started, and the first refresh would be held back for a minute.
_last_refresh_attempt = float("-inf")

# Only one request fetches the key set at a time. The others wait for it and
# then use the result, so a cold start or a signing key that was promoted
# while several requests were in flight does not make some of them fail.
_cache_lock = threading.RLock()


def reset_cache() -> None:
    """Forget the cached key set. Used by tests and after configuration changes."""
    global _cache, _cached_at, _last_refresh_attempt
    _cache = None
    _cached_at = 0.0
    _last_refresh_attempt = float("-inf")


def _fetch_jwks() -> Dict[str, Any]:
    """Return the project's JWK set, from SUPABASE_JWKS or from Supabase."""
    override = os.getenv('SUPABASE_JWKS')
    if override:
        try:
            jwks = json.loads(override)
        except json.JSONDecodeError as exc:
            raise SigningKeysUnavailable('SUPABASE_JWKS is not valid JSON.') from exc
    else:
        supabase_url = os.getenv('SUPABASE_URL')
        if not supabase_url:
            raise SigningKeysUnavailable('SUPABASE_URL is not set.')
        url = f"{supabase_url.rstrip('/')}{JWKS_PATH}"
        try:
            response = httpx.get(url, timeout=JWKS_TIMEOUT_SECONDS)
            response.raise_for_status()
            jwks = response.json()
        except Exception as exc:
            raise SigningKeysUnavailable(
                'Unable to load the Supabase signing keys.'
            ) from exc

    if not isinstance(jwks, dict) or not isinstance(jwks.get('keys'), list):
        raise SigningKeysUnavailable(
            'Supabase returned an unexpected signing key document.'
        )
    return jwks


def get_jwks(force: bool = False) -> Dict[str, Any]:
    """Return the project's JWK set, fetching it when needed."""
    global _cache, _cached_at
    now = time.monotonic()
    if not force and _cache is not None and now - _cached_at < JWKS_CACHE_TTL_SECONDS:
        return _cache
    with _cache_lock:
        # Another request may have fetched the key set while this one waited.
        now = time.monotonic()
        if _cache is None or force or now - _cached_at >= JWKS_CACHE_TTL_SECONDS:
            _cache = _fetch_jwks()
            _cached_at = now
        return _cache


def allowed_algorithms(jwks: Dict[str, Any]) -> List[str]:
    """Return the algorithms the keys in this JWK set may verify tokens with."""
    algorithms: List[str] = []
    for key in jwks.get('keys', []):
        if not isinstance(key, dict):
            continue
        for algorithm in _ALGORITHMS_BY_KEY_TYPE.get(key.get('kty'), ()):
            if algorithm in _SUPPORTED_ALGORITHMS and algorithm not in algorithms:
                algorithms.append(algorithm)
    return algorithms


def _has_key(jwks: Dict[str, Any], kid: str) -> bool:
    return any(
        isinstance(key, dict) and key.get('kid') == kid
        for key in jwks.get('keys', [])
    )


def keys_for_algorithm(jwks: Dict[str, Any], algorithm: Any) -> Dict[str, Any]:
    """Return the keys of ``jwks`` that may verify a token signed with ``algorithm``.

    A key verifies only the algorithms its type allows: an ``oct`` key
    verifies HMAC, an ``EC`` or ``RSA`` key verifies its signature
    algorithms, and a key that names an ``alg`` verifies only that one. The
    token is checked against these keys alone, so it is never handed to a key
    of another type, whatever the JWT library would do with it.
    """
    if not isinstance(algorithm, str) or algorithm not in _SUPPORTED_ALGORITHMS:
        return {"keys": []}
    key_types = {
        key_type
        for key_type, algorithms in _ALGORITHMS_BY_KEY_TYPE.items()
        if algorithm in algorithms
    }
    keys = [
        key
        for key in jwks.get('keys', [])
        if isinstance(key, dict)
        and key.get('kty') in key_types
        and key.get('alg', algorithm) == algorithm
    ]
    return {"keys": keys}


def _token_kid(token: str) -> Optional[str]:
    """Return the key id a token names, without verifying the token."""
    try:
        kid = pyjwt.get_unverified_header(token).get('kid')
    except (PyJWTError, ValueError, TypeError):
        return None
    return kid if isinstance(kid, str) else None


def _key_set_with(kid: str) -> Optional[Dict[str, Any]]:
    """Return a key set that holds ``kid``, fetching it once more if needed.

    ``None`` means no further fetch is allowed at the moment, so the token
    that named the key has to be refused.
    """
    global _last_refresh_attempt
    with _cache_lock:
        if _cache is not None and _has_key(_cache, kid):
            # Another request refreshed the key set while this one waited.
            return _cache
        now = time.monotonic()
        if now - _last_refresh_attempt < JWKS_MIN_REFRESH_INTERVAL_SECONDS:
            return None
        _last_refresh_attempt = now
        return get_jwks(force=True)


# How PyJWT is asked to check a token. The signature is always verified; these
# settings cover the claims.
_DECODE_OPTIONS = {
    # The audience is checked after decoding, because a token may carry more
    # than one audience and this application accepts two.
    'verify_aud': False,
    # iat records when a token was issued; it is not a validity constraint,
    # and a token minted by a clock a moment ahead of this server would
    # otherwise be refused. nbf, which does mean "not before", is checked.
    'verify_iat': False,
    'require': ['exp', 'iss'],
    # A shared secret shorter than the hash it feeds, or an RSA key shorter
    # than 2048 bits, is refused instead of warned about.
    'enforce_minimum_key_length': True,
}


def _decode(
    token: str,
    jwks: Dict[str, Any],
    issuer: str,
    audiences: set,
) -> Dict[str, Any]:
    """Verify one token against one key set and return its claims."""
    if not allowed_algorithms(jwks):
        # For example a project that still signs with a shared secret: its
        # JWKS holds no key this application can verify with.
        raise SigningKeysUnavailable(
            'The project does not publish a supported signing key.'
        )

    try:
        header = pyjwt.get_unverified_header(token)
    except (PyJWTError, ValueError, TypeError) as exc:
        raise TokenError('The access token is not valid.') from exc
    algorithm = header.get('alg')

    # Only the keys that can verify this algorithm are used, and only that
    # algorithm is allowed. A token whose algorithm the key set has no key
    # for, such as HS256 next to an EC key, is refused here instead of being
    # handed to a key of the wrong type.
    keys = keys_for_algorithm(jwks, algorithm)['keys']
    if not keys:
        raise TokenError('The access token is not valid.')

    # A token that names a key is checked against that key alone. A token
    # that names no key, or one none of the candidates has, is tried against
    # each of them in turn.
    kid = header.get('kid')
    named = [key for key in keys if key.get('kid') == kid] if isinstance(kid, str) else []
    candidates = named or keys

    error: Optional[BaseException] = None
    usable = False
    for jwk in candidates:
        try:
            key = PyJWK.from_dict(jwk, algorithm)
        except (PyJWTError, ValueError, TypeError) as exc:
            # The key cannot be loaded at all.
            error = error or exc
            continue
        try:
            payload = pyjwt.decode(
                token,
                key,
                algorithms=[algorithm],
                options=_DECODE_OPTIONS,
                issuer=issuer,
            )
        except InvalidKeyError as exc:
            # The key loaded but cannot be used: it is too short, or of the
            # wrong shape for the algorithm.
            error = error or exc
            continue
        except (PyJWTError, ValueError, TypeError) as exc:
            # Anything that is not understood is rejected rather than allowed
            # through. Another key of the set may still verify the token.
            usable = True
            error = exc
            continue
        usable = True

        aud = payload.get('aud')
        aud_values = aud if isinstance(aud, list) else [aud]
        if not any(
            value in audiences for value in aud_values if isinstance(value, str)
        ):
            raise TokenError('The access token was issued for a different audience.')
        return payload

    if not usable:
        # Every key the token could have been verified with is unusable, which
        # is a problem with the key set rather than with the caller.
        raise SigningKeysUnavailable(
            'The project does not publish a usable signing key.'
        ) from error
    raise TokenError('The access token is not valid.') from error


def verify_access_token(
    token: str,
    *,
    supabase_url: str,
    anon_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the claims of a valid Supabase access token.

    The signature, issuer, audience and expiry are all checked. A token that
    fails any of them raises TokenError. SigningKeysUnavailable is raised when
    the project's signing keys cannot be loaded.
    """
    if not isinstance(token, str) or not token.strip():
        raise TokenError('No access token was provided.')

    issuer = f"{supabase_url.rstrip('/')}/auth/v1"
    audiences = {'authenticated'}
    if anon_key:
        audiences.add(anon_key)

    jwks = get_jwks()
    try:
        return _decode(token, jwks, issuer, audiences)
    except TokenError:
        kid = _token_kid(token)
        if kid is None or _has_key(jwks, kid):
            raise
        # The token names a key that is not in the cache. A signing key that
        # was promoted after the cache was filled looks exactly like this, so
        # the key set is fetched once more before the token is rejected.
        refreshed = _key_set_with(kid)
        if refreshed is None:
            raise
        return _decode(token, refreshed, issuer, audiences)
