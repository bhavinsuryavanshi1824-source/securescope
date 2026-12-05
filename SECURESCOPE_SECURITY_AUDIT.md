# SecureScope AI — Security Audit and Authorized Penetration Test

| | |
| --- | --- |
| **Target** | SecureScope AI — frontend `https://securescope-delta.vercel.app` (Vercel), API `https://securescope-api-et4p.onrender.com` (Render), Supabase project `securescope-ai` (`ctpvhgjvflmtsilumasu`, region `ap-south-1`) |
| **Audit date** | 2026-12-05 (UTC) |
| **Scope** | Read-only audit of the working tree (byte-identical to release commit `67500b220721da0efdefa2884fc364135cf28de1` on `arena/e57bb86c-securescope`), read-only inspection of the live Supabase project and the Vercel project, low-volume unauthenticated requests to the production hosts |
| **Method** | Evidence categories **STATIC** (source/config review), **LOCAL** (local execution), **LIVE** (read-only checks against production or the connected management APIs). No finding below is a successful exploitation; static inspection is never reported as a passed penetration test |
| **Changes made** | None. No file was modified, no dependency installed, no Supabase/Vercel/Render setting changed, nothing committed, pushed or deployed. The only file created is this report |
| **Findings** | 0 Critical · 1 High (conditional, unverified) · 8 Medium · 17 Low · 9 Informational |
| **Checks** | 123 recorded: 69 PASS · 5 PARTIAL · 29 FAIL · 9 BLOCKED · 3 NOT TESTED · 1 NOT VERIFIED · 5 informational · 2 not applicable |

**Update, 2026-12-05, after this audit.** `tests/test_supabase_rls.py` has been removed and replaced by the suites in `docs/TESTING.md`, and `tests/test_jwt_verification.py` is now `tests/unit/test_jwt_verification.py`. On the same branch, token verification moved from python-jose to PyJWT (F-02), `passlib[bcrypt]`, `supabase` and `pytest` left the production requirements (F-20), the legacy SQLite modules were removed (F-21), the unused `admin_create_user` helper was removed, and a Dependabot configuration and a GitHub Actions workflow were added. The findings below are the audit's record as written and are not restated; `docs/SECURITY.md` carries their current status.

---

## 1. Executive summary

SecureScope AI is a three-tier application: a React/TypeScript SPA on Vercel, a Python FastAPI API on Render, and Supabase (Auth + PostgreSQL with row level security). Leon, the AI assistant, calls an OpenAI-compatible provider (Groq or a local Ollama server).

The security model is sound where it matters most:

- every data route requires a Supabase access token whose signature, issuer, audience and expiry are verified against the project's published signing keys;
- every route re-checks `owner_id` in Python, and PostgreSQL row level security is enabled on all three tables with 18 owner-scoped policies;
- the API never uses the service-role key for user operations and never accepts a user id from the client;
- the scanner only runs `nmap` against `127.0.0.1`/`::1`, as an argument list without a shell;
- reports are generated in memory, the CSV writer neutralises formula prefixes, the PDF writer escapes markup, and the download filename is sanitised;
- the frontend renders all user-controlled data as text (no `dangerouslySetInnerHTML`, no `innerHTML`);
- no secret is committed to the repository, and the browser bundle contains only the public anon key.

No critical vulnerability and no confirmed cross-user data exposure was found. The audit could not run dynamic tests (no Python packages, no browser, sandbox egress blocked to the production hosts), so every "PASS" below is a code- or configuration-level result, not a demonstrated exploit attempt.

The most important items to act on are:

1. **The deployed backend image's transitive dependency versions are unknown and unpinned.** `certifi`, `h11` and `anyio` each have a Critical advisory that affects versions the image may contain. `certifi` is in the TLS trust path for every backend call to Supabase and to the AI provider. Verify the versions in the running image and rebuild if needed (F-01, High, conditional).
2. **`python-jose 3.5.0` has a Critical advisory with no patched release** (algorithm-confusion guard bypass). The application is protected today because it passes an explicit algorithm allow-list derived from the JWK key type, and the project signs with ES256 only. Plan a migration to a maintained library (F-02, Medium).
3. **Authentication hardening gaps in the Supabase project**: minimum password length 6, no leaked-password check, no CAPTCHA, no MFA in the application, and a password change does not require the current password (F-03 to F-06, Medium).
4. **No Content-Security-Policy** on the frontend, while session tokens are kept in `localStorage` (F-07, Medium).
5. **Rate limiting covers only scan creation and Leon chat**, and is per process (F-08, Medium).
6. **No dependency or secret scanning** on a public repository, and production runs an unsigned commit from a branch that is not `main` (F-09, F-10).

---

## 2. Architecture and attack surface

### 2.1 Components

| Component | Where | Notes |
| --- | --- | --- |
| Frontend SPA | Vercel project `securescope` (`prj_pwmBGm6QPg5prqp997kAc710vxqo`), Vite, React 19, root `frontend` | Production deployment `dpl_BePEkc655WRJijHkGsxhdwP2REHF`, commit `67500b2`, branch `arena/e57bb86c-securescope` |
| API | Render Docker service `securescope-api-et4p.onrender.com`, FastAPI 0.165.1, Uvicorn, one worker | Deployed commit could not be verified from this session (Render is not connected) |
| Database and auth | Supabase `securescope-ai`, PostgreSQL 17.12, GoTrue v2.199.0 | Tables `public.scans`, `public.jobs`, `public.projects`; email/password and Google OAuth |
| AI provider | Groq (`api.groq.com`) or local Ollama (`127.0.0.1:11434`) | Chosen by backend environment only; the browser cannot choose a provider |
| Scanner | `nmap` inside the API container | `-sT -T3 --top-ports 100`, loopback only |

### 2.2 Request path

The browser talks only to the Vercel origin. `frontend/vercel.json` rewrites `/api`, `/api/:path`, `/scans`, `/scans/:path`, `/jobs`, `/jobs/:path` and `/health` to the Render host, and every other path to `/index.html`. The API therefore sees same-origin traffic from the browser's point of view, and the API's CORS list (localhost only) is not exercised in production.

### 2.3 API routes (from source)

| Route | Auth | Purpose |
| --- | --- | --- |
| `GET /`, `GET /health` | public | Service banner and liveness |
| `GET /docs`, `/redoc`, `/openapi.json` | public | FastAPI default documentation |
| `GET /scans`, `GET /scans/{id}`, `PATCH /scans/{id}`, `DELETE /scans/{id}` | Bearer token | Saved scans |
| `POST /scans/demo`, `POST /scans/real` | Bearer token | Queue a scan job |
| `GET /scans/{id}/findings`, `GET /scans/{id}/findings/{idx}` | Bearer token | Findings of a scan |
| `GET /scans/{id}/report.csv`, `GET /scans/{id}/report.pdf` | Bearer token | Reports |
| `GET /jobs`, `GET /jobs/{id}`, `GET /jobs/status/{id}`, `DELETE /jobs/{id}` | Bearer token | Scan jobs |
| `GET/POST /api/projects`, `GET/PATCH/DELETE /api/projects/{id}` | Bearer token | Projects |
| `GET /api/leon/status`, `GET/DELETE /api/leon/conversation`, `PUT /api/leon/consent/{purpose}`, `POST /api/leon/chat` | Bearer token | Leon assistant |

### 2.4 Trust boundaries

1. Browser to Vercel (TLS; session in `localStorage`).
2. Vercel rewrite to Render (server-to-server; `Authorization` header forwarded).
3. Render to Supabase Auth (JWKS fetch) and PostgREST (anon key plus the caller's access token; RLS decides row visibility).
4. Render to the AI provider (only after the user's chat consent; optional data summary after data consent).
5. Render container to its own loopback interface (nmap).

### 2.5 Data handled

Account e-mail addresses and OAuth identities (Supabase Auth); scan targets (IP addresses), findings, project names and job metadata (PostgreSQL); Leon conversations and consent flags (API process memory only); the AI provider API key (Render environment only).

---

## 3. Overall assessment

| Area | Assessment | Basis |
| --- | --- | --- |
| Authentication and session | **Adequate with gaps** | Token verification is correct; account-level protections (password policy, MFA, re-authentication) are weak | 
| Authorization and IDOR | **Strong (static)** | Per-route owner checks plus RLS; dynamic two-user test blocked |
| Supabase schema and RLS | **Strong** | RLS on, 18 owner policies, no views, no security-definer functions, no triggers; grants broader than needed; no `CHECK` constraints |
| API security | **Adequate with gaps** | Input validation and auth are good; rate limiting, error sanitisation and documentation exposure are incomplete |
| Injection and browser security | **Strong (static)** | No SQL, shell, path, XSS, CSV or PDF injection path found |
| Secrets and configuration | **Adequate with gaps** | No committed secrets; scanning and provenance controls are missing |
| Leon AI | **Adequate** | Consent gating, data minimisation and isolation are careful; prompt-injection resistance is limited by design |
| Frontend and headers | **Adequate with gaps** | Three headers set; no CSP, HSTS or Permissions-Policy verified |
| Infrastructure | **Adequate** | Non-root container, single process, manual deployments; live headers and the Render configuration could not be inspected |
| Dependencies | **Needs attention** | One unpatched Critical advisory in a direct dependency (mitigated in code); unpinned transitive dependencies with Critical advisories; 10 dev-only npm advisories |

**Bottom line:** the design follows the right patterns and the code implements them consistently. The residual risk is concentrated in operational hardening (dependency management, account security settings, HTTP headers, rate limiting, deployment provenance) rather than in exploitable flaws in the application logic.

---

## 4. Findings ranked by severity

Severity reflects impact and likelihood for a public deployment where anyone can create an account. "Conditional" means the finding depends on a fact that could not be verified in this session.

### High

**F-01 — Unpinned transitive Python dependencies with Critical advisories; the deployed image's versions are unknown (conditional)**
- **Category:** Dependency vulnerabilities / supply chain
- **Evidence:** LIVE (GitHub Advisory Database, 2026-12-05) and STATIC (`requirements.txt`, `Dockerfile`)
- **Affected:** `requirements.txt`; the Render image
- **Detail:** `requirements.txt` pins only direct dependencies. `pip install` resolves the rest at build time and there is no lockfile or hash pinning. Three transitive packages have Critical advisories whose affected ranges are not excluded by any pin:
  - `certifi` — GHSA-6q48-6c7w-9gw2 (CVE-2026-144304, Critical): versions `>= 2019.03.09, < 2026.10.18` bundle emSign root CAs with compromised intermediate CA keys. `certifi` is the trust store for every backend HTTPS call (Supabase JWKS and PostgREST, Groq). If the image contains an affected version, an attacker holding the compromised intermediate key and a network position could intercept those connections, including the user tokens the API forwards and the provider API key.
  - `h11` — GHSA-vqfr-h8mv-ghfj (CVE-2025-43859, CVSS 9.1): versions `< 0.16.0` accept some malformed chunked-encoding bodies. `uvicorn[standard]` installs `httptools`, which Uvicorn prefers over `h11`, so the parser is probably not in the request path; this could not be confirmed.
  - `anyio` — GHSA-82r6-8w77-94w6 (CVE-2026-63374, Critical): versions `< 4.14.2`; TLS certificate spoofing through `anyio.TLSStream` IDNA handling. The application does not use `anyio.TLSStream` (httpx handles TLS), so practical impact is low.
- **Why conditional:** the versions inside the running Render image cannot be read from this session.
- **Recommended fix (needs approval):** run `pip list` (or `pip show certifi h11 anyio`) in the Render shell; rebuild the image if any version is in an affected range; then pin every transitive dependency with a lockfile (`pip-compile --generate-hashes` or `uv lock`) so the image is reproducible.

### Medium

**F-02 — `python-jose 3.5.0` carries an unpatched Critical algorithm-confusion advisory**
- **Category:** Authentication / dependency vulnerability
- **Evidence:** LIVE (GHSA-3qf3-8w2g-rqmx, CVE-2026-85394, CVSS 9.1, published 2026-09-03, no patched version) and STATIC (`backend/app/token_verification.py:38-45, 122-131, 168-213`)
- **Affected:** `requirements.txt`; `backend/app/token_verification.py`
- **Detail:** the advisory describes a bypass of python-jose's guard against using an asymmetric public key as an HMAC secret when the key is DER-encoded, allowing forged HS256 tokens "when algorithms are not explicitly restricted". The application **does** restrict algorithms: `allowed_algorithms()` derives the list from the key types in the JWK set, and `jose_jwt.decode(..., algorithms=algorithms)` rejects anything else. The project's JWKS, read on 2026-12-05, holds one EC P-256 key with `alg: ES256`, so only `ES256` is accepted and HS256 tokens are refused before any key handling. The risk becomes Critical if the project ever signs with a shared-secret key (`oct` in the JWK set) or if `SUPABASE_JWKS` is set to a set containing an `oct` key.
- **Related:** python-jose depends on `ecdsa`, which has an unfixed timing side-channel advisory (GHSA-wj6h-64fc-37mp); it affects signing, not verification, and is not reachable here.
- **Recommended fix (needs approval):** migrate token verification to a maintained library (for example `PyJWT` with `cryptography`, or `joserfc`) and add a test that an HS256 token is rejected whenever the JWK set contains no `oct` key. Until then, keep the explicit allow-list and treat any change of signing-key type as a security event.

**F-03 — Weak password policy and no leaked-password check**
- **Category:** Authentication
- **Evidence:** LIVE (`get_auth_config`: `password_min_length: 6`, `password_required_characters: null`, `password_hibp_enabled: false`)
- **Affected:** Supabase Auth configuration (not code)
- **Recommended fix (needs approval):** raise the minimum length to at least 8 (12 preferred), enable the leaked-password check, and consider requiring a character class.

**F-04 — No CAPTCHA on sign-up, sign-in or password reset**
- **Category:** Authentication / abuse
- **Evidence:** LIVE (`security_captcha_enabled: false`; `rate_limit_email_sent: 2`, `rate_limit_verify: 30`, `rate_limit_anonymous_users: 30`, `rate_limit_token_refresh: 150`)
- **Affected:** Supabase Auth configuration
- **Detail:** automated sign-up and credential-stuffing attempts are limited only by Supabase's default rate limits, which were not tested. Sign-up is open (`disable_signup: false`).
- **Recommended fix (needs approval):** enable CAPTCHA (hCaptcha or Turnstile) for sign-up, sign-in and password reset; review the rate limits for the token endpoint.

**F-05 — Multi-factor authentication is not available to users**
- **Category:** Authentication
- **Evidence:** LIVE (`mfa_totp_enroll_enabled: true`, `mfa_totp_verify_enabled: true`, `mfa_factors: 0`) and STATIC (no MFA code in `frontend/src`)
- **Affected:** Frontend; Supabase Auth
- **Detail:** the backend supports TOTP, but the application has no enrolment or challenge flow, so no user can enable a second factor.
- **Recommended fix (needs approval):** add TOTP enrolment and verification to Settings and to the sign-in flow, or document that accounts are single-factor.

**F-06 — A password change does not require the current password or re-authentication**
- **Category:** Authentication / session security
- **Evidence:** LIVE (`security_update_password_require_current_password: false`, `security_update_password_require_reauthentication: false`)
- **Affected:** Supabase Auth configuration; `frontend/src/AuthRoutes.tsx:186` (`updateUser({ password })`)
- **Detail:** anyone holding a valid session (a stolen access token, an unlocked browser) can set a new password and lock the owner out. This also applies to the password-reset flow, which must keep working without the old password.
- **Recommended fix (needs approval):** enable "require current password" for authenticated password changes and keep the recovery flow on its own path; show a confirmation and notify the user by e-mail.

**F-07 — No Content-Security-Policy on the frontend**
- **Category:** Browser security / HTTP headers
- **Evidence:** STATIC (`frontend/vercel.json:87-94` sets only `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`; `frontend/index.html` has no CSP meta tag)
- **Affected:** `frontend/vercel.json`
- **Detail:** the Supabase session (access and refresh tokens) is stored in `localStorage` (`frontend/src/supabase.ts:21-31`), so any script injection would lead to token theft. No injection sink was found, so this is defence in depth.
- **Recommended fix (needs approval):** add a strict CSP (default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; connect-src 'self' https://<project>.supabase.co; img-src 'self' https://lh3.googleusercontent.com data:; style-src 'self' 'unsafe-inline') and add `Permissions-Policy` and an explicit HSTS header. Verify the Vercel Analytics script path before enforcing.

**F-08 — Rate limiting covers only scan creation and Leon chat, and is per process**
- **Category:** API security / availability
- **Evidence:** STATIC (`backend/app/scan_limits.py:29-37`, `backend/app/jobs.py:141-200`, `backend/app/leon/limits.py`, `backend/app/leon/router.py:175-188`)
- **Affected:** All other routes; `backend/app/main.py:138-184` (reports)
- **Detail:** scan creation is limited to 10 requests per 60 s per user, 2 active jobs per user and 8 per process; Leon chat to 20 requests per minute per user. Reads, report downloads, project writes, job listing and deletion have no API-level limit. The counters live in process memory, so N instances allow N times the limits. Report generation is synchronous CPU work on data whose size the user controls (see F-14).
- **Recommended fix (needs approval):** add an edge or middleware rate limit for all authenticated routes (for example a token-bucket per user and per IP), and move the counters to a shared store if the API is ever scaled beyond one instance.

**F-09 — No dependency or secret scanning on a public repository**
- **Category:** Supply chain / secrets
- **Evidence:** LIVE (GitHub API: repository is public; `security_and_analysis: null`; Dependabot alerts "disabled"; secret-scanning and code-scanning alerts not accessible)
- **Affected:** Repository `bhavinsuryavanshi1824-source/securescope`
- **Detail:** the lockfile on `main` differs from the deployed branch's lockfile, so even if Dependabot were enabled it would not cover what runs in production.
- **Recommended fix (needs approval):** enable Dependabot alerts and security updates, secret scanning and push protection, and add `npm audit` and a Python audit (`pip-audit`) to CI on the branch that is deployed.

### Low

**F-10 — Production runs an unsigned commit from a branch that is not `main`**
- **Evidence:** LIVE (Vercel: production deployment `dpl_BePEkc655WRJijHkGsxhdwP2REHF`, commit `67500b2`, ref `arena/e57bb86c-securescope`, `githubCommitVerification: unverified`; `productionBranch: main`; `createDeployments: disabled`)
- **Affected:** Deployment process
- **Detail:** `main` is at `4eca8d5` and does not contain the deployed release. A future deploy from `main` would roll the application back to an older state. Deployments are created manually through the API, outside any review flow.
- **Recommended fix (needs approval):** make the deployed branch the default branch (merge the release into `main` when you decide to), require signed commits, and record the deployed commit for the backend as well.

**F-11 — Public API documentation**
- **Evidence:** STATIC (`backend/app/main.py:20-27`, FastAPI defaults) and prior LIVE observation on 2026-12-04 (`/openapi.json` listed the Leon routes); re-check on 2026-12-05 was blocked
- **Affected:** `backend/app/main.py`
- **Recommended fix (needs approval):** set `docs_url=None`, `redoc_url=None`, `openapi_url=None` when an environment variable such as `ENVIRONMENT=production` is set.

**F-12 — Database error messages are relayed on scan, finding and job routes**
- **Evidence:** STATIC (`backend/app/main.py:61-64`; `backend/app/errors.py` is used only by projects and reports; `backend/app/jobs.py:94-98` stores `str(exc)[:500]` in `jobs.error`)
- **Affected:** `backend/app/main.py`, `backend/app/jobs.py`, `backend/app/routers/scans.py`, `backend/app/routers/findings.py`
- **Detail:** PostgREST's `message` and `code` can name tables, columns and constraints. `details` and `hint`, which can contain row values, are already dropped.
- **Recommended fix (needs approval):** route the remaining endpoints through `supabase_http_error` and store a fixed reason in `jobs.error`.

**F-13 — Path and query values are interpolated into PostgREST filter strings**
- **Evidence:** STATIC (`backend/app/supabase_client.py`: `params = {'id': f'eq.{scan_id}'}` and `params['project_id'] = f'eq.{project_id}'` in `select_scan`, `update_scan`, `delete_scan`, `select_project`, `select_job`, `update_job`, `delete_job`, `delete_jobs_for_scan`, `select_scans`; callers pass unvalidated `scan_id`, `job_id`, `project_id` from the URL or query string)
- **Affected:** `backend/app/supabase_client.py`
- **Detail:** a value containing a comma or parenthesis is parsed by PostgREST as additional filter syntax. RLS still restricts every statement to the caller's own rows, and each route re-checks `owner_id` afterwards, so no cross-user read or write was identified. The practical effects are unexpected query shapes, error messages that reveal column types, and a fragile second line of defence if RLS were ever disabled.
- **Recommended fix (needs approval):** validate identifiers as UUIDs in the routers (the live schema uses `uuid` for all ids) before building the filter.

**F-14 — Unbounded report generation on user-controlled data**
- **Evidence:** STATIC (`backend/app/main.py:138-184`, `backend/reports/pdf_generator.py:84-100`, `backend/reports/report_generator.py:39-67`); LIVE (no `CHECK` constraints or size limits on `scans.findings`, `scans.summary`, `jobs.payload`)
- **Affected:** Report routes; database schema
- **Detail:** a signed-in user can insert a scan row directly through PostgREST (allowed by `scans_owner_insert`) with a very large `findings` array, then request the PDF repeatedly. Each request loads the whole row into memory and renders it synchronously. On a single small instance this can exhaust memory or CPU. Leon's context builder reads up to 10 scans with their full `findings` JSON in the same way.
- **Recommended fix (needs approval):** cap the number and size of findings in the report generator and in the Leon context query (use `select` to fetch only needed columns), add a `CHECK` constraint on `jsonb_array_length(findings)`, and rate-limit report downloads.

**F-15 — Database grants are broader than needed and there are no `CHECK` constraints**
- **Evidence:** LIVE (`anon` and `authenticated` hold SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER on all three tables; no `CHECK` constraints exist)
- **Affected:** Supabase grants and schema
- **Detail:** RLS makes the grants harmless today (the anonymous role sees no rows and cannot insert). `TRUNCATE` is not exposed by PostgREST. Foreign keys do not enforce same-owner references: `jobs.scan_id` and `scans.project_id`/`jobs.project_id` can point at another user's row if the UUID is known. No data is exposed through such a reference because every read is owner-filtered.
- **Recommended fix (needs approval):** revoke the `anon` privileges, add `CHECK` constraints for `jobs.status`, `jobs.scan_type` and `projects.name` length, and add a trigger or policy that enforces same-owner references.

**F-16 — Live schema was changed outside the migration history**
- **Evidence:** LIVE (migration history: `create_scans_table`, `policy_scans_select`, `create_projects_table`, `create_jobs_table`, `rls_projects`, `rls_scans_update_delete`; the two files in `supabase/migrations/` are not in it) and STATIC (the repository does not contain the original table-creation migrations)
- **Affected:** `supabase/migrations/`
- **Detail:** the policies `jobs_owner_*` and `scans_owner_insert` exist live, so the RLS file was applied manually. The schema cannot be rebuilt from the repository alone.
- **Recommended fix (needs approval):** add the baseline migrations to the repository and record the applied files in the migration history.

**F-17 — Google OAuth client secret is readable in plaintext through the Management API**
- **Evidence:** LIVE (`get_auth_config` returned the provider client secret as a plain field; value not recorded)
- **Affected:** Supabase Auth configuration; connector permissions
- **Detail:** anyone with management access to the project (including the connected tool) can read it. The secret is server-side by design, but it should not appear in audit output.
- **Recommended fix (needs approval):** rotate the Google client secret after this audit if the tool output may have been shared, and restrict management access.

**F-18 — Unexplained Vercel environment variable named after the Supabase project reference**
- **Evidence:** LIVE (`list_env_vars`: keys `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` for production, preview and development, and `ctpvhgjvflmtsilumasu` for production and preview; values encrypted and not decrypted)
- **Affected:** Vercel project settings
- **Detail:** the variable is not referenced by the frontend (only `VITE_*` variables reach the bundle). Its purpose and content are unknown. If it holds a secret, that secret is also present in preview builds.
- **Recommended fix (needs approval):** identify and remove or rename it; confirm it is not a service-role key or database credential.

**F-19 — Unreachable code that decodes JWTs without verification**
- **Evidence:** STATIC (`backend/app/supabase_client.py:180-231`: three function bodies follow the `return` at line 178 in `_uid_from_token`; two of them fall back to `_decode_unverified`)
- **Affected:** `backend/app/supabase_client.py`; `backend/app/auth.py:30-42`
- **Detail:** the code cannot run today. If a future edit made it reachable, `owner_id` would be taken from an unverified token, which would be a Critical authentication bypass.
- **Recommended fix (needs approval):** delete the dead code and `_decode_unverified`, or keep the helper only in the test package.

**F-20 — Unused dependencies in the production image**
- **Evidence:** STATIC (`requirements.txt`: `passlib[bcrypt]`, `supabase`, `pytest`; no import of `passlib` or `supabase` in `backend/`; `pytest` is only needed for tests, which `.dockerignore` excludes)
- **Affected:** `requirements.txt`, `Dockerfile`
- **Recommended fix (needs approval):** move `pytest` to a dev requirements file and remove `passlib[bcrypt]` and `supabase` if they stay unused.

**F-21 — Legacy modules with a default JWT secret are still in the repository**
- **Evidence:** STATIC (`backend/app/config.py` holds `SECURESCOPE_JWT_SECRET` default `dev-secret-change-me` and a SQLite path; `backend/app/database.py`, `database_extended.py`; none is imported by the application; `.dockerignore` excludes them)
- **Affected:** `backend/app/config.py`, `backend/app/database.py`, `backend/app/database_extended.py`
- **Recommended fix (needs approval):** remove the modules or move them to a clearly marked legacy directory.

**F-22 — The live RLS test is not runnable as written and would create accounts on the target project**
- **Evidence:** STATIC (`tests/test_supabase_rls.py`: undefined names `create_client` and `supabase_client`, duplicated blocks; `test_user_isolation` signs up two random accounts through the public endpoint and does not delete them; `test_admin_can_access_all` needs the service-role key)
- **Affected:** `tests/test_supabase_rls.py`
- **Recommended fix (needs approval):** rewrite the file against two pre-created test accounts, delete the accounts in teardown, and keep it opt-in.

**F-23 — Leon's resistance to prompt injection and unsafe output is limited**
- **Evidence:** STATIC (`backend/app/leon/service.py` system prompt and `_system_prompt`; `backend/app/leon/safety.py` keyword patterns; `backend/app/leon/context.py` delimiter and sanitisation)
- **Affected:** `backend/app/leon/service.py`, `backend/app/leon/safety.py`
- **Detail:** the data block is delimited and angle brackets are stripped, so the delimiter cannot be forged, and the system prompt states that the block is data. Natural-language instructions inside project names or targets are still passed to the model. The keyword screens are documented as a first line of defence and are easy to bypass. Impact is limited because the model has no tools, cannot change state, and its answer is rendered as plain text. Today the only data in the block is the caller's own.
- **Recommended fix (needs approval):** keep the "no tools" constraint; if third-party data (remote scan results, imported reports) is ever added, treat it as untrusted and add output validation and a review path.

**F-24 — Leon's rate limit and cost controls are per instance and per minute**
- **Evidence:** STATIC (`backend/app/leon/limits.py`, `backend/app/leon/config.py:28-45`, `backend/app/leon/router.py:175-188`)
- **Affected:** `backend/app/leon/limits.py`
- **Detail:** 20 requests per minute per user, in memory, with no per-day cap on tokens. Several users can together exceed the provider's own limits; the provider then answers 429.
- **Recommended fix (needs approval):** add a per-user daily cap and a process-wide cap, and surface the provider's `retry-after`.

**F-25 — Turning Leon's chat consent off does not delete the stored conversation**
- **Evidence:** STATIC (`backend/app/leon/store.py` `set_consent` and `clear`; `backend/app/leon/router.py:133-152`)
- **Affected:** `backend/app/leon/store.py`
- **Detail:** messages stay in process memory and are sent again if consent is turned back on. "Clear conversation" is a separate action.
- **Recommended fix (needs approval):** offer to clear the conversation when chat consent is turned off.

**F-26 — No session inactivity or absolute lifetime**
- **Evidence:** LIVE (`sessions_inactivity_timeout: 0`, `sessions_timebox: 0`, `sessions_single_per_user: false`)
- **Affected:** Supabase Auth configuration
- **Detail:** refresh tokens remain valid until they are rotated, reused or revoked. The application offers "sign out other sessions".
- **Recommended fix (needs approval):** set an inactivity timeout (for example 7 days) and an absolute lifetime (for example 30 days).

### Informational

- **F-27 — The admin role is inert in three places.** The API reads the top-level `role` claim, which Supabase sets to `authenticated`; the `*_admin` RLS policies test `auth.role() = 'admin'`, which no user token can satisfy; `admin_create_user` sets `app_metadata.role`, which nothing reads. LIVE: `hook_custom_access_token_enabled: false`, and no user has an admin role in either metadata field. No user gains access. Consider removing the branches or reading `app_metadata.role` consistently.
- **F-28 — No security notification e-mails.** `mailer_notifications_password_changed_enabled: false` and `mailer_notifications_email_changed_enabled: false`; users are not told when their password or e-mail changes.
- **F-29 — Auth audit log is not written to PostgreSQL** (`audit_log_disable_postgres: true`), so sign-in history exists only in Supabase's service logs.
- **F-30 — OAuth redirect allow-list includes a localhost wildcard** (`http://localhost:5173/**`) in the production project. Harmless in practice; remove it when the production project is separated from development.
- **F-31 — `SUPABASE_JWKS` must stay unset in production.** When set, key rotation is missed until the variable is updated. The Render environment could not be inspected.
- **F-32 — The token audience check also accepts the anon key** (`backend/app/token_verification.py:233-235`). No token that Supabase issues carries that audience, so it widens the accepted set without a use case.
- **F-33 — Vercel branch and team aliases serve the production build publicly** (`securescope-bhavin24.vercel.app`, `securescope-git-arena-e57bb86c-securescope-bhavin24.vercel.app`). They serve the same content, but only `securescope-delta.vercel.app` is in the Supabase redirect allow-list, so OAuth and password reset fail on the other aliases.
- **F-34 — The API sends no security headers of its own.** No `X-Content-Type-Options` or `Cache-Control` from FastAPI; the Vercel rewrite adds `Cache-Control: no-store` for the proxied paths.
- **F-35 — Leon conversations and consent live only in process memory.** They are lost on restart, and consent resets to off. There is no audit record of a consent change. This is privacy-positive but may not meet record-keeping expectations.

---

## 5. Evidence and affected files or endpoints

### 5.1 Static evidence (files read in full)

| File | Security-relevant content |
| --- | --- |
| `backend/app/main.py` | App setup (20-27), routers (29-41), body-limit and CORS middleware (43-58), global `SupabaseError` handler (61-64), report ownership and filename sanitising (67-118), public routes (121-135), CSV and PDF routes (138-184) |
| `backend/app/auth.py` | `verify_supabase_jwt` (16-27), `_decode_unverified` (30-42), `get_current_user` (45-71) |
| `backend/app/token_verification.py` | JWKS fetch, cache and refresh (23-33, 78-119, 150-165), algorithm allow-list (35-45, 122-131), verification and audience check (168-213, 216-250) |
| `backend/app/supabase_client.py` | `.env` loader (8-20), key constants (35-37), error mapping that drops `details`/`hint` (84-116), verified `sub` extraction (172-178) and dead code after its `return` (180-231), request helper (235-278), CRUD with `eq.{id}` filters (280-389), optional service-key helper (391-415) |
| `backend/app/errors.py` | `supabase_http_error` sanitiser (18-39) |
| `backend/app/scan_limits.py` | Limits: 10 per 60 s, 2 active per user, 8 per process (29-37) |
| `backend/app/jobs.py` | Loopback re-check (86-91), failure reason (94-98), enqueue with limits (141-200), worker (204-244), stale-job handling (246-312), ownership and routes (314-357) |
| `backend/app/routers/scans.py` | Loopback target (37-48), ownership (51-56), project ownership (59-69), list and CRUD (74-149) |
| `backend/app/routers/projects.py` | Payload model (24-29), ownership and sanitised errors (32-109) |
| `backend/app/routers/findings.py` | Ownership (29-33), findings extraction (36-60) |
| `backend/app/leon/{config,providers,router,service,store,context,limits,middleware,safety}.py` | Provider abstraction and error handling, consent gating, data bounds, per-user rate limit, body limit, keyword screens |
| `backend/scanner/scanner.py` | IP validation (9-17), nmap invocation as a list with a 90 s timeout (41-57), XML parsing (71-75) |
| `backend/reports/report_generator.py` | Formula neutralisation (8-37), CSV writer (39-67) |
| `backend/reports/pdf_generator.py` | `safe()` escaping (69-78), report build (81-337) |
| `backend/risk_engine/{engine,explanations}.py` | Rule-based scoring; no I/O, no dynamic evaluation |
| `supabase/migrations/*.sql` | Schema alignment and RLS policy creation |
| `frontend/vercel.json` | Rewrites (3-36) and headers (37-95) |
| `frontend/src/{api.ts,leon.ts,supabase.ts,config.ts,oauth.ts,AuthContext.tsx,AuthRoutes.tsx,App.tsx,Workspace.tsx}` | Token handling, 401 retry, error mapping, PKCE, session lifecycle |
| `frontend/src/{Login,Register,ForgotPassword,GoogleSignInButton}.tsx`, `frontend/src/pages/{LeonPage,SettingsPage}.tsx` | Auth flows; Leon messages rendered as text (`LeonPage.tsx:81`) |
| `requirements.txt`, `Dockerfile`, `.dockerignore`, `.gitignore`, `.env.example`, `frontend/.env.example`, `frontend/package.json`, `frontend/package-lock.json` | Dependency and build configuration |
| `tests/*`, `scripts/supabase_e2e_test.py`, `docs/DEPLOYMENT.md`, `docs/RELEASE_READINESS.md` | Existing tests, the two-user end-to-end script, documented assumptions |

### 5.2 Live evidence (read-only)

| Source | What was read | Result |
| --- | --- | --- |
| Supabase `list_projects`, `get_project_health` | Project status and service health | `ACTIVE_HEALTHY`; Auth, DB, REST and Storage healthy; REST exposes `public,graphql_public` |
| Supabase `execute_query` (SELECT only) | Tables, RLS flags, policies, grants, columns, constraints, functions, triggers, counts | 3 tables with RLS enabled; 18 policies; no views, functions, triggers, sequences, storage buckets or realtime publications; 3 users (none unconfirmed, none admin, none anonymous), 1 Google identity, 3 e-mail identities, 8 sessions, 0 MFA factors; 7 scans, 6 jobs, 0 projects; no row without an owner |
| Supabase `get_auth_config` | Auth settings | See section 4 and section 7 |
| Supabase `list_migrations`, `list_edge_functions`, `list_secrets`, `list_branches` | Migration history, functions, secret names, branches | 6 migrations; no edge functions; no secrets; no branches |
| Vercel `get_project`, `list_env_vars` | Project settings, deployment provenance, environment variable names | See section 4 and section 10 |
| GitHub API | Repository settings, advisory database | Public repository; no security features; advisories in section 12 |
| `fetch_page` | `https://ctpvhgjvflmtsilumasu.supabase.co/auth/v1/.well-known/jwks.json` | One key: `kty: EC`, `crv: P-256`, `alg: ES256`, `key_ops: verify` (LIVE) |
| `fetch_page` | `https://securescope-delta.vercel.app/` | Login page served (LIVE) |
| `fetch_page` | `https://securescope-api-et4p.onrender.com/` | `{"project":"SecureScope AI", ... "status":"running"}` (LIVE) |
| `fetch_page` | API `/health`, `/openapi.json`, `/docs`, `/scans/` (twice each for the first two) and the Vercel `/health` proxy | 7 requests failed to fetch on 2026-12-05; cause unknown |

### 5.3 Local evidence

- `python3 -m compileall backend` succeeded (syntax of every backend module is valid). The bytecode caches this created were deleted immediately; the 35 modified and 37 untracked paths that existed before the audit are unchanged.
- `npm audit --package-lock-only` in `frontend/` (sends the lockfile to the npm registry; installs nothing).
- No Python packages, no `node_modules`, no `nmap` and no security scanners are installed, and installing is not permitted, so no test suite, no local API instance and no dynamic probe was run.

---

## 6. Passed, failed, blocked and untested checks

Result meanings: **PASS** = the control is present and correct in code or configuration (not an exploit attempt); **PARTIAL** = the control exists but is incomplete; **FAIL** = a weakness was identified; **BLOCKED** = the test needs access or tooling that was unavailable; **NOT TESTED** = outside the read-only scope; **NOT VERIFIED** = the configuration could not be read; **INFO** = no defect, noted for awareness; **Not applicable** = the threat does not exist in this design. The severity column on a PASS or INFO row is the severity of the related informational finding, if any.

### A. Authentication and session security

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| A-01 | Access-token signature, issuer, audience and expiry are verified on every request | STATIC | PASS | — | `auth.py:45-71`, `token_verification.py:168-250` | — |
| A-02 | Algorithm confusion and `alg: none` are rejected | STATIC + LIVE (one EC P-256 key, `alg: ES256`) | PASS | — | `token_verification.py:122-131` | F-02 |
| A-03 | Signing keys are fetched from the project JWKS, cached and refreshed on unknown `kid` | STATIC | PASS | — | `token_verification.py:78-165` | F-31 |
| A-04 | Missing, malformed or expired token is answered with 401 | STATIC | PASS (code) | — | `auth.py:47-64` | — |
| A-05 | Live 401 on an unauthenticated request | LIVE | BLOCKED | — | API | Needs egress |
| A-06 | Signing-key outage is answered with 503, not 401 | STATIC | PASS | — | `auth.py:53-59` | — |
| A-07 | Admin role cannot be obtained from a token | STATIC + LIVE | PASS | INFO | `auth.py:67` | F-27 |
| A-08 | Password policy (length, complexity, breached-password check) | LIVE | FAIL | MEDIUM | Supabase Auth | F-03 |
| A-09 | CAPTCHA on sign-up, sign-in and reset | LIVE | FAIL | MEDIUM | Supabase Auth | F-04 |
| A-10 | Sign-in throttling against brute force | LIVE (config only) | NOT TESTED | — | Supabase Auth | F-04 |
| A-11 | E-mail confirmation is required for password sign-ups | LIVE | PASS | — | Supabase Auth | — |
| A-12 | Unverified e-mail sign-in is disabled | LIVE | PASS | — | Supabase Auth | — |
| A-13 | Refresh-token rotation is enabled | LIVE | PASS | — | Supabase Auth | — |
| A-14 | Session inactivity and absolute lifetime | LIVE | FAIL | LOW | Supabase Auth | F-26 |
| A-15 | Password change requires the current password | LIVE | FAIL | MEDIUM | Supabase Auth | F-06 |
| A-16 | Security notification e-mails on password or e-mail change | LIVE | FAIL | INFO | Supabase Auth | F-28 |
| A-17 | MFA is available to users | LIVE + STATIC | FAIL | MEDIUM | Frontend | F-05 |
| A-18 | OAuth uses PKCE; state and nonce are checked | STATIC + LIVE | PASS | — | `supabase.ts:21-31`, `oauth.ts` | — |
| A-19 | OAuth redirect targets are allow-listed | LIVE | PASS | INFO | Supabase Auth | F-30 |
| A-20 | Anonymous users are disabled | LIVE | PASS | — | Supabase Auth | — |
| A-21 | Manual identity linking is disabled | LIVE | PASS | — | Supabase Auth | — |
| A-22 | Session is stored in `localStorage` | STATIC | PASS (with note) | LOW | `supabase.ts` | F-07 |
| A-23 | Sign-out revokes the session; other sessions can be revoked | STATIC | PASS (code) | — | `AuthContext.tsx`, `SettingsPage.tsx` | — |
| A-24 | Live sign-in, refresh and sign-out | LIVE | BLOCKED | — | — | Needs test accounts |

### B. Authorization and IDOR

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| B-01 | Project read, update and delete require ownership | STATIC | PASS | — | `routers/projects.py:32-109` | — |
| B-02 | Scan read, update and delete require ownership | STATIC | PASS | — | `routers/scans.py:51-56, 129-149` | — |
| B-03 | Findings require ownership of the parent scan | STATIC | PASS | — | `routers/findings.py:29-60` | — |
| B-04 | Job read and delete require ownership | STATIC | PASS | — | `jobs.py:314-357` | — |
| B-05 | CSV and PDF reports require ownership (404 if invisible, 403 if owned by another) | STATIC | PASS | — | `main.py:76-105` | — |
| B-06 | Leon conversation and consent are keyed by the verified user id | STATIC | PASS | — | `leon/store.py`, `leon/router.py` | — |
| B-07 | A user id or scan id in a request body is refused | STATIC | PASS | — | `leon/router.py:88-104` | — |
| B-08 | `owner_id` cannot be written through the API | STATIC | PASS | — | `supabase_client.py` (insert sets it from the token; update strips it) | — |
| B-09 | A scan or job cannot be attached to another user's project | STATIC | PASS | — | `routers/scans.py:59-69` | — |
| B-10 | List routes filter by owner even without RLS | STATIC | PASS | — | `routers/scans.py:84`, `routers/projects.py:73`, `jobs.py:326-330` | — |
| B-11 | Dynamic two-user isolation (read, update, delete, reports) | LIVE | BLOCKED | — | — | Needs two authorised accounts |
| B-12 | Identifiers are validated before use in PostgREST filters | STATIC | FAIL | LOW | `supabase_client.py` | F-13 |

### C. Supabase schema and RLS

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| C-01 | RLS is enabled on `scans`, `jobs`, `projects` | LIVE | PASS | — | Database | — |
| C-02 | Every command has an owner-scoped policy (18 policies) | LIVE | PASS | — | Database | — |
| C-03 | Anonymous role gets no rows and cannot write | LIVE (policy and grant review) | PASS (static reasoning) | — | Database | — |
| C-04 | Live request as the anonymous role | LIVE | BLOCKED | — | — | Needs the anon key |
| C-05 | Grants are limited to what is needed | LIVE | FAIL | LOW | Database | F-15 |
| C-06 | `owner_id` is `NOT NULL` and references `auth.users` | LIVE | PASS | — | Database | — |
| C-07 | No views, security-definer functions, triggers or sequences in `public` | LIVE | PASS | — | Database | — |
| C-08 | No storage buckets or realtime publications | LIVE | PASS | — | Database | — |
| C-09 | `CHECK` constraints on status, type and name | LIVE | FAIL | LOW | Database | F-15 |
| C-10 | Foreign keys enforce same-owner references | LIVE | FAIL | LOW | Database | F-15 |
| C-11 | Schema changes are reproducible from the repository | LIVE | FAIL | LOW | `supabase/migrations/` | F-16 |
| C-12 | The service-role key is not used for user operations | STATIC | PASS | — | `supabase_client.py` | — |
| C-13 | Exposed REST schemas contain only intended objects | LIVE | PASS | — | `public` (3 tables), `graphql_public` (empty) | — |

### D. API security

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| D-01 | Every data route depends on `get_current_user` | STATIC | PASS | — | All routers | — |
| D-02 | Request bodies are validated by typed models; unknown fields are ignored or refused | STATIC | PASS | — | Routers, `leon/router.py` | — |
| D-03 | Request body size is limited | STATIC | PARTIAL | LOW | `leon/middleware.py` (16 KB for Leon only) | F-08 |
| D-04 | Rate limiting on every route | STATIC | FAIL | MEDIUM | `scan_limits.py`, `leon/limits.py` | F-08 |
| D-05 | Errors do not reveal database structure | STATIC | FAIL | LOW | `main.py:61-64` | F-12 |
| D-06 | API documentation is not public | STATIC + prior LIVE | FAIL | LOW | `main.py:20-27` | F-11 |
| D-07 | CORS allows only intended origins | STATIC | PASS | — | `main.py:47-58` | — |
| D-08 | CSRF | STATIC | Not applicable (Bearer tokens, no cookies) | — | — | — |
| D-09 | API responses carry `nosniff` and `no-store` | STATIC | PARTIAL | INFO | `vercel.json:37-86` adds `no-store` | F-34 |
| D-10 | Outbound calls to Supabase have a timeout | STATIC | PASS (httpx default, 5 s) | — | `supabase_client.py` | — |
| D-11 | Unexpected exceptions return a generic 500 | STATIC | PASS | — | FastAPI default | — |
| D-12 | Scan target is restricted to loopback in the route and in the worker | STATIC | PASS | — | `routers/scans.py:37-48`, `jobs.py:86-91` | — |
| D-13 | Live behaviour of error codes, redirects and methods | LIVE | BLOCKED | — | API | Needs egress |

### E. Injection and browser security

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| E-01 | SQL injection | STATIC | PASS (no SQL; PostgREST filters only) | — | — | F-13 |
| E-02 | Command injection in the scanner | STATIC | PASS (argument list, validated IP) | — | `scanner/scanner.py:41-57` | — |
| E-03 | SSRF | STATIC | PASS (no user-supplied URL; provider and Supabase URLs come from the environment) | — | — | — |
| E-04 | Path traversal and unsafe file handling | STATIC | PASS (no file I/O; filename sanitised) | — | `main.py:67-73` | — |
| E-05 | Stored or reflected XSS | STATIC | PASS (text rendering only; no HTML sinks) | — | Frontend | — |
| E-06 | CSV formula injection | STATIC | PASS | — | `report_generator.py:24-37` | — |
| E-07 | PDF markup injection | STATIC | PASS (`&`, `<`, `>` escaped) | — | `pdf_generator.py:69-78` | — |
| E-08 | XML parsing of scanner output | STATIC | PASS (nmap output; standard parser) | INFO | `scanner/scanner.py:71-75` | — |
| E-09 | Open redirect | STATIC | PASS (no user-controlled redirect) | — | Frontend | — |
| E-10 | Dangerous URL schemes and `target=_blank` | STATIC | PASS (`rel="noopener noreferrer"` on all external links) | — | Frontend | — |
| E-11 | Prompt injection into Leon | STATIC | PARTIAL | LOW | `leon/service.py` | F-23 |
| E-12 | Sensitive data in logs | STATIC | PASS (no token, header, body or row value logged) | — | Backend | — |

### F. Secrets and configuration

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | Secrets committed to the repository | STATIC (pattern scan of all files) | PASS (placeholders only) | — | `.env.example` | — |
| F-02 | `.env` files are ignored and excluded from the image | STATIC | PASS | — | `.gitignore`, `.dockerignore` | — |
| F-03 | Browser bundle contains only the anon key | STATIC + LIVE | PASS | — | Vercel env names | — |
| F-04 | No service-role key in the frontend environment | LIVE | PASS (by variable name) | — | Vercel | — |
| F-05 | Environment variables are documented | LIVE | FAIL | LOW | Vercel | F-18 |
| F-06 | Third-party secrets are not readable through management APIs | LIVE | FAIL | LOW | Supabase Auth | F-17 |
| F-07 | Default secrets in shipped code | STATIC | INFO | LOW | `backend/app/config.py` | F-21 |
| F-08 | Unverified token decoding is unreachable | STATIC | FAIL | LOW | `supabase_client.py` | F-19 |
| F-09 | Production image contains only needed packages | STATIC | FAIL | LOW | `requirements.txt` | F-20 |
| F-10 | Secret scanning and dependency scanning are enabled | LIVE | FAIL | MEDIUM | GitHub | F-09 |
| F-11 | Deployed commit is signed and on the default branch | LIVE | FAIL | LOW | Vercel | F-10 |
| F-12 | Render environment and logs | LIVE | BLOCKED | — | Render | Needs access |

### G. Leon AI security

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| G-01 | Provider key and address are never returned or logged | STATIC | PASS | — | `leon/router.py:105-131`, `leon/providers.py` | — |
| G-02 | No provider call without chat consent; data summary needs separate consent | STATIC | PASS (code) | — | `leon/router.py:169-173`, `leon/service.py:149-151` | — |
| G-03 | Only a bounded summary of the caller's data is sent | STATIC | PASS | — | `leon/context.py` | — |
| G-04 | Context is read with the caller's token and filtered by owner | STATIC | PASS | — | `leon/context.py:_owned` | — |
| G-05 | The data-block delimiter cannot be forged from field values | STATIC | PASS | — | `leon/context.py:_field` | — |
| G-06 | Provider errors do not leak provider details | STATIC | PASS | — | `leon/providers.py`, `leon/router.py:213-221` | — |
| G-07 | Request body size and message length are limited | STATIC | PASS | — | `leon/middleware.py`, `leon/safety.py:126-133` | — |
| G-08 | Per-user rate limit | STATIC | PARTIAL | LOW | `leon/limits.py` | F-24 |
| G-09 | Unsafe output is filtered | STATIC | PARTIAL | LOW | `leon/safety.py:152-158` | F-23 |
| G-10 | Conversation is cleared when consent is withdrawn | STATIC | FAIL | LOW | `leon/store.py` | F-25 |
| G-11 | Live provider call, consent flow and cross-user conversation test | LIVE | BLOCKED | — | — | Needs accounts and explicit authorisation |

### H. Frontend and HTTP security headers

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| H-01 | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` | STATIC | PASS (configuration) | — | `vercel.json:87-94` | — |
| H-02 | `Content-Security-Policy` | STATIC | FAIL | MEDIUM | `vercel.json` | F-07 |
| H-03 | `Strict-Transport-Security` | STATIC | NOT VERIFIED | — | Vercel | F-07 |
| H-04 | `Permissions-Policy` | STATIC | FAIL | LOW | `vercel.json` | F-07 |
| H-05 | `Cache-Control: no-store` on API paths | STATIC | PASS | — | `vercel.json:37-86` | — |
| H-06 | Source maps are not public | LIVE | PASS (`protectedSourcemaps: true`) | — | Vercel | — |
| H-07 | Cookies and cookie flags | STATIC | Not applicable (no cookies) | — | — | — |
| H-08 | Third-party scripts | STATIC | INFO (fonts bundled; Vercel Analytics enabled) | — | Vercel | F-07 |
| H-09 | Live response headers of the frontend and API | LIVE | BLOCKED | — | — | Needs egress |

### I. Infrastructure and deployment

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| I-01 | Container runs as a non-root user | STATIC | PASS (uid 10001) | — | `Dockerfile` | — |
| I-02 | Scanner cannot reach other hosts | STATIC | PASS | — | `scanner/scanner.py`, `jobs.py` | — |
| I-03 | Single-process assumption for jobs and limits | STATIC | INFO | — | `jobs.py`, `scan_limits.py` | F-08 |
| I-04 | Base image and OS packages are pinned | STATIC | FAIL | LOW | `Dockerfile` (`python:3.11-slim-bookworm`, `apt-get install nmap`) | F-01 |
| I-05 | Vercel project settings (build, install, output, node version) | LIVE | PASS | — | Vercel | — |
| I-06 | Automatic deployments from GitHub | LIVE | INFO (disabled; manual API deployments) | — | Vercel | F-10 |
| I-07 | Public aliases | LIVE | INFO | — | Vercel | F-33 |
| I-08 | TLS reachability of both hosts | LIVE | PASS (both served over HTTPS) | — | — | — |
| I-09 | TLS versions, ciphers, certificate chain | LIVE | NOT TESTED | — | — | Needs egress |
| I-10 | Backend deployment provenance, environment and logs | LIVE | BLOCKED | — | Render | Needs access |
| I-11 | Backups, recovery and monitoring | — | NOT TESTED | — | — | Out of scope |

### J. Dependencies

| ID | Test | Evidence | Result | Severity | Location | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| J-01 | Python direct dependencies against the advisory database | LIVE | FAIL (1 Critical, no patch) | MEDIUM | `requirements.txt` | F-02 |
| J-02 | Python transitive dependencies | LIVE + STATIC | FAIL (unverifiable; 3 Critical advisories not excluded) | HIGH (conditional) | `requirements.txt` | F-01 |
| J-03 | Lockfile and hashes for Python | STATIC | FAIL | LOW | `requirements.txt` | F-01 |
| J-04 | npm runtime packages (26) | LIVE (`npm audit`) | PASS (0 advisories) | — | `frontend/package-lock.json` | — |
| J-05 | npm development packages | LIVE (`npm audit`) | FAIL (1 Critical, 9 Moderate) | LOW | `frontend/package-lock.json` | F-09 |
| J-06 | Automated dependency scanning | LIVE | FAIL | MEDIUM | GitHub | F-09 |

**Totals (123 checks):** PASS 69 · PARTIAL 5 · FAIL 29 · BLOCKED 9 · NOT TESTED 3 · NOT VERIFIED 1 · informational 5 · not applicable 2.

---

## 7. Row level security and two-user isolation

### 7.1 What the live database shows (LIVE, read-only queries)

| Table | RLS | Policies | Owner column |
| --- | --- | --- | --- |
| `public.scans` | enabled | `owner_select` (SELECT), `scans_owner_insert` (INSERT), `scans_update_user` and `scans_update_admin` (UPDATE), `scans_delete_user` and `scans_delete_admin` (DELETE) | `owner_id uuid NOT NULL` → `auth.users(id)` |
| `public.jobs` | enabled | `jobs_owner_select`, `jobs_owner_insert`, `jobs_owner_update`, `jobs_owner_delete` (role `authenticated`) | `owner_id uuid NOT NULL` → `auth.users(id)` |
| `public.projects` | enabled | `projects_*_user` and `projects_*_admin` for SELECT, INSERT, UPDATE, DELETE | `owner_id uuid NOT NULL` → `auth.users(id)` |

Every user policy is `owner_id = auth.uid()` (for INSERT and UPDATE, in both `USING` and `WITH CHECK`). The six `*_admin` policies (two on `scans`, four on `projects`) test `auth.role() = 'admin'`, which no user token satisfies, so they never grant access.

The anonymous role holds table privileges but has no policy that can be true: `auth.uid()` is null and `auth.role()` is `anon`. It therefore reads no rows and cannot insert.

There are no views, no security-definer functions, no triggers and no sequences in `public`, so no policy can be bypassed through a view or a privileged function. There are no storage buckets and no realtime publications.

### 7.2 How the API adds a second layer (STATIC)

- Reads: `select_scan`, `select_project` and `select_job` fetch one row through PostgREST with the caller's token, then the route compares `owner_id` with the token's `sub`.
- Lists: the routes filter the returned rows by `owner_id` in Python.
- Writes: `owner_id` is set from the verified token on insert and stripped from update payloads; project references are resolved through an ownership check before a scan or job is attached.
- Leon: the context builder keeps only rows whose `owner_id` equals the caller's id.
- Reports: `find_saved_scan` applies the same check before a CSV or PDF is generated.

### 7.3 Two-user isolation test (BLOCKED)

A dynamic test that signs in as two users and attempts to read, update, delete and download the other user's scan, job, project, finding and Leon conversation **was not run**. It requires two authorised test accounts and explicit permission; creating accounts on the production project is outside the read-only scope. The existing script (`scripts/supabase_e2e_test.py`) and test (`tests/test_supabase_rls.py`) both create accounts, and the test file is not runnable as written (F-22).

What the static and configuration evidence supports: the policies are correct and complete for the three tables, and the API's own checks would still filter by owner if RLS were absent. This is not a substitute for the dynamic test.

---

## 8. API security

- **Authentication:** every route except `GET /`, `GET /health` and the documentation endpoints depends on `get_current_user`. A missing header, a token that fails verification, or a token without `sub` returns 401; a signing-key outage returns 503.
- **Authorization:** covered in section 7.
- **Input validation:** typed Pydantic models with length limits (project name 1-120, scan target 1-255, list limit 1-500). Leon's chat body forbids extra fields, limits the message to 4,000 characters and the body to 16 KB.
- **Rate limiting:** scan creation and Leon chat only; per process. See F-08.
- **Error handling:** generic 500 for unexpected exceptions; sanitised errors for projects and reports; raw PostgREST messages for scans, findings and jobs (F-12).
- **CORS:** four localhost origins with credentials. The production frontend is same-origin through the Vercel rewrite, so no cross-origin request is made. Adding the production origin would need approval and is not required.
- **CSRF:** not applicable; the API authenticates with a Bearer token and sets no cookies.
- **Documentation:** `/docs`, `/redoc` and `/openapi.json` are public (F-11).
- **Headers:** none from the API itself; `Cache-Control: no-store` is added by the Vercel rewrite for proxied paths.
- **Transport:** the API calls Supabase over HTTPS with the default httpx timeout (5 s) and creates a new client per call.
- **Scanner:** only `127.0.0.1` and `::1` are accepted, checked in the route and again in the worker; `nmap` runs as a list of arguments with a 90-second timeout; the container user is non-root.

---

## 9. Leon AI security

**Design.** Leon is off until the backend environment names a provider and a model. Two independent consents are stored per user in process memory: `chat` (messages and recent conversation may be sent to the provider) and `data` (a bounded summary of the user's SecureScope data may be sent with a question about that data). Both are off until the user turns one on, and a restart resets them to off.

**Controls found (STATIC).**

| Control | Implementation |
| --- | --- |
| No provider call without consent | `leon/router.py` returns 403 before the rate limit; `leon/service.py` checks again immediately before the provider call |
| Data minimisation | At most 5 scans (20 findings of the newest, 3 of older ones), 8 jobs, 10 projects; each field shortened to 160 characters; total bounded (6,000 characters by default) |
| Isolation | Rows are read with the caller's token and filtered again by `owner_id` |
| Untrusted data handling | Control characters removed, angle brackets stripped so the block delimiter cannot be forged, system prompt states the block is data |
| Secret handling | The API key is read from the environment, sent only to the provider, never returned by `/api/leon/status` and never logged; provider error bodies are never shown or logged |
| Abuse limits | 20 requests per minute per user, 4,000-character messages, 16 KB bodies, 4,096 output tokens, 30-second provider timeout |
| Output handling | The answer is screened by two keyword patterns and rendered as plain text in the browser |

**Weaknesses.** Prompt-injection resistance relies on the system prompt and keyword screens (F-23). The rate limit is per process and per minute (F-24). Withdrawing consent does not clear the conversation (F-25). Consent changes are not recorded anywhere durable (F-35).

**Not tested.** No request was sent to Groq or Ollama. The consent flow, the provider call, the provider's handling of the data block and cross-user conversation isolation were not exercised (G-11).

**Data that leaves the deployment when Groq is configured:** the user's question, up to 12 previous messages (2,000 characters each), and, with data consent, a summary containing scan targets (IP addresses), project names, finding descriptions and job states. The interface discloses the provider and its terms before consent (Settings → Privacy).

---

## 10. Secret exposure (values redacted)

| Secret category | Where it lives | Exposure assessment |
| --- | --- | --- |
| Supabase anon key (public by design) | Vercel environment `VITE_SUPABASE_ANON_KEY`; browser bundle; `.env.example` placeholder | Expected. It is the only credential in the browser |
| Supabase URL | Vercel environment `VITE_SUPABASE_URL` | Public |
| Supabase service-role key | Optional backend variable `SUPABASE_SERVICE_KEY`; used only by the unrouted `admin_create_user` | Not present in the frontend environment (checked by variable name). The Render environment could not be inspected |
| Google OAuth client secret | Supabase Auth configuration | Readable in plaintext through the Management API by any principal with project-management access (F-17) |
| AI provider API key | Backend variable `LEON_API_KEY` (Render) | Never returned by the API or logged (STATIC). The Render environment could not be inspected |
| Vercel variable named after the Supabase project reference | Vercel environment (production and preview) | Content and purpose unknown (F-18) |
| Test RSA private key | `tests/test_jwt_verification.py:10` | A test fixture, described as truncated and unused. Not a real credential; secret scanners will flag it |
| Default JWT secret `dev-secret-change-me` | `backend/app/config.py` | Legacy module, not imported by the application and excluded from the image (F-21) |

A pattern scan of every file in the working tree for API-key, token and private-key formats found no real credential; the only matches were placeholders in `.env.example`, the variable names `SUPABASE_SERVICE_KEY` and `LEON_API_KEY`, a test name, and the test key above. Git history was not scanned (see section 15).

---

## 11. Production HTTP headers

Live response headers could not be captured: the sandbox has no egress to the production hosts (`curl` fails during the TLS handshake) and the page-fetch tool does not return headers. The table below is the configuration found in `frontend/vercel.json` and the backend code.

| Header | Frontend (Vercel) | API (Render) | Assessment |
| --- | --- | --- | --- |
| `Strict-Transport-Security` | Not configured | Not configured | Vercel may add it by default; not verified. Add it explicitly |
| `Content-Security-Policy` | Missing | Not applicable | Add (F-07) |
| `X-Content-Type-Options: nosniff` | Set for all paths | Not set | Add to the API responses |
| `X-Frame-Options: DENY` | Set for all paths | Not set | Good; a CSP `frame-ancestors` would supersede it |
| `Referrer-Policy: strict-origin-when-cross-origin` | Set for all paths | Not set | Good |
| `Permissions-Policy` | Missing | Not applicable | Add (F-07) |
| `Cache-Control: no-store` | Set for `/api`, `/scans`, `/jobs`, `/health` | Not set | Good for the proxied paths |
| `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` | Missing | Not applicable | Optional hardening |
| `x-vercel-enable-rewrite-caching: 0` | Set for API paths | — | Prevents caching of proxied API responses |

To verify on a machine with internet access:

```
curl -sSI https://securescope-delta.vercel.app/
curl -sSI https://securescope-api-et4p.onrender.com/health
curl -sSI https://securescope-api-et4p.onrender.com/openapi.json
```

---

## 12. Dependency vulnerabilities

Sources: `npm audit --package-lock-only` against the npm registry (2026-12-05) and the GitHub Advisory Database (2026-12-05). No package was installed or upgraded.

### 12.1 Python — direct dependencies (pinned)

| Package | Version | Advisories | Assessment |
| --- | --- | --- | --- |
| `fastapi` | 0.165.1 | none | Requires `starlette>=1.6.0`, `pydantic>=2.9.0`, `anyio>=4.1.0`, `opentelemetry-api>=1.44.0` |
| `uvicorn[standard]` | 0.55.0 | none | Brings `h11`, `httptools`, `python-dotenv`, `pyyaml`, `uvloop`, `watchfiles`, `websockets` |
| `httpx` | 0.28.1 | none | Brings `certifi`, `httpcore`, `idna`, `anyio` |
| `reportlab` | 5.1.3 | none | Brings `pillow>=13.0.0` (fixed), `charset-normalizer` |
| `python-jose` | 3.5.0 | **GHSA-3qf3-8w2g-rqmx (CVE-2026-85394, Critical, CVSS 9.1, no patch)** | Mitigated by the explicit algorithm allow-list; see F-02. Brings `ecdsa`, `rsa`, `pyasn1` |
| `supabase` | 2.34.1 | none | Not imported by the backend (F-20) |
| `passlib[bcrypt]` | 1.9.6 | none | Not imported by the backend (F-20) |
| `pytest` | 9.2.0 | none | Test tool in the production image (F-20) |
| `opentelemetry-api` | `>=1.44.0,<1.46` | none | Correctly capped: 1.46.0 breaks every request |

### 12.2 Python — transitive dependencies (unpinned)

| Package | Constraint | Critical or High advisories in range | Notes |
| --- | --- | --- | --- |
| `certifi` | any | **GHSA-6q48-6c7w-9gw2 (Critical)**: `< 2026.10.18` | In the TLS trust path of the backend (F-01) |
| `h11` | `>=0.8` | **GHSA-vqfr-h8mv-ghfj (Critical, CVSS 9.1)**: `< 0.16.0` | Probably unused at runtime because `httptools` is installed (F-01) |
| `anyio` | `>=4.1.0` | **GHSA-82r6-8w77-94w6 (Critical)**: `< 4.14.2`; GHSA-3w57-8xmc-8v26 (High): `>=4.14.0,<4.14.2` | `TLSStream` is not used by the application (F-01) |
| `ecdsa` | `!=0.15` | GHSA-wj6h-64fc-37mp (High, no patch) | Timing attack on signing; verification only here |
| `rsa` | `>=4.0,<5.0` | GHSA-xrx6-fmxq-rjj2 (High): `< 4.7` | Not used: the project signs with ES256 |
| `pyasn1` | `>=0.5.0` | Several High (DoS) for `<= 0.6.4` | Reached only for RSA keys |
| `starlette` | `>=1.6.0` | none in range | All advisories affect `< 1.3.1` |
| `pydantic`, `pillow`, `pyyaml`, `websockets`, `idna`, `python-dotenv` | — | none in the allowed range | — |

The latest release of each package is fixed, so a fresh build today would resolve safe versions. The versions inside the running image are unknown.

### 12.3 npm — `frontend/package-lock.json` (lockfile version 3, 208 packages, 26 runtime)

| Package | Version | Severity | Advisory | Scope |
| --- | --- | --- | --- | --- |
| `cross-spawn` | 7.0.6 | Critical | GHSA-ghv9-86vm-4v8m, GHSA-w3gc-668g-rf8f, GHSA-m6qr-m48x-3xhh (command and argument injection on Windows) | Development only (via `eslint`) |
| `minimatch` | 10.2.6 | Moderate | GHSA-g3hv-75wg-m249 (DoS), GHSA-c859-jr93-m5j4 (escape mismatch) | Development only |
| `eslint` | 10.12.0 | Moderate | via `minimatch` | Development only |
| `@typescript-eslint/*`, `typescript-eslint`, `@eslint/config-array` | 8.x | Moderate | via `minimatch` and `typescript-estree` | Development only |

None of the 26 runtime packages has an advisory. The development findings do not reach the browser bundle; they affect local development on Windows and the build environment. `npm audit` reports fixes available for all of them.

### 12.4 Process gaps

- No Python lockfile or hashes; no `.python-version`; the base image tag and the `nmap` OS package are not pinned.
- No Dependabot, secret scanning or code scanning on the repository.
- The lockfile on `main` differs from the deployed branch's lockfile.

---

## 13. Prioritized fixes

Nothing below has been implemented. Each item needs your approval before any change.

### P0 — Verify now (no code change)

1. **Check the running image's dependency versions** (`certifi`, `h11`, `anyio`, `pyasn1`, `rsa`) in the Render shell and rebuild if any is in an affected range (F-01).
2. **Confirm the backend's deployed commit and environment** (`SUPABASE_JWKS` unset, `LEON_*` as intended, `SUPABASE_SERVICE_KEY` unset unless needed) (F-31).
3. **Rotate the Google OAuth client secret** if the management-tool output of this audit was shared (F-17).
4. **Identify the Vercel variable named after the project reference** (F-18).

### P1 — High value, small changes

5. **Authentication settings in Supabase:** password minimum 8 or more, leaked-password check, CAPTCHA, "require current password" for password changes, security notification e-mails, session inactivity timeout (F-03, F-04, F-06, F-26, F-28).
6. **Add a Content-Security-Policy, HSTS and Permissions-Policy** to `frontend/vercel.json`, and `X-Content-Type-Options` to API responses (F-07, F-34).
7. **Disable the public API documentation in production** (F-11).
8. **Add an edge or middleware rate limit** for all authenticated routes and for report downloads (F-08, F-14).
9. **Enable Dependabot, secret scanning and push protection**, and add `npm audit` and `pip-audit` to CI on the deployed branch (F-09).
10. **Plan the python-jose migration** and add the HS256-rejection test (F-02).

### P2 — Code and schema hardening

11. Validate identifiers as UUIDs before building PostgREST filters (F-13).
12. Route all endpoints through the error sanitiser; store a fixed reason in `jobs.error` (F-12).
13. Cap findings count and size in the report generator and the Leon context query; add `CHECK` constraints; revoke `anon` grants; enforce same-owner references (F-14, F-15).
14. Delete the dead unverified-decode code and `_decode_unverified`; remove the legacy SQLite modules or mark them legacy; move `pytest` out of the production requirements; remove `passlib[bcrypt]` and `supabase` if unused (F-19, F-20, F-21).
15. Leon: daily and process-wide caps, clear the conversation when consent is withdrawn, keep the "no tools" constraint (F-23, F-24, F-25).
16. Add the baseline migrations to the repository and record the applied files (F-16).
17. Rewrite `tests/test_supabase_rls.py` against two pre-created accounts (F-22).
18. Add MFA enrolment and verification to the application (F-05).

### P3 — Governance

19. Make the deployed branch the default branch, sign commits, and record the deployed commit for both frontend and backend (F-10).
20. Pin the base image digest and the `nmap` package version (F-01).

---

## 14. Issues requiring live account access or other authorisation

| Item | What is needed | Why it matters |
| --- | --- | --- |
| Two-user isolation test (B-11) | Two authorised test accounts and permission to create and delete test scans, jobs and projects | Confirms that one user cannot read, change or download another user's data through the API and through PostgREST |
| Live API behaviour (A-05, D-13) | A shell with outbound access to `securescope-api-et4p.onrender.com` | Confirms 401/403/404/429 codes, the public documentation, redirect behaviour and response headers |
| Live header capture (H-09) | The same shell (`curl -I`) | Confirms HSTS, CSP and the headers in `vercel.json` |
| Anonymous-role request (C-04) | The anon key (public) and a shell with egress | Confirms that PostgREST returns no rows for the anonymous role |
| Brute-force and sign-in throttling (A-10) | A test account and permission for a small, controlled number of attempts | Establishes the real sign-in rate limit |
| Leon live tests (G-11) | A test account, explicit authorisation for provider calls, and a configured provider | Confirms consent gating, provider error handling and conversation isolation |
| Render environment, logs and image (F-12, I-10, F-01) | Read access to the Render service | Confirms the deployed commit, environment variables, dependency versions and that no secret is logged |
| Git history secret scan | The release commits are not in the local clone and fetching would alter the repository | Confirms that no secret was committed and later removed |

---

## 15. Limitations

1. **No dynamic testing.** FastAPI, httpx, pytest, python-jose, Pydantic, ReportLab and Uvicorn are not installed, `frontend/node_modules` is absent, and installing packages was not permitted. No test suite, no local API instance and no exploit attempt was run.
2. **No browser.** No browser automation or screenshot was possible; frontend findings are from source review.
3. **Production API reachability was intermittent.** Of eight low-volume requests to the API and its proxy, one succeeded (`GET /`); the others failed to fetch. The cause is unknown. The API's live behaviour is therefore unverified, and the earlier observation of a public `/openapi.json` (2026-12-04) could not be repeated.
4. **Backend provenance is unknown.** The code reviewed is the working tree, which is byte-identical to `67500b2`. Whether the Render service is running that commit could not be established.
5. **No access to Render.** Environment variables, logs, instance count and the image contents were not inspected.
6. **Management-plane data.** Supabase and Vercel were inspected through the connected tools with read-only calls. Encrypted environment values were not decrypted and are not reproduced here. The Supabase auth configuration response contained a provider client secret; it was not recorded.
7. **Git history was not scanned.** The local clone contains a single grafted commit, and the release commits are absent; the repository was left untouched.
8. **Dependency data is point-in-time.** Advisories are from 2026-12-05; transitive Python versions were not resolved.
9. **No load or denial-of-service testing** was performed, in line with the testing limits.
10. **One accidental side effect, corrected.** A syntax check (`python3 -m compileall backend`) created 30 `.pyc` files under `backend/**/__pycache__/`. They were deleted immediately. The 35 modified and 37 untracked paths that existed before the audit are unchanged; the only addition to the working tree is this report.
11. **Not a compliance assessment.** No GDPR, SOC 2 or PCI DSS conclusion is drawn.
