"""Access token verification: ES256, issuer, audience, expiry and signature.

Tokens are signed with a locally generated ES256 (P-256) key, the algorithm the
connected Supabase project signs with, and are also checked against the key set
that project actually publishes.
"""

import base64
import hashlib
import hmac
import json
import threading
import time
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt import PyJWK
from jwt.algorithms import ECAlgorithm

from backend.app import supabase_client, token_verification
from backend.app.auth import verify_supabase_jwt
from backend.app.main import app
from backend.app.supabase_client import verify_token
from backend.app.token_verification import (
    SigningKeysUnavailable,
    TokenError,
    allowed_algorithms,
    get_jwks,
    keys_for_algorithm,
    verify_access_token,
)

client = TestClient(app)

PROJECT_URL = "https://example.supabase.co"
ANON_KEY = "example-anon-key"
ISSUER = f"{PROJECT_URL}/auth/v1"
KID = "test-es256-key"

REAL_PROJECT_URL = "https://ctpvhgjvflmtsilumasu.supabase.co"
REAL_ISSUER = f"{REAL_PROJECT_URL}/auth/v1"

# The JWK set the connected Supabase project returned from
# /auth/v1/.well-known/jwks.json on 2026-12-03. It holds a public key only, so
# it is safe to keep here. No token for it can be made in a test; what is
# checked against it is that the backend loads it and rejects everything that
# does not match it.
REAL_PROJECT_JWKS = {
    "keys": [
        {
            "alg": "ES256",
            "crv": "P-256",
            "ext": True,
            "key_ops": ["verify"],
            "kid": "3754de0f-3f9b-4287-bd32-319216d13819",
            "kty": "EC",
            "use": "sig",
            "x": "Cv0MzRlcwT_4suwS6HCxVz9E8sLkNO8qS-aHk3b-DWk",
            "y": "sjZ0TU-EcWeJtg5e1fCnhXPH5mwhh6B6p2SlDxqW1bw",
        }
    ]
}
REAL_KID = REAL_PROJECT_JWKS["keys"][0]["kid"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _jwks_response(url, document):
    """A response the way httpx returns one, with its request attached."""
    return httpx.Response(200, json=document, request=httpx.Request("GET", url))


@pytest.fixture(scope="module")
def signing_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="module")
def other_signing_key():
    return ec.generate_private_key(ec.SECP256R1())


def public_jwk(signing_key, kid=KID):
    """Return the public half of a signing key as a JWK, as Supabase publishes it."""
    public = json.loads(ECAlgorithm.to_jwk(signing_key.public_key()))
    return {**public, "kid": kid, "alg": "ES256", "use": "sig", "key_ops": ["verify"]}


def public_pem(signing_key):
    """The public half of a signing key, PEM encoded."""
    return signing_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def es256_token(signing_key, kid=KID, drop=(), **overrides):
    """Return a token shaped like a Supabase access token, signed with ES256."""
    now = int(time.time())
    claims = {
        "sub": "user-123",
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "nbf": now - 5,
        "exp": now + 3600,
        "role": "authenticated",
        "email": "user@example.com",
        "app_metadata": {"provider": "email", "providers": ["email"]},
        "user_metadata": {"email_verified": True},
        "session_id": "11111111-2222-3333-4444-555555555555",
        "is_anonymous": False,
    }
    claims.update(overrides)
    for name in drop:
        claims.pop(name, None)
    return jwt.encode(claims, signing_key, algorithm="ES256", headers={"kid": kid})


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _segments(header, claims):
    return (
        f"{_b64(json.dumps(header, separators=(',', ':')).encode())}."
        f"{_b64(json.dumps(claims, separators=(',', ':')).encode())}"
    )


def hs256_token(secret, kid=KID, **overrides):
    """Build an HS256 token by hand, so a public key can be used as the secret."""
    now = int(time.time())
    claims = {
        "sub": "user-123",
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    signing_input = _segments({"alg": "HS256", "typ": "JWT", "kid": kid}, claims)
    signature = hmac.new(secret, signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64(signature)}"


def unsigned_token(kid=KID, **overrides):
    now = int(time.time())
    claims = {
        "sub": "user-123",
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    return _segments({"alg": "none", "typ": "JWT", "kid": kid}, claims) + "."


def tamper_payload(token, **changes):
    """Return a token whose payload was edited without touching the signature."""
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims.update(changes)
    return f"{header}.{_b64(json.dumps(claims, separators=(',', ':')).encode())}.{signature}"


@pytest.fixture
def es256_project(monkeypatch, signing_key):
    """Point both verifiers at a project that signs tokens with ES256."""
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"keys": [public_jwk(signing_key)]}))
    token_verification.reset_cache()
    return signing_key


@pytest.fixture
def real_project(monkeypatch):
    """Point both verifiers at the connected project and its real key set."""
    monkeypatch.setenv("SUPABASE_URL", REAL_PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps(REAL_PROJECT_JWKS))
    token_verification.reset_cache()
    return REAL_PROJECT_JWKS


# ---------- The real project's key set ----------


def test_real_project_key_set_allows_es256_only():
    assert allowed_algorithms(REAL_PROJECT_JWKS) == ["ES256"]


def test_real_project_key_is_usable_for_verification():
    key = PyJWK.from_dict(REAL_PROJECT_JWKS["keys"][0], "ES256").key
    pem = key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )

    assert pem.decode().startswith("-----BEGIN PUBLIC KEY-----")
    assert REAL_PROJECT_JWKS["keys"][0]["crv"] == "P-256"


def test_token_not_signed_by_the_real_project_key_is_rejected(real_project, other_signing_key):
    token = es256_token(other_signing_key, kid=REAL_KID, iss=REAL_ISSUER)

    with pytest.raises(TokenError) as excinfo:
        verify_supabase_jwt(token)

    # The published key was loaded and the signature was checked against it.
    assert "Signature verification failed" in str(excinfo.value.__cause__)


def public_key_as_hmac_secret(jwk_dict, form):
    """The public key of ``jwk_dict`` in a form an HMAC secret could be."""
    key = PyJWK.from_dict(jwk_dict, "ES256").key
    return {
        "pem": key.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ),
        # A DER public key without PEM armor is the form python-jose accepted
        # as an HMAC secret (CVE-2026-85394). The verifier builds its keys from
        # the JWK set alone, so this form is refused like the others.
        "der": key.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        ),
        "jwk": json.dumps(jwk_dict).encode(),
        "coordinates": (
            base64.urlsafe_b64decode(jwk_dict["x"] + "==")
            + base64.urlsafe_b64decode(jwk_dict["y"] + "==")
        ),
    }[form]


@pytest.mark.parametrize("secret_of", ["pem", "der", "jwk", "coordinates"])
def test_real_project_key_set_rejects_hs256_confusion(real_project, secret_of):
    jwk_dict = REAL_PROJECT_JWKS["keys"][0]
    secret = public_key_as_hmac_secret(jwk_dict, secret_of)
    token = hs256_token(secret, kid=REAL_KID, iss=REAL_ISSUER)

    with pytest.raises(TokenError):
        verify_supabase_jwt(token)

    response = client.get("/scans/", headers=_auth(token))
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid token"}


def test_real_project_key_set_rejects_an_unsigned_token(real_project):
    response = client.get("/scans/", headers=_auth(unsigned_token(kid=REAL_KID, iss=REAL_ISSUER)))

    assert response.status_code == 401


# ---------- A key set with more than one key type ----------


OCT_KID = "test-oct-key"
OCT_SECRET = b"a-shared-secret-of-at-least-32-bytes"


@pytest.fixture
def mixed_project(monkeypatch, signing_key):
    """A project whose key set holds an ES256 key and an HS256 key."""
    oct_key = {"kty": "oct", "k": _b64(OCT_SECRET), "alg": "HS256", "kid": OCT_KID}
    jwks = {"keys": [public_jwk(signing_key), oct_key]}
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps(jwks))
    token_verification.reset_cache()
    return jwks


def test_keys_for_algorithm_selects_by_key_type_and_alg():
    jwks = {
        "keys": [
            {"kty": "EC", "kid": "ec"},
            {"kty": "oct", "kid": "oct"},
            {"kty": "oct", "kid": "oct-for-es256", "alg": "ES256"},
            "not a key",
        ]
    }

    # The oct key that names ES256 is not offered either: its type cannot
    # verify that algorithm, whatever its ``alg`` says.
    assert [key["kid"] for key in keys_for_algorithm(jwks, "ES256")["keys"]] == ["ec"]
    assert [key["kid"] for key in keys_for_algorithm(jwks, "HS256")["keys"]] == ["oct"]
    assert keys_for_algorithm(jwks, "none")["keys"] == []
    assert keys_for_algorithm(jwks, None)["keys"] == []
    assert keys_for_algorithm(jwks, "RS256")["keys"] == []


def test_each_key_in_a_mixed_set_verifies_its_own_tokens(mixed_project, signing_key):
    tokens = [es256_token(signing_key), hs256_token(OCT_SECRET, kid=OCT_KID)]

    for token in tokens:
        assert verify_supabase_jwt(token)["sub"] == "user-123"
        claims = verify_access_token(token, supabase_url=PROJECT_URL, anon_key=ANON_KEY)
        assert claims["sub"] == "user-123"


@pytest.mark.parametrize("secret_of", ["pem", "der", "jwk", "coordinates"])
@pytest.mark.parametrize("kid", [KID, OCT_KID, None])
def test_a_mixed_key_set_rejects_hmac_signed_with_the_public_key(
    mixed_project, signing_key, secret_of, kid
):
    secret = public_key_as_hmac_secret(public_jwk(signing_key), secret_of)

    with pytest.raises(TokenError):
        verify_supabase_jwt(hs256_token(secret, kid=kid))


def test_a_token_of_an_algorithm_the_key_set_has_no_key_for_is_rejected(monkeypatch, signing_key):
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"keys": [public_jwk(signing_key)]}))
    token_verification.reset_cache()

    with pytest.raises(TokenError):
        verify_supabase_jwt(hs256_token(OCT_SECRET, kid=OCT_KID))


def test_a_key_that_names_another_algorithm_is_not_used(monkeypatch):
    # An oct key whose ``alg`` says ES256 cannot verify an HS256 token.
    oct_key = {"kty": "oct", "k": _b64(OCT_SECRET), "alg": "ES256", "kid": OCT_KID}
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"keys": [oct_key]}))
    token_verification.reset_cache()

    with pytest.raises(TokenError):
        verify_supabase_jwt(hs256_token(OCT_SECRET, kid=OCT_KID))


def test_a_token_is_checked_against_the_key_it_names(monkeypatch, signing_key, other_signing_key):
    jwks = {"keys": [public_jwk(signing_key), public_jwk(other_signing_key, kid="other-key")]}
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps(jwks))
    token_verification.reset_cache()

    # Signed with the second key, but naming the first one.
    with pytest.raises(TokenError):
        verify_supabase_jwt(es256_token(other_signing_key, kid=KID))

    # Each key still verifies the tokens that name it.
    assert verify_supabase_jwt(es256_token(signing_key))["sub"] == "user-123"
    assert verify_supabase_jwt(es256_token(other_signing_key, kid="other-key"))["sub"] == "user-123"


def test_a_key_that_cannot_be_loaded_is_a_server_error(monkeypatch, signing_key):
    unusable = {**public_jwk(signing_key), "x": ""}
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"keys": [unusable]}))
    token_verification.reset_cache()

    response = client.get("/scans/", headers=_auth(es256_token(signing_key)))

    assert response.status_code == 503
    with pytest.raises(SigningKeysUnavailable):
        verify_supabase_jwt(es256_token(signing_key))


def test_a_shared_secret_shorter_than_the_hash_is_not_used(monkeypatch):
    short = {"kty": "oct", "k": _b64(b"too-short"), "alg": "HS256", "kid": OCT_KID}
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"keys": [short]}))
    token_verification.reset_cache()

    response = client.get("/scans/", headers=_auth(hs256_token(b"too-short", kid=OCT_KID)))

    assert response.status_code == 503
    with pytest.raises(SigningKeysUnavailable):
        verify_supabase_jwt(hs256_token(b"too-short", kid=OCT_KID))


# ---------- ES256 tokens through the API ----------


@pytest.mark.parametrize("path", ["/scans/", "/jobs/", "/api/projects/"])
def test_es256_token_is_accepted_by_protected_endpoints(supabase, es256_project, path):
    response = client.get(path, headers=_auth(es256_token(es256_project)))

    assert response.status_code == 200
    assert response.json() == []


def test_es256_claims_reach_the_api(supabase, es256_project):
    payload = verify_supabase_jwt(es256_token(es256_project, email="analyst@example.com"))

    assert payload["sub"] == "user-123"
    assert payload["role"] == "authenticated"
    assert payload["email"] == "analyst@example.com"


def test_es256_token_with_an_at_hash_claim_is_accepted(supabase, es256_project):
    response = client.get("/scans/", headers=_auth(es256_token(es256_project, at_hash="ignored")))

    assert response.status_code == 200


def test_es256_token_can_store_a_scan(supabase, es256_project):
    token = es256_token(es256_project)

    queued = client.post("/scans/demo", headers=_auth(token))
    job = client.get(f"/jobs/{queued.json()['id']}", headers=_auth(token))
    scan = client.get(f"/scans/{job.json()['scan_id']}", headers=_auth(token))

    assert queued.status_code == 202
    assert job.json()["status"] == "completed"
    assert scan.status_code == 200
    assert scan.json()["owner_id"] == "user-123"


@pytest.mark.parametrize(
    "make_token",
    [
        pytest.param(lambda key, other: es256_token(key, exp=int(time.time()) - 10), id="expired"),
        pytest.param(lambda key, other: es256_token(key, nbf=int(time.time()) + 600), id="not-yet-valid"),
        pytest.param(lambda key, other: es256_token(key, iss="https://evil.example/auth/v1"), id="wrong-issuer"),
        pytest.param(lambda key, other: es256_token(key, aud="anon"), id="wrong-audience"),
        pytest.param(lambda key, other: es256_token(key, drop=("exp",)), id="no-expiry"),
        pytest.param(lambda key, other: es256_token(key, drop=("iss",)), id="no-issuer"),
        pytest.param(lambda key, other: es256_token(other), id="forged-signature"),
        pytest.param(lambda key, other: tamper_payload(es256_token(key), sub="user-456"), id="edited-payload"),
    ],
)
def test_invalid_es256_tokens_are_rejected(supabase, es256_project, other_signing_key, make_token):
    token = make_token(es256_project, other_signing_key)

    response = client.get("/scans/", headers=_auth(token))

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid token"}
    with pytest.raises(TokenError):
        verify_token(token)


def test_token_without_a_subject_is_rejected(supabase, es256_project):
    response = client.get("/scans/", headers=_auth(es256_token(es256_project, drop=("sub",))))

    assert response.status_code == 401
    assert response.json() == {"detail": "Token missing 'sub' claim"}


@pytest.mark.parametrize(
    "token",
    ["", "   ", "abc", "a.b.c", "not.a.token", "eyJhbGciOiJFUzI1NiJ9.e30", "Bearer abc"],
)
def test_malformed_tokens_are_rejected(supabase, es256_project, token):
    assert client.get("/scans/", headers=_auth(token)).status_code == 401
    with pytest.raises(TokenError):
        verify_token(token)


def test_confused_algorithm_is_rejected_not_crashed(es256_project):
    token = hs256_token(public_pem(es256_project))

    # The key set holds no key for HS256, so the token is refused before any
    # key is used.
    response = client.get("/scans/", headers=_auth(token))

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid token"}
    with pytest.raises(TokenError):
        verify_token(token)


def test_unsigned_token_is_rejected(supabase, es256_project):
    assert client.get("/scans/", headers=_auth(unsigned_token())).status_code == 401


def test_auth_and_data_client_judge_tokens_identically(es256_project, other_signing_key):
    cases = {
        "valid": (es256_token(es256_project), True),
        "expired": (es256_token(es256_project, exp=int(time.time()) - 10), False),
        "wrong issuer": (es256_token(es256_project, iss="https://evil.example/auth/v1"), False),
        "wrong audience": (es256_token(es256_project, aud="anon"), False),
        "forged": (es256_token(other_signing_key), False),
        "confused algorithm": (hs256_token(public_pem(es256_project)), False),
        "unsigned": (unsigned_token(), False),
    }

    for label, (token, valid) in cases.items():
        outcomes = []
        for verifier in (verify_supabase_jwt, verify_token):
            try:
                verifier(token)
                outcomes.append("accepted")
            except TokenError:
                outcomes.append("rejected")
        expected = ["accepted", "accepted"] if valid else ["rejected", "rejected"]
        assert outcomes == expected, label


# ---------- Loading the key set ----------


def test_key_set_is_fetched_from_supabase_and_cached(monkeypatch):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    token_verification.reset_cache()
    calls = []

    def fake_get(url, timeout=None):
        calls.append((url, timeout))
        return _jwks_response(url, REAL_PROJECT_JWKS)

    monkeypatch.setattr(token_verification.httpx, "get", fake_get)

    assert get_jwks() == REAL_PROJECT_JWKS
    assert get_jwks() == REAL_PROJECT_JWKS

    assert calls == [(f"{PROJECT_URL}/auth/v1/.well-known/jwks.json", 5.0)]


def test_key_set_is_fetched_again_after_the_cache_expires(monkeypatch):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    monkeypatch.setattr(token_verification, "JWKS_CACHE_TTL_SECONDS", 0)
    token_verification.reset_cache()
    calls = []

    def fake_get(url, timeout=None):
        calls.append(url)
        return _jwks_response(url, REAL_PROJECT_JWKS)

    monkeypatch.setattr(token_verification.httpx, "get", fake_get)

    get_jwks()
    get_jwks()

    assert len(calls) == 2


def test_unknown_key_id_triggers_one_more_fetch(monkeypatch, signing_key, other_signing_key):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    token_verification.reset_cache()
    responses = [
        {"keys": [public_jwk(signing_key)]},
        {"keys": [public_jwk(signing_key), public_jwk(other_signing_key, kid="promoted-key")]},
    ]

    def fake_get(url, timeout=None):
        return _jwks_response(url, responses.pop(0))

    monkeypatch.setattr(token_verification.httpx, "get", fake_get)

    # A signing key that was promoted after the cache was filled.
    payload = verify_supabase_jwt(es256_token(other_signing_key, kid="promoted-key"))

    assert payload["sub"] == "user-123"
    assert responses == []


def test_the_first_refresh_is_allowed_on_a_machine_that_has_just_started(
    monkeypatch, signing_key, other_signing_key
):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    # time.monotonic() counts from the machine's start, so a process can run
    # within the first minute of it. A key id it does not know must still
    # trigger one more fetch there.
    monkeypatch.setattr(token_verification, "time", SimpleNamespace(monotonic=lambda: 5.0))
    token_verification.reset_cache()
    responses = [
        {"keys": [public_jwk(signing_key)]},
        {"keys": [public_jwk(signing_key), public_jwk(other_signing_key, kid="promoted-key")]},
    ]

    def fake_get(url, timeout=None):
        return _jwks_response(url, responses.pop(0))

    monkeypatch.setattr(token_verification.httpx, "get", fake_get)

    payload = verify_supabase_jwt(es256_token(other_signing_key, kid="promoted-key"))

    assert payload["sub"] == "user-123"
    assert responses == []


def test_promoted_key_is_picked_up_by_concurrent_requests(
    monkeypatch, signing_key, other_signing_key
):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    token_verification.reset_cache()
    responses = [
        {"keys": [public_jwk(signing_key)]},
        {"keys": [public_jwk(signing_key), public_jwk(other_signing_key, kid="promoted-key")]},
    ]
    guard = threading.Lock()

    def slow_get(url, timeout=None):
        # Long enough for every request to have read the old key set first.
        time.sleep(0.2)
        with guard:
            return _jwks_response(url, responses.pop(0))

    monkeypatch.setattr(token_verification.httpx, "get", slow_get)
    token = es256_token(other_signing_key, kid="promoted-key")
    start = threading.Barrier(4)
    outcomes = []

    def verify():
        start.wait()
        try:
            outcomes.append(verify_supabase_jwt(token)["sub"])
        except TokenError as exc:
            outcomes.append(type(exc).__name__)

    threads = [threading.Thread(target=verify) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # Every request is served with the promoted key, and the key set was
    # fetched once at the start and once more after the promotion.
    assert outcomes == ["user-123"] * 4
    assert responses == []


def test_unknown_key_ids_do_not_cause_repeated_fetches(monkeypatch, signing_key, other_signing_key):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    token_verification.reset_cache()
    calls = []

    def fake_get(url, timeout=None):
        calls.append(url)
        return _jwks_response(url, {"keys": [public_jwk(signing_key)]})

    monkeypatch.setattr(token_verification.httpx, "get", fake_get)

    with pytest.raises(TokenError) as first:
        verify_supabase_jwt(es256_token(other_signing_key, kid="unknown-a"))
    with pytest.raises(TokenError) as second:
        verify_supabase_jwt(es256_token(other_signing_key, kid="unknown-b"))

    # The tokens were refused because their signature did not match, not
    # because the key set could not be loaded.
    assert not isinstance(first.value, SigningKeysUnavailable)
    assert not isinstance(second.value, SigningKeysUnavailable)
    # One initial fetch and one refresh; the second unknown key id is refused
    # without another fetch.
    assert len(calls) == 2


def test_signing_key_outage_is_a_server_error_not_an_invalid_token(monkeypatch):
    monkeypatch.delenv("SUPABASE_JWKS", raising=False)
    monkeypatch.setenv("SUPABASE_URL", PROJECT_URL)
    token_verification.reset_cache()

    def unreachable(url, timeout=None):
        raise httpx.ConnectError("no route to host")

    monkeypatch.setattr(token_verification.httpx, "get", unreachable)

    response = client.get("/scans/", headers=_auth("any-token"))

    assert response.status_code == 503
    assert response.json() == {"detail": "Authentication is temporarily unavailable."}
    with pytest.raises(SigningKeysUnavailable):
        verify_token("any-token")


def test_key_set_without_a_supported_key_is_a_server_error(monkeypatch):
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"keys": []}))
    token_verification.reset_cache()

    response = client.get("/scans/", headers=_auth("any-token"))

    assert response.status_code == 503


def test_unusable_key_set_document_is_rejected(monkeypatch):
    monkeypatch.setenv("SUPABASE_JWKS", json.dumps({"not": "a key set"}))
    token_verification.reset_cache()

    with pytest.raises(SigningKeysUnavailable):
        get_jwks()


# ---------- Ownership and key isolation ----------


def test_other_users_rows_stay_hidden_for_es256_tokens(supabase, es256_project):
    owner = es256_token(es256_project)
    other = es256_token(es256_project, sub="user-456")

    queued = client.post("/scans/demo", headers=_auth(owner))
    scan_id = client.get(f"/jobs/{queued.json()['id']}", headers=_auth(owner)).json()["scan_id"]

    assert client.get("/scans/", headers=_auth(other)).json() == []
    assert client.get(f"/scans/{scan_id}", headers=_auth(other)).status_code == 404
    assert client.delete(f"/scans/{scan_id}", headers=_auth(other)).status_code == 404
    assert len(supabase.tables["scans"]) == 1


def test_user_requests_never_carry_the_service_role_key(supabase, es256_project, monkeypatch):
    service_key = "service-role-secret-value"
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", service_key)
    assert not hasattr(supabase_client, "SUPABASE_SERVICE_KEY")
    token = es256_token(es256_project)

    queued = client.post("/scans/demo", headers=_auth(token))
    listed = client.get("/scans/", headers=_auth(token))
    jobs = client.get("/jobs/", headers=_auth(token))

    assert queued.status_code == 202
    assert listed.status_code == 200
    assert jobs.status_code == 200
    assert supabase.requests
    for request in supabase.requests:
        assert request["headers"]["apikey"] == ANON_KEY
        assert request["headers"]["Authorization"] == f"Bearer {token}"
        assert service_key not in json.dumps(request)
    assert service_key not in listed.text
    assert service_key not in jobs.text
