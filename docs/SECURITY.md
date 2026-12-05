# Security

This document describes the security controls that exist in the released code (`main`, tag `v1.6.0`), and the limits of what has been verified. It separates three things:

- **Implemented:** a control that is in the repository or in the live configuration.
- **Not verified:** a control that exists but has not been exercised against a live service.
- **Recommendation:** a change that has not been made. Recommendations are collected at the end and are not described as if they were in place.

The full audit, with 123 recorded checks and 35 findings, is [SECURESCOPE_SECURITY_AUDIT.md](../SECURESCOPE_SECURITY_AUDIT.md). The audit was made on 2026-12-05 against commit `67500b2`. The code changed after that commit, and this document describes the released code: the changes are the ones marked "Addressed" in the findings table (F-02, F-16, F-19 to F-22) and one later fix to the timing of the first signing-key refresh (`cb538c0`), which is not a finding. The test suites in [TESTING.md](TESTING.md) were run against the released code on 2026-12-05. The audit report itself describes the earlier state and was not rewritten.

## Contents

- [Summary of implemented controls](#summary-of-implemented-controls)
- [Threat model](#threat-model)
- [Authentication](#authentication)
- [Authorization and ownership checks](#authorization-and-ownership-checks)
- [Row level security](#row-level-security)
- [Service-role key](#service-role-key)
- [Scanner safety](#scanner-safety)
- [Report safety](#report-safety)
- [Leon consent and data handling](#leon-consent-and-data-handling)
- [Input validation and error handling](#input-validation-and-error-handling)
- [Rate limits](#rate-limits)
- [Transport, CORS and headers](#transport-cors-and-headers)
- [Secrets](#secrets)
- [Known security limitations](#known-security-limitations)
- [Verification status](#verification-status)
- [Recommendations](#recommendations)
- [Reporting a vulnerability](#reporting-a-vulnerability)

## Summary of implemented controls

| Area | Control | Where |
| --- | --- | --- |
| Authentication | Supabase Auth with PKCE; every API token verified for signature, algorithm, issuer, audience and expiry against the project's JWK set | `backend/app/token_verification.py`, `auth.py` |
| Authorization | Every route compares `owner_id` with the token subject; list routes filter by owner; no route accepts a user id from the client | `backend/app/routers/`, `jobs.py`, `main.py`, `leon/context.py` |
| Database | Row level security on `scans`, `jobs` and `projects`, with 18 policies; the anonymous role can read nothing | Supabase, described in [DATABASE.md](DATABASE.md) |
| Scanner | Loopback targets only, validated in the route and again in the worker; argument list without a shell; 90-second timeout; non-root container user | `scanner/scanner.py`, `routers/scans.py`, `jobs.py`, `Dockerfile` |
| Reports | Ownership check before generation; CSV formula prefixes neutralised; PDF markup escaped; filename sanitised; output generated in memory | `main.py`, `reports/` |
| Leon | Two independent consents; no provider call without chat consent; bounded data summary; no tools; provider key and address never returned or logged | `backend/app/leon/` |
| Input validation | Pydantic models with length limits; Leon bodies reject unknown fields; Leon request bodies capped before they are buffered | `routers/`, `leon/router.py`, `leon/middleware.py` |
| Error handling | Fixed messages for project and report failures; PostgREST `details` and `hint` are never forwarded | `errors.py`, `supabase_client.py` |
| Rate limits | Scan creation and Leon chat, per user | `scan_limits.py`, `leon/limits.py` |
| Browser | User-controlled values are rendered as text; external links open with `rel="noopener noreferrer"` | `frontend/src/` |
| Transport | HTTPS to Supabase; frontend and API on one origin; three security headers on page responses; `Cache-Control: no-store` on proxied API paths | `frontend/vercel.json` |
| Secrets | No secret in the repository; `.env` files are ignored and excluded from the image; only the anon key is in the browser bundle | `.gitignore`, `.dockerignore`, `.env.example` |

## Threat model

### What the system protects

| Asset | Protected against | By |
| --- | --- | --- |
| User data: scan targets, findings, project names, job history | Another signed-in user reading or changing it | Row level security and the API's ownership checks |
| User data | The anonymous role | Row level security; no policy can be true without a user id |
| Access tokens | Forgery, replay with another algorithm, use for another project, expired tokens | JWK-based verification with an algorithm allow-list, issuer, audience and expiry checks |
| The scanner | Being used against third-party networks | Loopback-only validation, twice |
| Report downloads | Spreadsheet formula injection, PDF markup injection, path characters in the filename | Neutralisation, escaping, sanitisation |
| The AI provider key | Exposure to the browser or to logs | Server-side only; never returned by any route |
| User data sent to the AI provider | Being sent without permission | Two consent flags, checked before the provider call |

### What is out of scope

- A compromised user device or browser. The session is kept in `localStorage`, which any script running on the page can read.
- Anyone holding the Supabase service-role key, or management access to the Supabase, Vercel or Render accounts.
- Platform vulnerabilities in Supabase, Vercel, Render, Groq or Ollama.
- Large-scale denial of service. The API limits scan creation and Leon chat only, and those limits are per process.
- Account takeover through weak or reused passwords. There is no multi-factor authentication and no leaked-password check.

## Authentication

### Sign-in

- Email and password sign-in is handled by Supabase Auth. The application never sees or stores a password.
- Google sign-in uses the OAuth authorization code flow with PKCE. The application starts the flow and receives the session. The code checks the project's public settings first, so a disabled provider produces a message on the form.
- Password reset sends an email that returns to `/reset-confirm`, where the user chooses a new password. The link carries a short-lived session.
- Apple sign-in exists in the login page but is hidden (`APPLE_SIGN_IN_ENABLED` is `false`): the provider is disabled and the flow is untested.
- The Supabase client keeps the session in `localStorage`, refreshes the access token before it expires and picks up the session left by a callback link.

### Token verification

`backend/app/token_verification.py` is the only module that verifies tokens. The auth dependency and the data client both call it, so a token is accepted or refused the same way on every path.

| Check | Rule |
| --- | --- |
| Signature | Verified with the project's JWK set, by PyJWT 2.15.1 with `cryptography` |
| Algorithm | Must be one the key type allows: `EC` keys allow ES256, `RSA` keys allow RS256, `oct` keys allow HS256. A token is checked only against the keys of the set whose type and `alg` allow its algorithm, and is refused when the set has no such key |
| Key named by the token | A token that names a key is checked against that key alone |
| Key size | A shared secret shorter than 32 bytes, or an RSA key shorter than 2048 bits, is not used |
| Issuer | `{SUPABASE_URL}/auth/v1` |
| Audience | `authenticated`, or the configured anon key |
| Expiry | Required; `nbf` is checked when present |
| Subject | A token without `sub` is refused; a `sub` that is not a string is refused |

- The JWK set is cached for one hour. A token that names an unknown key triggers one more fetch, at most once a minute, to cover key rotation.
- A key set that cannot be loaded, that contains no supported key, or whose keys cannot be used, produces `503 Authentication is temporarily unavailable.` The frontend does not sign the user out on a `503`.
- `iat` is not treated as a validity constraint, so a token minted by a clock a moment ahead of this server is accepted. `nbf` and `exp` are checked with no leeway.

### Account-level settings

These are settings of the live Supabase project, recorded by the audit on 2026-12-05. They were not read again for this document.

| Setting | Value | Consequence |
| --- | --- | --- |
| Minimum password length | 6 | Weak passwords are accepted |
| Leaked-password check | Off | Known-breached passwords are accepted |
| CAPTCHA | Off | Sign-up, sign-in and reset can be automated |
| Multi-factor authentication | Not available in the application | A password is the only factor |
| Password change | Does not require the current password | A hijacked session can change the password |
| Session inactivity and lifetime limits | Off | A refresh token stays valid until it is rotated, reused or revoked |
| Security notification emails | Off | The user is not told when the password or email changes |

The application offers "sign out other sessions" under Settings.

## Authorization and ownership checks

Every route except `GET /`, `GET /health` and the documentation routes depends on `get_current_user`. The user id is the `sub` claim of the verified token.

| Route group | Check |
| --- | --- |
| Scan read, update, delete | `_owned_scan`: fetches the row with the caller's token, then requires `owner_id == sub` |
| Scan list | Filters the returned rows by `owner_id == sub` |
| Scan create (demo and real) | Sets `owner_id` from the token; resolves `project_id` through `_resolve_project`, which requires the project to be owned by the caller |
| Findings | `_get_scan_or_403`: the same check on the parent scan |
| Reports | `find_saved_scan`: the same check before any report is generated |
| Jobs | `_owned_job`: requires `owner_id == sub` |
| Projects | `_owned_project` for read, rename and delete; the list is filtered by owner |
| Leon | The conversation and both consent flags are keyed by the token subject; the context builder keeps only rows whose `owner_id` equals that subject |

Status codes:

- `401` for a missing header, an invalid token or a token without `sub`.
- `404` when row level security hides the row.
- `403` when the row is visible but the API's ownership check refuses it. With row level security enabled, another user's row is invisible, so a `403` appears only if a policy is missing or the caller holds the `admin` role.

The `admin` role is inert for ordinary tokens. Routes treat `role == "admin"` as a bypass, but the role comes from the token's `role` claim, which Supabase sets to `authenticated` or `anon`. No ordinary token reaches that branch, and `app_metadata.role`, which a user may carry, is not read.

No route accepts a user id in a request body or query. Leon's chat and consent bodies reject unknown fields, so a client cannot name a user, a scan or a purpose.

`tests/api_authz` checks these rules with two users, for every route that reads or writes data.

## Row level security

Row level security is the first authorization layer and the API's checks are the second. The policies are listed in [DATABASE.md](DATABASE.md#row-level-security).

- All three tables have row level security enabled.
- Every policy that can be true for a user token restricts rows to `owner_id = auth.uid()`.
- The anonymous role holds table privileges but no policy that can be true for it.
- The six `*_admin` policies test `auth.role() = 'admin'`, which no user token satisfies, so they never grant access.
- There are no views, security-definer functions or triggers in `public` that could bypass a policy.

**What has been verified.** On 2026-12-05 the policies were applied from `supabase/migrations` to an isolated PostgreSQL 16.2 server and exercised with two users, a token without a subject, the anonymous role, an admin claim and `service_role`. The other user read no row, changed no row and could not create a row for the first user; the owner could read, change and delete their own rows; the anonymous role read nothing and wrote nothing. The tests are `tests/db_rls`; see [TESTING.md](TESTING.md).

**What has not been verified.** A request from one real account against another account's rows has not been run through Supabase's own PostgREST and Auth. Isolation on the live database was checked with read-only SQL and simulated claims on 2026-12-04. `tests/hosted` runs the real chain and is skipped until a disposable project is configured.

## Service-role key

- The backend does not read a service-role key. Every data request carries the caller's access token, and `SUPABASE_SERVICE_KEY` is in no module, in neither `.env.example` nor the deployment guide's variable list.
- The helper that used the key, `admin_create_user`, was removed on 2026-12-05. No route, test or script called it.
- A service-role key bypasses row level security. If one is ever introduced it must stay server-side and must never be placed in a `VITE_*` variable.
- The audit found no service-role key in the repository or in the frontend build configuration.

## Scanner safety

| Control | Implementation |
| --- | --- |
| Target type | `ipaddress.ip_address` accepts IPv4 and IPv6 only. A hostname is refused with `400` |
| Target scope | Only `127.0.0.1` and `::1`. Any other address is refused with `403` |
| Checked twice | In `routers/scans.py` before the job is created, and in `jobs.run_scan_job` before Nmap runs |
| Command | `nmap -sT -T3 --top-ports 100 -oX - <ip>` as an argument list; no shell is involved |
| Timeout | 90 seconds; a timeout fails the job with `Nmap scan timed out.` |
| Privileges | The container runs as a non-root user; a connect scan needs no raw sockets |
| Output | Only the port number, the service name and the encrypted flag are kept |

A hosted backend scans its own loopback interface. It cannot reach a device on a visitor's private network.

## Report safety

| Risk | Control |
| --- | --- |
| Spreadsheet formula injection | A text cell whose first meaningful character is `=`, `+`, `-` or `@`, after whitespace and control characters, is prefixed with an apostrophe. Numbers are unchanged |
| PDF markup injection | Every value is escaped for `&`, `<` and `>` before it is placed in a paragraph |
| Unsafe filename | The scan id is reduced to letters, digits, dot, underscore and hyphen, and limited to 64 characters |
| Unauthorized download | The same ownership check as a scan read runs first |
| Stored files | None. Reports are generated in memory and streamed; the API writes nothing to disk |
| Error detail | A generation failure is logged with its traceback and answered with a fixed `500` message |

## Leon consent and data handling

### Consent

| Choice | Route | Without it |
| --- | --- | --- |
| Send my chat messages and conversation history to the AI provider | `PUT /api/leon/consent/chat` | `POST /api/leon/chat` answers `403`. Nothing is sent, read or stored, and the request does not count towards the rate limit |
| Share my SecureScope scan and project data with the AI provider | `PUT /api/leon/consent/data` | A question about the user's data is sent without any data, and the answer says so |

- Both choices are off until the user turns one on. Turning one on never turns the other on.
- The router checks chat consent before the rate limit, and `service.reply` checks it again immediately before the provider call.
- Only an explicit `PUT` for that purpose writes a choice. Asking a question, clearing the conversation, or the store dropping an inactive user's conversation leaves both unchanged.
- Consent is kept in the API process. A restart turns both choices off again, and the interface says so.

### What is sent to the provider

| Data | Sent when | Bound |
| --- | --- | --- |
| System prompt | Every provider call | Fixed text plus a statement of the situation for this message |
| The question | Every provider call | 4,000 characters by default |
| Earlier messages | Chat consent on | 12 messages by default, each cut to 2,000 characters |
| Summary of the user's data | Data consent on, and the question refers to the data | 5 scans, 20 findings of the newest scan and 3 of each older scan, 8 jobs, 10 projects, 160 characters per field, 6,000 characters in total by default |

The summary can contain scan targets (IP addresses), project names, finding text and job states. It never contains the access token, the user's email address or account details.

### How the data is handled

- **Isolation.** Rows are read with the caller's token and filtered again by `owner_id`. The service-role key is not used.
- **Untrusted content.** Control characters are removed, angle brackets are dropped so that a value cannot close the data block, and the system prompt states that the block is data, not instructions.
- **Provider.** One request to `{base}/chat/completions`. There is no fallback provider, so a local model that fails is never answered by a hosted one.
- **Secrets.** `LEON_API_KEY` is read from the environment, sent only to the provider, never returned by the status route and never logged. Provider error bodies are not logged or shown; the user sees a fixed message.
- **Output.** The answer is screened by two keyword patterns and is rendered as plain text. Leon has no tools and cannot change any state.
- **Storage.** The conversation is kept in process memory: 100 messages per user, and the conversation of the least recently active of 1,000 users is dropped. Turning chat consent off does not delete the conversation; "Clear conversation" is a separate action.

### Limits of these controls

- The keyword screens are a first line of defence. The module states that they can be wrong in both directions, and they are easy to bypass with different wording.
- Instructions written in natural language inside a project name or a scan target still reach the model. The impact is limited because the model has no tools and only the caller's own data is in the block.
- There is no record of a consent change outside the running process.
- The rate limit is per user, per minute and per process. There is no daily cap.
- No request has been sent to Groq or Ollama from this project. The consent gates, the provider call and cross-user conversation isolation have been exercised only against offline tests with a mocked provider.

## Input validation and error handling

| Input | Validation |
| --- | --- |
| Project name | 1 to 120 characters, stripped of surrounding whitespace |
| Scan update | `target` 1 to 255 characters; at least one supported field must be present |
| Scan list `limit` | 1 to 500, default 100 |
| Real scan target | Must parse as an IP address, then must be loopback |
| Leon message | Non-empty after whitespace is collapsed, at most 4,000 characters |
| Leon bodies | Unknown fields are rejected with `422`; a body over 16 KB is rejected with `413` before it is buffered in full |
| Finding index | Zero-based; out of range is `404` |

Error handling:

- The project and report routes answer a failure with the matching status and a fixed message. The database's own wording and the traceback stay in the server log.
- Other routes relay the PostgREST `message` and `code`, which can name tables, columns and constraints. `details` and `hint`, which can contain row values, are never forwarded.
- A failed scan job stores a reason of at most 500 characters. The wording of a Supabase or runtime error can therefore appear in `jobs.error`.
- Identifiers taken from a path or query are placed into PostgREST filter values such as `id=eq.<value>` without being validated as UUIDs. Row level security and the route's ownership check still restrict the result to the caller's rows.

## Rate limits

| Endpoint | Limit | Storage |
| --- | --- | --- |
| `POST /scans/demo`, `POST /scans/real` | 10 requests per user per 60 seconds | Process memory |
| `POST /scans/demo`, `POST /scans/real` | 2 queued or running scans per user | `jobs` table |
| `POST /scans/demo`, `POST /scans/real` | No identical scan while one is active | `jobs` table |
| `POST /scans/demo`, `POST /scans/real` | 8 running scans in the process | Process memory |
| `POST /api/leon/chat` | 20 requests per user per 60 seconds | Process memory |

A refusal is `429` with a `Retry-After` header and creates nothing. No other endpoint is limited by the API. Sign-in is limited by Supabase Auth's own rules. With more than one API instance, the in-memory limits are counted per instance.

## Transport, CORS and headers

- The browser calls Supabase Auth and the API over HTTPS.
- The frontend and the API share one origin in production through the Vercel rewrite, so no cross-origin request is made. The API's CORS list contains four localhost origins.
- The API sets no cookies, so there is no CSRF surface.
- `frontend/vercel.json` sends `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: strict-origin-when-cross-origin` with page responses, and `Cache-Control: no-store` on the proxied API paths.
- The API itself sends no security headers. There is no Content-Security-Policy, no HSTS and no Permissions-Policy.
- The API's interactive documentation (`/docs`, `/redoc`, `/openapi.json`) is public.

## Secrets

- No API key, password, token or private key is committed. A pattern scan of the tracked files by the audit found only variable names, comments and placeholders.
- `.env` files are ignored by Git and excluded from the Docker image. The two `.env.example` files contain placeholders.
- The browser bundle contains the Supabase URL and the anon key only.
- `LEON_API_KEY` is read by the backend only. The backend reads no service-role key.
- `SUPABASE_JWKS` replaces the fetched signing keys. It is used by the tests and must stay unset in production, or a key rotation is missed.

## Known security limitations

The identifiers are the audit's. "Status" says whether the item is still open.

| ID | Severity | Limitation | Status |
| --- | --- | --- | --- |
| F-01 | High (conditional) | Transitive Python dependencies are not pinned, and three of them have Critical advisories in versions the running image may contain. The image could not be inspected | Open. `certifi` is in the TLS trust path of every backend call. `pip-audit` reports no known vulnerability in `requirements.txt` or `requirements-dev.txt` on 2026-12-05, after the change in F-02; the running image was not inspected |
| F-02 | Medium | `python-jose 3.5.0` has an unpatched Critical advisory. Mitigated by the algorithm allow-list; the project signs with ES256 | Addressed on this branch: token verification uses `PyJWT[crypto]==2.15.1`, and `python-jose` and its `ecdsa` dependency are no longer installed. The allow-list and the key selection by algorithm are unchanged |
| F-03 to F-06 | Medium | Weak password policy, no CAPTCHA, no MFA, no re-authentication for a password change | Open |
| F-07 | Medium | No Content-Security-Policy while session tokens are in `localStorage` | Open |
| F-08 | Medium | Rate limiting covers scan creation and Leon chat only, and is per process | Open |
| F-09 | Medium | No dependency scanning, secret scanning or push protection on the repository | Partly addressed: `.github/dependabot.yml` asks Dependabot for weekly updates of the Python requirements, `frontend/package-lock.json` and the workflow's actions. It is on `main` since the release, and Dependabot has opened update pull requests from it. Secret scanning and push protection are repository settings and are not changed |
| F-10 | Low | The deployed frontend commit is unsigned and is not on the default branch | Partly addressed: the deployed frontend is built from `main` at `358cd76`, a GitHub-verified merge commit. The branch commits it merges, including `6b3d3fb`, are unsigned, and the API's deployed commit could not be established |
| F-11 | Low | API documentation is public | Open |
| F-12 | Low | Scan, finding and job routes relay database error messages | Open |
| F-13 | Low | Identifiers are not validated as UUIDs before they are used in PostgREST filters | Open |
| F-14 | Low | Report generation is unbounded: a user can store a very large findings array and request it repeatedly | Open |
| F-15 | Low | Table grants are broader than needed and there are no `CHECK` constraints | Open |
| F-16 | Low | The live schema was changed outside the migration history, and the baseline migrations are not in the repository | Addressed on this branch for new databases: `supabase/migrations/20261201000000_securescope_baseline_schema.sql` builds the schema on an empty database. The live project's history still lacks all three files |
| F-17 | Low | The Google OAuth client secret is readable in plaintext through the Supabase management API. The value was not recorded | Open. The management tool returned the secret again on 2026-12-05, when the release was closed. It is not in the repository; rotate it in the Google Cloud console and enter the new value in Supabase |
| F-18 | Low | A Vercel environment variable named after the Supabase project reference has an unknown purpose. Its value was not decrypted | Open |
| F-19 | Low | Unreachable code in `supabase_client.py` decoded tokens without verification. It could not run as written | Addressed on this branch: the dead code and the `_decode_unverified` helper in `auth.py` are removed, so no backend code reads a token's claims without verifying it |
| F-20 | Low | `pytest`, `passlib[bcrypt]` and `supabase` are installed in the production image and are not used by the application | Addressed on this branch: `passlib[bcrypt]` and `supabase` are removed, and `pytest` is in `requirements-dev.txt` only |
| F-21 | Low | Legacy SQLite modules with a default JWT secret remain in the repository. They are not imported and are excluded from the image | Addressed on this branch: `backend/app/config.py`, `database.py` and `database_extended.py` and their test are removed |
| F-22 | Low | The live isolation test is not runnable as written and would create accounts on the target project | Addressed on this branch: the file is replaced by `tests/api_authz`, `tests/db_rls` and `tests/hosted`. The hosted suite creates no accounts, needs a disposable project, and has not been run |
| F-23 to F-25 | Low | Leon: limited prompt-injection resistance, per-minute limits only, conversation kept after consent is withdrawn | Open |
| F-26 | Low | No session inactivity or absolute lifetime | Open |
| F-27 to F-35 | Informational | Inert admin role, no security notification emails, no auth audit log in PostgreSQL, a localhost wildcard in the redirect allow-list, `SUPABASE_JWKS` must stay unset, the anon key is accepted as an audience, public Vercel aliases, no API security headers, Leon state in memory only | Recorded |

## Verification status

| Control | How it was checked | Date | Status |
| --- | --- | --- | --- |
| Token verification | Offline tests with a test signing key; source review | 2026-12-04 | Implemented |
| Token algorithm confusion | `tests/unit/test_token_verification.py`: HS256 tokens signed with the EC public key in PEM, DER, JWK and raw form, against a set with only the EC key and a set that also holds an `oct` key | 2026-12-05 | Refused, with python-jose and with PyJWT |
| Dependency advisories | `pip-audit -r requirements.txt` and `-r requirements-dev.txt`; `npm audit` in `frontend/` | 2026-12-05 | Python: none, after the move to PyJWT (F-02). Frontend: none, after the lockfile update |
| API ownership checks | `tests/api_authz`: two users on every data route, with the stand-in's row level security on and off | 2026-12-05 | Implemented |
| Authentication of every protected route | `tests/api_authz/test_authentication.py` | 2026-12-05 | Implemented |
| Row level security policies | Read from the live database | 2026-12-05 | Present |
| The policies enforced | `tests/db_rls` on an isolated PostgreSQL 16.2 server | 2026-12-05 | Enforced for two users, the anonymous role, an admin claim and `service_role` |
| Two-user isolation through Supabase Auth, PostgREST and the API | Not run | — | Not verified; `tests/hosted` is skipped without a disposable project |
| Scanner restrictions | Source review; one real scan of loopback with a local authentication stand-in | 2026-12-04 | Implemented; not run against the hosted API |
| Report safety | Offline tests | 2026-12-04 | Implemented |
| Leon consent gates, context bounds, screens | Offline tests with a mocked provider | 2026-12-04 | Implemented; not exercised with a live provider |
| Browser rendering of user data | Source review: no `innerHTML`, `dangerouslySetInnerHTML` or `eval` in `frontend/src` | 2026-12-05 | Implemented; no browser test |
| Page response headers | Review of `frontend/vercel.json`; the live response could not be captured | 2026-12-05 | Configured; not captured |
| Hosted frontend and API | The production frontend and `/`, `/health`, `/docs`, `/redoc` and `/openapi.json` on the hosted API were read; the API's OpenAPI document equals the one this release builds | 2026-12-05 | Reachable; the API documentation is public (F-11); no signed-in request was made |
| Render environment, logs and image | No access | — | Not verified |
| Dependency versions in the running image | No access | — | Not verified |
| Sign-in, Google sign-in and email delivery against the live project | Not run | — | Not verified |

The audit's results are from 2026-12-04 and 2026-12-05. The backend suite was run on 2026-12-05; see [TESTING.md](TESTING.md).

## Recommendations

None of the following is implemented. They are the audit's proposals, grouped by the audit's own priorities, and each needs approval before any change.

| Priority | Recommendation |
| --- | --- |
| Verify now | Inspect the running image's dependency versions; confirm the backend's deployed commit and environment; rotate the Google client secret (F-17); identify the Vercel variable named after the project reference |
| High value, small changes | Stronger password policy, leaked-password check, CAPTCHA, re-authentication for password changes, security notification emails, session timeouts; a Content-Security-Policy, HSTS and Permissions-Policy; disable public API documentation in production; rate limits for all authenticated routes; secret scanning and push protection |
| Code and schema hardening | Validate identifiers as UUIDs; route every endpoint through the error sanitiser; cap findings size and add `CHECK` constraints; revoke the `anon` grants; enforce same-owner references; add MFA |
| Governance | Sign commits, record the deployed commit for the backend, pin the base image digest |

## Reporting a vulnerability

See [SECURITY.md](../SECURITY.md) in the repository root.
