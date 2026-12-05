# Technical decisions

This document records the main technical decisions behind SecureScope AI. Every entry is **retrospective**: it was written on 2026-12-05 from the code, the comments in the code and the existing documents. The repository does not contain a decision log, so where a reason was not recorded, the entry says so and describes only what can be observed.

Each entry has the same shape:

- **Evidence:** where the decision can be seen.
- **Recorded reason:** what the repository says about why, with the source.
- **Trade-offs:** what the choice gives and what it costs.
- **Limits today:** what follows from the choice in the current implementation.

## Contents

- [1. Supabase Auth instead of custom authentication](#1-supabase-auth-instead-of-custom-authentication)
- [2. PostgreSQL with row level security, reached with the caller's token](#2-postgresql-with-row-level-security-reached-with-the-callers-token)
- [3. FastAPI for the backend](#3-fastapi-for-the-backend)
- [4. Nmap for port discovery, restricted to loopback](#4-nmap-for-port-discovery-restricted-to-loopback)
- [5. Rule-based risk scoring](#5-rule-based-risk-scoring)
- [6. In-process background jobs](#6-in-process-background-jobs)
- [7. In-memory scan limits](#7-in-memory-scan-limits)
- [8. Optional, consent-gated AI assistant](#8-optional-consent-gated-ai-assistant)
- [9. Leon state kept in memory](#9-leon-state-kept-in-memory)
- [10. Reports generated in memory](#10-reports-generated-in-memory)
- [11. Frontend navigation without a router](#11-frontend-navigation-without-a-router)
- [12. One origin in production instead of CORS](#12-one-origin-in-production-instead-of-cors)
- [13. Fixed error messages for projects and reports](#13-fixed-error-messages-for-projects-and-reports)
- [14. PyJWT with an explicit algorithm allow-list](#14-pyjwt-with-an-explicit-algorithm-allow-list)
- [15. Direct dependencies pinned, transitive dependencies not](#15-direct-dependencies-pinned-transitive-dependencies-not)
- [16. Offline tests with a PostgREST stand-in](#16-offline-tests-with-a-postgrest-stand-in)
- [17. A baseline migration that recreates the live schema](#17-a-baseline-migration-that-recreates-the-live-schema)
- [18. Four test suites, by what they run against](#18-four-test-suites-by-what-they-run-against)
- [19. No service-role key in the backend](#19-no-service-role-key-in-the-backend)

## 1. Supabase Auth instead of custom authentication

**Evidence.** `frontend/src/supabase.ts`, `AuthContext.tsx`, `AuthRoutes.tsx`, `oauth.ts`; `backend/app/token_verification.py`, `auth.py`. The backend has no password handling, no user table and no session store.

**Recorded reason.** None for the choice itself: the repository does not record why Supabase Auth was preferred to a custom implementation. `docs/DEPLOYMENT.md` (section 6) describes the behaviour, not the reason: "Sign-in and sign-up are the same flow. Supabase creates the account the first time a Google user signs in, as long as new sign-ups are allowed." The token module does record why verification is centralised: "The API's auth dependency (`backend.app.auth`) and the Supabase data client (`backend.app.supabase_client`) both verify tokens here, so a token is accepted or rejected the same way on every path."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| Sign-up, sign-in, OAuth, password reset, refresh-token rotation and email delivery without application code | The application depends on Supabase's behaviour and settings |
| Tokens are standard JWTs that the backend verifies locally against the project's published key set, so no call to Supabase is made per request | A fetched key set is reused for an hour, so a signing key removed from the project stays accepted until the cache expires |
| The same identity is used by the database's row level security | Account security features (password policy, MFA, session lifetime) are settings of the Supabase project, not code the repository controls |

**Limits today.** The session is kept in `localStorage`. There is no MFA, no CAPTCHA, no leaked-password check and a minimum password length of 6 (recorded by the audit on 2026-12-05). Google sign-in depends on the provider being enabled. Apple sign-in is implemented but hidden. When the signing keys cannot be loaded, every authenticated request answers `503` so that a server-side outage is not mistaken for a rejected token. A project that signs with the legacy shared secret publishes no key set, so it cannot be used unless `SUPABASE_JWKS` is set (`docs/DEPLOYMENT.md`, sections 2 and 5).

## 2. PostgreSQL with row level security, reached with the caller's token

**Evidence.** `backend/app/supabase_client.py`; `supabase/migrations/20261203000100_securescope_rls_policies.sql`; the 18 live policies listed in [DATABASE.md](DATABASE.md).

**Recorded reason.** The policy migration states the model: "The backend forwards the signed-in user's JWT to PostgREST, so these policies are what keeps one user's rows invisible to every other user. The API's own ownership checks are a second line of defence, not a replacement for them."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| Isolation is enforced by the database, so a mistake in one route does not expose another user's rows | The API must forward the user's token and must never use the service-role key for user data |
| The API's own owner check still applies when row level security is off, which the tests demonstrate | Two layers must be kept consistent; the audit found the admin role inert in the API, in the policies and in the admin helper |
| No connection pool, no ORM and no migration runner are needed for a small schema | Every query is an HTTP request with a new client; there are no transactions across requests |

**Limits today.** Row level security is not proven by an automated test. The baseline table-creation SQL is not in the repository. There are no `CHECK` constraints, the grants are broader than needed, and the database does not prevent a row from referencing another user's project.

## 3. FastAPI for the backend

**Evidence.** `requirements.txt` pins `fastapi==0.165.1`; `backend/app/main.py` and the routers use Pydantic models, `Depends`, `BackgroundTasks` and FastAPI's exception handlers.

**Recorded reason.** None. The repository does not record why FastAPI was chosen over other Python frameworks.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| Request validation and response shapes are declared as Pydantic models, with `422` answers generated automatically | The pinned version depends on `opentelemetry-api`, which had to be constrained to `<1.46` for a recorded incompatibility |
| Dependencies such as `get_current_user` are declared per route, which makes the authentication requirement visible in the route signature | Framework defaults expose `/docs`, `/redoc` and `/openapi.json` publicly unless they are disabled |
| Background tasks run after the response without a separate worker | Those tasks run in the request's process, which is the basis of decision 6 |

**Limits today.** The OpenAPI metadata carries the `VERSION` value, `1.6.0`; `tests/unit/test_main.py` fails if the two differ. The documentation routes are public.

## 4. Nmap for port discovery, restricted to loopback

**Evidence.** `backend/scanner/scanner.py`; `backend/app/routers/scans.py` (`get_loopback_target`); `backend/app/jobs.py` (`_loopback_target`); `Dockerfile`; `docs/DEPLOYMENT.md`, section 7.

**Recorded reason.**

- Scope: "This restriction is deliberate and stays. Target validation is checked in the route and again in the worker, and nothing in this release weakens it or exposes the scanner to arbitrary networks. Opening the scanner to other targets would turn a hosted API into a scanning service for third parties, and every target would need the owner's permission." (`docs/DEPLOYMENT.md`, section 7)
- Scan type, from the `Dockerfile` comment: The scanner runs "nmap -sT" (connect scan), which needs no raw-socket privileges, and the API writes nothing to disk, so a non-root user is enough.
- Command: `nmap -sT -T3 --top-ports 100 -oX - <target>`, run as an argument list with a 90-second timeout.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| A well-known tool with reliable output, parsed from XML | The API host must have Nmap and its data files installed |
| No raw sockets, so the container can run as a non-root user | A connect scan is slower and noisier than a SYN scan |
| A hosted deployment cannot be turned into a scanning service for third parties | A hosted backend can only scan itself, which makes the feature much less useful in the cloud |

**Limits today.** The top 100 TCP ports only, no service or version detection, no UDP. A real scan on the hosted backend examines the container's own loopback interface. The repository describes an authorised local agent for private networks as a separate component that is "not designed, built or scheduled in this release".

## 5. Rule-based risk scoring

**Evidence.** `backend/risk_engine/engine.py`, `explanations.py`; `frontend/src/lib/analytics.ts`; the risk tables in the [README](../README.md#risk-scoring).

**Recorded reason.** The modules state what the scoring is and is not: "Classify a security finding using transparent rules. This is a preliminary triage score, not a confirmed vulnerability assessment" (`engine.py`) and "This module explains assessment findings. It does not independently confirm that a vulnerability exists" (`explanations.py`). The repository does not record why CVE matching or a probabilistic model was not used.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| Every score can be traced to the rules that matched, and the rules fit in one table | It cannot detect a vulnerable service version, a misconfiguration or a missing patch |
| Deterministic and easy to test | The rules are shallow: three conditions, a maximum score of 4 and no `CRITICAL` level |
| No external data to maintain | The explanation text is fixed per port and service name |

**Limits today.** The `encrypted` flag is a service-name heuristic, not a TLS check. The dashboard's risk index is derived in the browser from these scores and is not a standard metric.

## 6. In-process background jobs

**Evidence.** `backend/app/jobs.py`; `Dockerfile` ("One process only: scan jobs run inside this Uvicorn worker"); `docs/DEPLOYMENT.md`, section 8.

**Recorded reason.** The code and the guide describe the mechanism and its consequences. The guide says: "A scan job is executed by a FastAPI background task inside the API process that received the request. There is no external queue and no worker process." A durable queue is listed as a future improvement, so the choice is known to be temporary.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| No queue, broker or worker deployment to run and secure | A restart loses a running job |
| The job row is the only shared state, and the stale check reconciles it afterwards | Exactly one API process is required; several workers or replicas would each run only their own jobs |
| The caller's token is available to the worker for the duration of the scan | That token is held in memory for the length of the scan, which the scanner bounds at 90 seconds |

**Limits today.** A job that has not moved for 15 minutes is marked `failed` on its next read. The deployment cannot be scaled horizontally.

## 7. In-memory scan limits

**Evidence.** `backend/app/scan_limits.py`; `backend/app/leon/limits.py`; `docs/DEPLOYMENT.md`, section 8.

**Recorded reason.** The module records the trade-off explicitly: "Making all three exact across instances needs a shared store (for example Redis) or a database function; neither is used here."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| No extra infrastructure; the limits are simple to test | The request counter and the process-wide cap are lost on restart |
| The per-user cap on active scans is read from the `jobs` table, so it survives a restart | With several instances each counts its own requests, and two instances can accept the last free slot together |

**Limits today.** Only scan creation and Leon chat are limited. Reads, report downloads and project writes are not.

## 8. Optional, consent-gated AI assistant

**Evidence.** `backend/app/leon/`; `frontend/src/pages/LeonPage.tsx`, `components/LeonConsent.tsx`, `settings.ts`; commit `c98b36b` "fix(leon): separate AI transfer and data consent".

**Recorded reason.**

- Two separate choices: "The user allows two separate things, each with its own route, and both are off until the user turns one on" (`leon/router.py`).
- One provider abstraction: "The abstraction is one method, `complete`, so a different provider (a local model, another hosted API) can be added without touching the conversation service. The only adapter today speaks the OpenAI-compatible chat API" (`leon/providers.py`).
- No fallback: "Leon makes one request, to the configured address, and has no fallback provider: a local failure is never answered by a hosted model." (`docs/DEPLOYMENT.md`, section 2)
- No tools: the system prompt states "You cannot start scans, run commands or change any system."
- Off by default: "Leon is off until it has an address and a model, so an API that has not been configured for Leon never calls an AI provider" (`leon/config.py`).

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| No data leaves the API without an explicit choice, and the two kinds of data are consented to separately | The user must turn a switch on before the assistant does anything |
| A local model keeps the data on the machine; a hosted model is faster and larger | A provider that is down means no answer, because there is no fallback |
| The model cannot change state, so a wrong or manipulated answer has limited impact | The assistant cannot act; it can only explain |
| The provider can be swapped through environment variables | Two Groq reasoning models receive extra request parameters, selected by model name, which must be maintained as models change |

**Limits today.** The keyword screens are a first line of defence and are easy to bypass. Natural-language instructions stored in project names or targets still reach the model. There is no daily cap. No request has been sent to a live provider from this project.

## 9. Leon state kept in memory

**Evidence.** `backend/app/leon/store.py`.

**Recorded reason.** "Leon adds no table to the database, so nothing here changes the Supabase schema." The module also records the consequence: "Conversations are kept in memory and are lost when the API restarts. Consent is kept in memory too, so after a restart it is off again; while the process runs it is never dropped."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| No schema change and no migration for a feature that is optional | Conversations and consent do not survive a restart |
| Consent returns to off after a restart, which is the safe default | There is no durable record of a consent change |
| A conversation is keyed by the verified token subject and cannot be read by another user | The conversation of the least recently active of 1,000 users is dropped |

**Limits today.** Turning chat consent off does not delete the conversation; clearing it is a separate action. The audit notes that the lack of a consent record may not meet record-keeping expectations.

## 10. Reports generated in memory

**Evidence.** `backend/reports/report_generator.py`, `pdf_generator.py`; `backend/app/main.py` report routes; `Dockerfile` ("the API writes nothing to disk").

**Recorded reason.** None beyond the Dockerfile statement. The repository does not record why reports are not stored as files or in the database.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| No storage, no cleanup and no access control for files | Every download repeats the work and loads the whole scan into memory |
| The report always reflects the current scan row | The size of a scan is not limited, so generation time and memory are not bounded |
| The application writes nothing to disk, so the container needs no writable volume | A large findings array can be requested repeatedly (audit F-14) |

**Limits today.** Generation is synchronous. There is no size cap and no rate limit on report downloads.

## 11. Frontend navigation without a router

**Evidence.** `frontend/package.json` has no router dependency; `frontend/src/App.tsx` reads `window.location.pathname` once; `frontend/src/Workspace.tsx` keeps the current page in React state.

**Recorded reason.** None. The repository does not record this as a decision.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| One less dependency and a small amount of code | Workspace pages have no URLs, so they cannot be linked or bookmarked |
| The two addressable pages, `/oauth/callback` and `/reset-confirm`, are handled directly | The browser's Back button does not move between workspace pages; it can leave the application |
| The workspace can be lazy-loaded as a single chunk | Navigation state is lost on reload, which returns to the dashboard |

**Limits today.** The README lists this under known limitations. Adding a router is in [ROADMAP.md](ROADMAP.md).

## 12. One origin in production instead of CORS

**Evidence.** `frontend/vercel.json` rewrites; `backend/app/main.py` CORS list of four localhost origins; `docs/DEPLOYMENT.md`, "CORS".

**Recorded reason.** The guide recommends it: "serve the frontend and the API from one origin and forward `/api`, `/scans` and `/jobs` to the API (section 4). No cross-origin request is made and CORS does not apply."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| No cross-origin requests in production, so the API needs no production origin in its CORS list | The frontend host must be able to proxy to the API; the paths are fixed in `vercel.json` |
| The API can keep a narrow CORS list | Pointing the build at another origin with `VITE_API_BASE_URL` requires a code change in `main.py` |

**Limits today.** The rewrite targets one Render address that is written into `vercel.json`. The API adds no security headers of its own (audit F-34); the headers a browser sees are the frontend host's.

## 13. Fixed error messages for projects and reports

**Evidence.** `backend/app/errors.py`; the project and report routes; `backend/app/jobs.py` (`_failure_reason`).

**Recorded reason.** "A PostgREST message can name tables, columns and constraints, so it is logged and never returned." (`errors.py`)

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| Project and report failures do not reveal the schema | The caller cannot tell what went wrong beyond the status code |
| The status code is preserved, so "not found" and "not authorized" are still distinguishable | The behaviour is inconsistent: scan, finding and job routes relay the database's message (audit F-12) |

**Limits today.** A failed scan stores the exception text, up to 500 characters, in `jobs.error`, so database wording can appear there.

## 14. PyJWT with an explicit algorithm allow-list

**Evidence.** `requirements.txt` pins `PyJWT[crypto]==2.15.1`; `backend/app/token_verification.py` (`_ALGORITHMS_BY_KEY_TYPE`, `allowed_algorithms`, `keys_for_algorithm`, `_DECODE_OPTIONS`).

**Recorded reason.** "The algorithms each JWK key type may be used with. A token's algorithm has to match the type of the key that verifies it, which is what stops a token signed with some other algorithm from being accepted." The library was replaced on 2026-12-05: "python-jose 3.5.0 has an unpatched advisory with no fix version (PYSEC-2026-4298, CVE-2026-85394), and it brings ecdsa, which has one of its own."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| The library is maintained and has no known advisory; `pip-audit` reports none for `requirements.txt` | PyJWT validates more claims than python-jose did: a `sub` or `jti` that is not a string is refused |
| The allow-list is derived from the key set, so a project that signs with ES256 accepts only ES256 | An `oct` key in the set allows HS256 for tokens signed with that key's secret |
| A token is given only to the keys whose type and `alg` allow its algorithm, so the library never sees a key of the wrong type | A key that names an `alg` its type cannot verify is ignored |
| A key that is too short or malformed is not used, and a key set with no usable key is a server error | A project whose shared secret is shorter than 32 bytes can no longer be verified by this backend |

**Limits today.** `iat` is not checked, so a token minted by a clock a moment ahead of this server is accepted; `nbf` and `exp` are checked with no leeway. The audience check also accepts the anon key, which no issued token uses. The change was verified by 33 test functions in `tests/unit/test_token_verification.py` and 6 in `tests/unit/test_jwt_verification.py`, in an environment without python-jose.

## 15. Direct dependencies pinned, transitive dependencies not

**Evidence.** `requirements.txt`; `docs/DEPLOYMENT.md`, section 3.

**Recorded reason.** The guide records both the choice and its limit: "`requirements.txt` pins the direct dependencies to the versions this release was tested with (Python 3.11.2)... Transitive dependencies are not pinned: a fresh install can resolve slightly different versions of them." It also records why one transitive dependency is constrained: FastAPI 0.165.1 fails with `opentelemetry-api` 1.46.0, so the file requires `>=1.44.0,<1.46`.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| The five pinned direct dependencies install at the tested versions | The remaining packages are resolved at build time, so two builds can differ |
| The one known incompatibility is documented and constrained | No lockfile or hash pinning exists |

**Limits today.** The audit's highest finding is that three transitive packages have Critical advisories in versions the running image may contain, and the image could not be inspected. `pip-audit` reports no known vulnerability for the pinned set on 2026-12-05; the running image was not inspected. `pytest` is in `requirements-dev.txt`, which the production image does not install.

## 16. Offline tests with a PostgREST stand-in

**Evidence.** `tests/postgrest_double.py`; `tests/conftest.py`.

**Recorded reason.** "It answers the HTTP requests the real Supabase REST API would, so the tests exercise `backend.app.supabase_client`, the routers and the scan worker together. It is test-only: the application never falls back to a local store." (`tests/postgrest_double.py`)

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| The suite runs without a Supabase project, a network or credentials | The stand-in models row level security; it does not prove that PostgreSQL enforces it |
| Row level security can be switched off to test the API's own checks | The database is tested separately, on a real server (decision 18) |
| Nmap and the AI provider are mocked, so tests are fast and deterministic | Real Nmap behaviour and real provider behaviour are not exercised |

**Limits today.** There are no frontend tests and no coverage measurement; the backend tests and the frontend lint, type-check and build run in GitHub Actions (`.github/workflows/ci.yml`). The scripts that produced the recorded browser and scan checks are not in the repository. The default suites replace `SUPABASE_URL`, `SUPABASE_ANON_KEY` and `SUPABASE_JWKS` with test values, so no default test can reach a real project.

## 17. A baseline migration that recreates the live schema

**Evidence.** `supabase/migrations/20261201000000_securescope_baseline_schema.sql`; `tests/db_rls/test_migrations.py`; `docs/DATABASE.md`.

**Recorded reason.** "Creates what the live project already has, so that a new Supabase project can be set up from this repository alone" (the migration's header). Before it, the two migration files assumed that `scans`, `jobs` and `projects` already existed, and the statements that created them were recorded only in `docs/RELEASE_READINESS.md`, Appendix A.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| An empty database gets the tables, indexes, policies and grants of the live schema from the repository alone | The column definitions are written twice: here and in the alignment migration |
| Every statement is guarded, so the file changes nothing on a database that already has the schema | The file is not in the live project's migration history, so `supabase db push` there would run it (a no-op) |
| The schema is pinned by a test against the tables in `docs/DATABASE.md` | The test runs on PostgreSQL with a stub for the `auth` helpers, not on Supabase |

**Limits today.** Applied and checked on PostgreSQL 16.2 on 2026-12-05. It has not been applied to a Supabase project.

## 18. Four test suites, by what they run against

**Evidence.** `pytest.ini`; `tests/unit`, `tests/api_authz`, `tests/db_rls`, `tests/hosted`; `requirements-dev.txt`.

**Recorded reason.** `tests/db_rls/conftest.py`: "Nothing is mocked: the policies are the ones the migrations created, and the checks are the ones the application sends." `tests/hosted/conftest.py`: "These run the real API against the real PostgREST and the real row level security policies, with two real users signed in through Supabase Auth."

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| The policies are enforced on a real PostgreSQL server, with no Supabase project and no credentials | The database suite needs a server: `pgserver` downloads about 11 MB and starts one for the run |
| The API's own checks are tested with two users on every data route | The API suite still runs against the stand-in, so it shows what the API does with the rows it is given, not what the database returns |
| The hosted suite is optional and skips with the reason printed | It has not been run, so the Supabase side is unproven |

**Limits today.** The `auth.uid()` and `auth.role()` the database suite uses are the test stub's, which read the claims the way Supabase's functions do. PostgREST itself is not exercised locally.

## 19. No service-role key in the backend

**Evidence.** `backend/app/supabase_client.py` (no `SUPABASE_SERVICE_KEY`, no `admin_create_user`); `.env.example`; `docs/SECURITY.md`, "Service-role key".

**Recorded reason.** `admin_create_user` "was the only code that read `SUPABASE_SERVICE_KEY`, and no route, test or script called it". It was removed on 2026-12-05 with the three module constants it used.

**Trade-offs.**

| Gives | Costs |
| --- | --- |
| The backend holds no key that bypasses row level security, so a leak of its environment cannot expose every user's rows | An administrative action that needs to bypass the policies, such as reading a user's rows for support, has no path in this backend |
| One secret fewer to configure, rotate and document | A future admin feature has to add the key back, with its own review |

**Limits today.** The database's `service_role` still bypasses the policies for anything that connects with it directly, such as the Supabase dashboard and the migration tool.
