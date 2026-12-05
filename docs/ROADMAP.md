# Roadmap

This roadmap describes where SecureScope AI stands and where it could go next. It has no dates: nothing below is scheduled, and the planned items are proposals that need approval before any work starts.

The status words match [docs/README.md](README.md#how-to-read-the-status-words): **implemented** means the code is in the repository; **needs verification** means the code exists but has not been exercised against a live service; **planned** means it is not in the repository.

## Contents

- [Implemented](#implemented)
- [Needs verification](#needs-verification)
- [Planned](#planned)
- [Not planned](#not-planned)

## Implemented

| Capability | Where | How it was checked |
| --- | --- | --- |
| Email and password sign-in, session persistence, token refresh, sign-out on a refused token | `frontend/src/AuthContext.tsx`, `supabase.ts` | Source review; recorded browser checks of 2026-12-04 used a local stand-in for Supabase |
| Google sign-in with PKCE and a callback page | `oauth.ts`, `AuthRoutes.tsx` | Source review; the same recorded browser checks |
| Password reset with a `/reset-confirm` page | `ForgotPassword.tsx`, `AuthRoutes.tsx` | Source review; the same recorded browser checks |
| Access-token verification against the project's JWK set, with key rotation | `backend/app/token_verification.py` | 25 offline tests |
| Projects: list, create, rename, delete | `routers/projects.py`, `ProjectsPage.tsx` | 17 offline tests |
| Demo assessment and loopback Nmap scan as background jobs | `jobs.py`, `scanner/scanner.py` | 14 and 9 offline tests; one recorded real scan of loopback on 2026-12-04 |
| Job lifecycle and stale-job handling | `jobs.py`, `JobsPage.tsx` | 19 offline tests |
| Scan limits | `scan_limits.py` | 17 offline tests |
| Rule-based risk scoring, explanations, remediation, priority | `risk_engine/` | 9 offline tests |
| Findings list and detail | `routers/findings.py` | 8 offline tests |
| CSV and PDF reports | `reports/`, `main.py` | 20 offline tests |
| Row level security on three tables with 18 policies | Supabase | Read from the live database on 2026-12-05 |
| Leon: consent gates, bounded data summary, keyword screens, provider adapter, conversation store | `backend/app/leon/`, `LeonPage.tsx` | 86 offline tests with a mocked provider |
| Settings: account details, password and session controls, privacy with the Leon data-sharing switches, application information | `SettingsPage.tsx` | Source review |
| Backend availability indicator | `lib/backendHealth.ts`, `components/BackendStatus.tsx` | Source review |
| Deployment configuration for Vercel and Render | `frontend/vercel.json`, `Dockerfile` | The frontend was reachable on 2026-12-05; the API was not |

## Needs verification

These items exist but have not been confirmed against a live service. Each one is a task, not a defect.

| Item | What is missing | How to verify |
| --- | --- | --- |
| Two-user isolation through Supabase | The API's checks were run with two users on 2026-12-05 (`tests/api_authz`), and the policies on an isolated PostgreSQL server (`tests/db_rls`). No request from one real account against another account's rows has been made through Supabase Auth and PostgREST | Run `pytest -m hosted` against a disposable project, or `scripts/supabase_e2e_test.py` with two existing accounts |
| Hosted row level security test | `tests/hosted` is written and skips with a clear reason, but it has not been run | Configure a disposable Supabase project with two users and run `pytest -m hosted` |
| Leon with a live provider | No request has been sent to Groq or Ollama | Configure a provider, consent, and ask a question; check the evidence label and the data sent |
| Sign-in against the live project | Real Supabase sign-in (email and Google) has not been run against the real project, and delivery of confirmation and password-reset emails is unproven (`docs/RELEASE_READINESS.md`, section 3) | Sign in on the production origin with email and with Google, reload, sign out; request a password reset and follow the emailed link |
| The hosted API | It did not answer from the documentation environment on 2026-12-05, so its availability, its deployed commit, its environment variables and its installed package versions are unknown | Inspect the Render service; compare the image with the branch |
| Transitive dependency versions | Three transitive packages have advisories in versions the image may contain (audit F-01) | Read the installed versions in the running image |
| Frontend behaviour in a browser | There is no automated browser test; the recorded checks used scripts that are not in the repository | Add browser tests, or re-run the checks and commit the scripts |
| Fresh database setup on Supabase | The three files in `supabase/migrations` were applied to an isolated PostgreSQL 16.2 server on 2026-12-05 and produced the documented schema. They have not been applied to a Supabase project | Apply `supabase/migrations` to a new project and compare the schema with `docs/DATABASE.md` |
| Apple sign-in | The code exists; the provider is disabled, the flow was not tested and the button is hidden | Enable the Apple provider in Supabase, set `APPLE_SIGN_IN_ENABLED` to `true` in `frontend/src/Login.tsx`, and test the flow |

## Planned

Nothing in this section is implemented.

### Repository and documentation

| Item | Why |
| --- | --- |
| Make the default branch hold the current application | The public repository shows an older version on `main` |
| Update `docs/DEPLOYMENT.md` and `docs/RELEASE_READINESS.md` | Both contain statements that were true before the first deployment |
| Add the verification scripts, or remove their results from the documents | Recorded results cannot be reproduced from the repository |
| Add a licence | The repository has none, so all rights are reserved by default |
| Add screenshots | The README describes images that do not exist yet |
| Align version identifiers | `VERSION`, the FastAPI metadata and `frontend/package.json` disagree |

### Testing and delivery

| Item | Why |
| --- | --- |
| Continuous integration for backend tests and frontend lint, type-check and build | No check runs on push |
| Frontend unit tests | The API client, the derived dashboard figures and the consent switches have no tests |
| Browser tests for sign-in, a scan and a report download | The main user journey has no automated check |
| Coverage measurement | No coverage figure exists, and none should be quoted until it does |
| Dependency and secret scanning | The audit found none enabled |

### Security

| Item | Why |
| --- | --- |
| Lock transitive Python dependencies and pin the base image | Two builds can resolve different packages (audit F-01) |
| Replace `python-jose` with a maintained library | The pinned version has an unpatched advisory (F-02) |
| Content-Security-Policy, HSTS and Permissions-Policy | Session tokens are in `localStorage` (F-07) |
| Rate limits for all authenticated routes, and a shared store for the limits | Only scan creation and Leon chat are limited, per process (F-08) |
| Disable the public API documentation in production | `/docs` and `/openapi.json` are public (F-11) |
| Sanitise every error response and store a fixed reason in `jobs.error` | Scan, finding and job routes relay database wording (F-12) |
| Validate identifiers as UUIDs | Filter values are built from path and query input (F-13) |
| Cap the size of findings, and add `CHECK` constraints | Report generation is unbounded (F-14, F-15) |
| Stronger account settings: password policy, CAPTCHA, re-authentication, session timeouts, notification emails | Recorded by the audit (F-03 to F-06, F-26, F-28) |
| Remove the unused dependencies and the legacy SQLite modules | The dead unverified decoding is removed (F-19); `pytest`, `passlib[bcrypt]` and `supabase` are installed in the production image, and the SQLite modules are unused (F-20, F-21) |

### Architecture

| Item | Why |
| --- | --- |
| A durable job queue with a worker process | Jobs and limits are lost on restart and require a single API process |
| A shared store for rate limits and Leon state | Several instances would each count their own |
| URL-based routing for workspace pages | Pages cannot be linked, and the Back button leaves the application |
| Request logging, metrics and alerting | Logging is Uvicorn's default; there is no request log, metric or alert |
| Service and version detection in the scanner | The scanner reports a port and a service name only |
| An authorised local scanning agent | A hosted backend cannot scan a private network; the agent would be a separate component with its own authentication and permission model |
| Leon: a daily cap, and clearing the conversation when consent is withdrawn | The limit is per minute, and messages stay in memory after consent is turned off |

### Product

| Item | Why |
| --- | --- |
| More risk rules and remediation guidance | Three rules cannot express the range of services a scan finds |
| AI-assisted report summaries | The report text is fixed per service |
| Richer demo data | The demo assessment has two sample findings |

## Not planned

- **Scanning arbitrary targets from the hosted API.** The loopback restriction is deliberate. Opening the scanner to other targets would turn the deployment into a scanning service for third parties, and every target would need its owner's permission.
- **A paid provider, a paid plan or a billing feature.**
- **An automatic fallback between AI providers.** A local model that fails is not answered by a hosted one.
- **Using the service-role key for user operations.**
- **Weakening or bypassing row level security or the API's ownership checks.**
