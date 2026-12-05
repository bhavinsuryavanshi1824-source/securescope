# SecureScope AI

SecureScope AI is an educational network assessment dashboard. It discovers open TCP ports with Nmap, applies a transparent rule-based risk triage to each one, explains the result in plain language, and exports CSV and PDF reports. An optional, consent-gated assistant (Leon) can answer questions about the user's own scans.

The application is a React and TypeScript single-page app, a FastAPI backend and a Supabase project (Auth plus PostgreSQL with row level security). It is built for learning and for authorised assessment of the machine it runs on. It is **not** a vulnerability scanner: it does not match CVEs, test for exploits or verify TLS configuration.

> **Project status (2026-12-05).** Release `1.6.0` is on `main`, tagged `v1.6.0`, and deployed to the hosted instance described under [Deployment overview](#deployment-overview). The hosted instance has not been exercised end to end: sign-in, a scan, a report download and two-user isolation against the live Supabase project have not been run. The frontend has no tests, and the backend tests and the frontend checks run in GitHub Actions on pull requests into `main` and on every push to `main`; see [Known limitations](#known-limitations) and [docs/TESTING.md](docs/TESTING.md).

## Contents

- [What it does](#what-it-does)
- [Architecture overview](#architecture-overview)
- [Technology stack](#technology-stack)
- [Authentication and authorization](#authentication-and-authorization)
- [Scan lifecycle](#scan-lifecycle)
- [Risk scoring](#risk-scoring)
- [Findings and remediation](#findings-and-remediation)
- [Reports](#reports)
- [Leon AI assistant and consent](#leon-ai-assistant-and-consent)
- [Repository layout](#repository-layout)
- [Local development](#local-development)
- [Environment variables](#environment-variables)
- [Testing](#testing)
- [Deployment overview](#deployment-overview)
- [Known limitations](#known-limitations)
- [Future improvements](#future-improvements)
- [Documentation](#documentation)
- [Screenshots](#screenshots)
- [Development note](#development-note)
- [Disclaimer](#disclaimer)

## What it does

| Feature | Behaviour | Limit |
| --- | --- | --- |
| Sign-in | Email and password through Supabase Auth, with session persistence, token refresh and password reset by email. A Google sign-in button is shown when the provider is enabled. | Apple sign-in is implemented but hidden: the provider is disabled and the flow is untested. |
| Projects | Create, rename and delete projects; scans can be attached to one. | Names are limited to 120 characters; there is no uniqueness rule. |
| Demo assessment | Queues a job that stores two sample findings (HTTP on port 80, HTTPS on port 443). | Sample data, not a detection. |
| Local scan | Queues a job that runs Nmap against `127.0.0.1` or `::1`. | Loopback only. A hosted backend scans its own container, not the visitor's network. |
| Jobs | Every assessment runs as a background job with the states `queued`, `running`, `completed`, `failed`. The Jobs page polls every 3 seconds while a job is active and every 10 seconds otherwise. | Jobs run inside the API process and are lost on restart. |
| Findings | Each open port becomes a finding with a risk level, a score, the rules that matched, an explanation, remediation guidance and a priority. | The explanation is fixed text chosen by port and service name. |
| Reports | CSV and PDF downloads for any scan the caller owns. | Generated in memory on request; not stored. |
| Dashboard | Totals, a severity breakdown, an activity chart and a risk index computed in the browser from the stored findings. | The risk index is the average rule score as a percentage of the maximum; it is not a standard metric. |
| Settings | Account details, password change, sign-out of other sessions, the two Leon sharing switches, and application information. | No multi-factor authentication. |
| Leon AI | Optional chat assistant that can use a bounded summary of the user's own data. | Off until a provider is configured and the user has consented. No live provider call has been verified. |

## Architecture overview

```mermaid
flowchart LR
    Browser["Browser<br/>React + TypeScript SPA"] -->|"HTTPS, same origin"| Edge["Vercel<br/>static build and rewrites"]
    Edge -->|"/api, /scans, /jobs, /health"| API["FastAPI<br/>one Uvicorn process"]
    Browser -->|"sign-in, token refresh"| Auth["Supabase Auth"]
    API -->|"signing keys"| Auth
    API -->|"PostgREST with the caller's JWT"| DB[("PostgreSQL<br/>scans, jobs, projects<br/>row level security")]
    API --> Worker["In-process scan worker"]
    Worker --> Nmap["nmap -sT --top-ports 100"]
    Worker -->|"insert scan, update job"| DB
    API -->|"only after consent"| Provider["OpenAI-compatible provider<br/>Groq or local Ollama"]
```

The browser talks to one origin. Vercel serves the static build and forwards `/api`, `/scans`, `/jobs` and `/health` to the API, so no cross-origin request is made in production. The API verifies the caller's Supabase access token, then forwards that same token to PostgREST so that row level security applies to every read and write. Details, request flows and the trust boundaries are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technology stack

| Layer | Technology | Notes |
| --- | --- | --- |
| Frontend | React 19, TypeScript, Vite 8 | No router library; workspace pages are selected by React state. |
| Backend | Python 3.11, FastAPI, Uvicorn | One process; scan jobs run in it. |
| Data access | `httpx` against Supabase PostgREST | The caller's JWT is forwarded; the service-role key is not used for user data. |
| Database | Supabase PostgreSQL 17 | Three tables: `scans`, `jobs`, `projects`. |
| Authentication | Supabase Auth (JWT) | Tokens verified against the project's published signing keys. |
| Token library | `PyJWT` | Explicit algorithm allow-list; a token is checked only against keys that match its algorithm; see [docs/SECURITY.md](docs/SECURITY.md). |
| Scanning | Nmap | `nmap -sT -T3 --top-ports 100 -oX -`, 90-second timeout. |
| Reports | Python `csv` module, ReportLab | Formula-prefix neutralisation in CSV; markup escaping in PDF. |
| AI provider | Any OpenAI-compatible `/chat/completions` endpoint | Groq (hosted) or Ollama (local). |
| Hosting | Vercel (frontend), Render (backend, Docker) | Configured in `frontend/vercel.json` and `Dockerfile`. |
| Tests | pytest, FastAPI `TestClient`, PostgreSQL | Unit, API authorization and database suites; no frontend test runner. |

## Authentication and authorization

**Authentication.** The browser signs in with the Supabase client, which keeps the session in `localStorage` and refreshes the access token before it expires. OAuth and password-reset links use the authorization code flow with PKCE, so no token appears in the address. The API accepts the access token in an `Authorization: Bearer` header and verifies its signature, issuer, audience and expiry against the JWK set published by the Supabase project. A token that fails verification is answered with `401`; signing keys that cannot be loaded are answered with `503`, so a server-side outage never looks like a rejected token.

**Authorization.** Two independent layers apply:

1. **Database.** Row level security is enabled on all three tables, with 18 policies read from the live database. Twelve of them restrict rows to `owner_id = auth.uid()`, where `auth.uid()` is the subject of the caller's token, so a signed-in user's request can pass only for rows they own. The other six are `*_admin` policies that test `auth.role() = 'admin'`; they are the database's implemented admin access path and are false for a token whose `role` claim is `authenticated` or `anon`. The anonymous role holds table privileges on all three tables, but no policy can be true for it: `auth.uid()` is null and `auth.role()` is `anon`, so it reads no rows and cannot insert. Row level security is not set to `FORCE`, so the table owner and the `service_role` role bypass it; the API connects as the caller's role. A request from one real account against another account's rows, through PostgREST or the API, has not been run.
2. **API.** For a normal user request, a route that reads a single row compares the row's `owner_id` with the token subject after fetching it, and the scan, project and job list endpoints filter the returned rows the same way. A request whose verified token carries the `admin` role follows the admin authorization path the code implements instead: the API's own owner comparison and list filter are skipped (`backend/app/routers/scans.py`, `findings.py`, `projects.py`, `backend/app/jobs.py`, `backend/app/main.py`). The role is read from the token's `role` claim, and Supabase Auth issues `authenticated` or `anon` there, so a token issued by Supabase Auth does not take that path. PostgreSQL row level security remains an additional database-level protection for the data stored there: the API sends the caller's token with every database request, so the policies decide which rows come back. No route accepts a user id from the client.

A row hidden by row level security is reported as `404`; a row the API's own check refuses is reported as `403`. The policy definitions and the API's checks are documented in [docs/DATABASE.md](docs/DATABASE.md) and [docs/SECURITY.md](docs/SECURITY.md).

## Scan lifecycle

1. The dashboard sends `POST /scans/demo` or `POST /scans/real`. A real scan's target is validated as an IP address and must be `127.0.0.1` or `::1`; anything else is refused with `403`.
2. The API checks the scan limits: 10 requests per user per 60 seconds, at most 2 queued or running scans per user, no identical scan while one is active, and at most 8 running scans in the process. A request over a limit is refused with `429` and creates no job.
3. A `jobs` row is inserted with the status `queued` and the request returns `202` with that row.
4. A FastAPI background task runs the job in the same process. It writes `running`, then either:
   - **demo:** uses the two sample findings;
   - **real:** runs Nmap, parses its XML output and keeps the open ports.
5. Each raw finding is scored by the risk engine and enriched with an explanation, remediation text and a priority.
6. The enriched findings and a severity summary are stored as one `scans` row, and the job is written as `completed` with the scan id. Any failure is recorded on the job as `failed` with a short reason.
7. The browser polls `GET /jobs/status/{job_id}` until the job finishes, then loads the scan.

A job that is still `queued` or `running` 15 minutes after it was created or started is treated as orphaned by a restart. The next read marks it `failed` with a fixed reason. The target is checked again inside the worker, so the loopback restriction does not depend on the route alone.

## Risk scoring

The risk engine is a transparent set of three rules. It is triage, not a vulnerability assessment.

| Rule | Condition | Score |
| --- | --- | --- |
| Sensitive service port | Port is 21, 23, 445 or 3389 | +2 |
| Unencrypted remote access | Service is `telnet` or `ftp` and not marked encrypted | +2 |
| Unencrypted web port | Port is 80 or 8080 and not marked encrypted | +1 |

| Total score | Risk level |
| --- | --- |
| 3 or more | `HIGH` |
| 2 | `MEDIUM` |
| 1 | `LOW` |
| 0 | `INFO` |

The maximum is 4, because the third rule's ports do not overlap with the first rule's. There is no `CRITICAL` level. Each finding stores the rules that matched, so a score can be traced to its reasons.

The `encrypted` flag is a heuristic: the scanner sets it when Nmap's service name is `https`, `ssh`, `imaps` or `pop3s`. It is not a TLS check and says nothing about certificates or protocol versions.

## Findings and remediation

After scoring, each finding receives fixed text selected by port and service name:

| Port or service | Explanation covers | Priority |
| --- | --- | --- |
| Telnet (23) | Unencrypted session by default | P1 for `HIGH` |
| FTP (21) | Credentials and files not protected by default | P1 for `HIGH` |
| SMB (445) | File sharing exposure to untrusted networks | P1 for `HIGH` |
| RDP (3389) | Remote access and password attacks | P1 for `HIGH` |
| HTTP (80) | Unencrypted web traffic, or an unverified encrypted service | P3 for `LOW` |
| HTTPS (443) | An open port alone does not show the service is secure | P4 for `INFO` |
| SSH (22) | Restrict and maintain an exposed administration service | P4 for `INFO` |
| Anything else | Port discovery alone does not establish a vulnerability | By risk level |

Priority is a workflow suggestion derived from the risk level (`HIGH` to `P1`, `MEDIUM` to `P2`, `LOW` to `P3`, `INFO` to `P4`). It is not a formal severity standard.

## Reports

- **CSV** contains the columns Target, Port, Service, Risk Level, Risk Score and Reasons. A text cell whose first meaningful character is `=`, `+`, `-` or `@` is prefixed with an apostrophe so that spreadsheet software shows it as text. Numbers are written unchanged.
- **PDF** contains the target, scan id and timestamps, a risk summary table, and one section per finding with the explanation and remediation, followed by a disclaimer. Values are escaped before they are placed in the document.
- The download filename is built from the scan id with every character outside `A-Z a-z 0-9 . _ -` replaced.
- Both formats are generated in memory when requested. A report is only produced after the same ownership check as a scan read.

## Leon AI assistant and consent

Leon is an optional chat assistant. It is off until the backend environment names a provider and a model; until then `GET /api/leon/status` reports `configured: false` and `POST /api/leon/chat` answers `503` without contacting anything.

The user controls two separate choices, both off by default:

| Choice | What it allows | Without it |
| --- | --- | --- |
| Send my chat messages and conversation history to the AI provider | The question and up to 12 earlier messages are sent to the provider. | `POST /api/leon/chat` answers `403`; nothing is sent, read or stored. |
| Share my SecureScope scan and project data with the AI provider | When a question refers to the user's data, a bounded summary is sent with it. | The question is sent without any SecureScope data and the answer says so. |

The summary is bounded by construction: at most 5 scans, the 20 highest-risk findings of the newest scan and 3 of each older scan, 8 jobs, 10 projects, each field shortened to 160 characters, and 6,000 characters in total by default. Rows are read with the caller's own token and filtered again by owner. The summary is wrapped in a delimiter that field values cannot forge, and the system prompt tells the model to treat it as data.

Other properties:

- **Provider.** One OpenAI-compatible endpoint, either Groq or a local Ollama server. There is no fallback provider.
- **No tools.** Leon cannot start scans, run commands or change data.
- **Screens.** Deterministic keyword patterns decline obvious offensive requests and requests to act on a system, before any provider call. The provider's answer is screened again and is only ever shown as text.
- **Storage.** Conversations (100 messages per user) and both consent flags are kept in the API process. A restart clears the conversation and turns both choices off again.
- **Verification.** The provider adapter, consent gates and context builder are covered by offline tests with a mocked HTTP transport. No request has been sent to Groq or Ollama from this project, and the consent flow has not been exercised against a live provider.

## Repository layout

```text
securescope/
├── backend/
│   ├── app/
│   │   ├── main.py               FastAPI app, health and report routes
│   │   ├── auth.py               get_current_user dependency
│   │   ├── token_verification.py JWK set, signature and claim checks
│   │   ├── supabase_client.py    PostgREST client and error mapping
│   │   ├── jobs.py               job routes, scan worker, stale-job handling
│   │   ├── scan_limits.py        rate and concurrency limits
│   │   ├── errors.py             sanitised error responses
│   │   ├── leon/                 consent, context, safety, provider, store
│   │   └── routers/              scans, findings, projects
│   ├── scanner/                  Nmap wrapper and target validation
│   ├── risk_engine/              scoring rules, explanations, remediation
│   └── reports/                  CSV and PDF generators
├── frontend/                     React application (Vite), Vercel config
├── supabase/migrations/          baseline, alignment and RLS migrations
├── tests/                        pytest suites: unit, api_authz, db_rls, hosted
├── pytest.ini                    test paths and markers
├── requirements-dev.txt          test-only Python dependencies
├── scripts/                      live end-to-end script and tooling scripts
├── docs/                         documentation (see docs/README.md)
├── Dockerfile                    backend image for Render
├── requirements.txt              direct Python dependencies
├── SECURITY.md                   vulnerability disclosure policy
└── SECURESCOPE_SECURITY_AUDIT.md security audit of 2026-12-05
```

One part of the tree is not part of the running application and is kept for now: the agent-workflow directories `.agent/`, `.agents/`, `.gsd/`, `.gemini/`, `adapters/` with the root files `GSD-STYLE.md`, `PROJECT_RULES.md` and `model_capabilities.yaml`, and the agent tooling scripts in `scripts/`. The legacy SQLite modules were removed on 2026-12-05.

## Local development

### Prerequisites

- Python 3.11 or newer (the pinned dependencies require it).
- Node.js 22.13 or 24 and npm.
- Nmap on the `PATH`, with its data files, if you want real scans. Check with `nmap --version`.
- A Supabase project.

### 1. Clone

```bash
git clone https://github.com/bhavinsuryavanshi1824-source/securescope.git
cd securescope
```

### 2. Create the database

`supabase/migrations/` holds three files. Run them in filename order on a new project, with `supabase db push` or by running each file in the Supabase SQL editor:

1. `20261201000000_securescope_baseline_schema.sql` creates the `scans`, `jobs` and `projects` tables, their indexes, row level security, the 18 policies and the table privileges.
2. `20261203000000_securescope_app_schema.sql` aligns a database that already has the tables with the application.
3. `20261203000100_securescope_rls_policies.sql` adds the owner policies that are missing.

On an empty database the first file builds the whole schema and the other two add nothing. Every statement is guarded, so running the files again changes nothing.

This was checked on 2026-12-05 on an isolated PostgreSQL 16.2 server by `tests/db_rls/test_migrations.py`, which compares the result with the schema read from the live project (columns, keys, indexes, row level security flags and 18 policies). It has not been run on a Supabase project. The live project was created earlier from the statements recorded in [docs/RELEASE_READINESS.md, Appendix A](docs/RELEASE_READINESS.md#appendix-a--baseline-migrations). See [docs/DATABASE.md](docs/DATABASE.md) for the full schema and the caveats.

### 3. Configure Supabase Auth

In **Supabase Dashboard → Authentication → URL Configuration**:

- **Site URL:** `http://localhost:5173` for development.
- **Redirect URLs:** add `http://localhost:5173/**`, which covers `/oauth/callback` and `/reset-confirm`.

The project must sign access tokens with an asymmetric signing key (ES256 or RS256). A project on the legacy shared secret publishes no key at the JWK endpoint, and every API request is then answered with `503`.

### 4. Configure the backend

Copy `.env.example` to `.env` in the project root and fill in the two required values. The file lists every optional variable with a comment. Never commit `.env`.

### 5. Configure the frontend

Copy `frontend/.env.example` to `frontend/.env` and set the same project URL and anon key. Without them the application shows a setup message instead of a blank page.

### 6. Start the backend

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.app.main:app --reload
```

On Windows use `.venv\Scripts\python.exe`. The interactive API documentation is served at `http://127.0.0.1:8000/docs`.

### 7. Start the frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, create an account and sign in. The dev server forwards `/api`, `/scans`, `/jobs` and `/health` to `http://127.0.0.1:8000`; set `VITE_DEV_API_TARGET` to use another backend address.

### Optional: Google sign-in

Enable the Google provider in Supabase with a Google OAuth client, and allow `<origin>/oauth/callback` in the redirect URLs. The steps for both consoles are in [docs/DEPLOYMENT.md, section 6](docs/DEPLOYMENT.md#6-google-oauth-production-configuration).

### Optional: Leon with a local model

Install Ollama, pull a model, set `LEON_PROVIDER=ollama` in `.env` and restart the API. The backend must run on the same computer as Ollama. The full procedure is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#ollama-on-windows-with-the-backend-on-the-same-pc).

## Environment variables

Names only. The purpose, defaults and allowed ranges of every variable are in [docs/DEPLOYMENT.md, section 2](docs/DEPLOYMENT.md#2-environment-variables).

| Where | Required | Optional |
| --- | --- | --- |
| Backend (`.env` or the host's secret store) | `SUPABASE_URL`, `SUPABASE_ANON_KEY` | `SUPABASE_JWKS`, `LEON_PROVIDER`, `LEON_API_BASE_URL`, `LEON_MODEL`, `LEON_API_KEY`, `LEON_PROVIDER_LABEL`, `LEON_EXTERNAL`, `LEON_TIMEOUT_SECONDS`, `LEON_MAX_OUTPUT_TOKENS`, `LEON_MAX_MESSAGE_CHARS`, `LEON_MAX_REQUEST_BYTES`, `LEON_MAX_CONTEXT_CHARS`, `LEON_MAX_HISTORY_MESSAGES`, `LEON_RATE_LIMIT_PER_MINUTE` |
| Frontend build (`frontend/.env`) | `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | `VITE_API_BASE_URL`, `VITE_DEV_API_TARGET` |
| End-to-end script | `E2E_USER1_EMAIL`, `E2E_USER1_PASSWORD`, `E2E_USER2_EMAIL`, `E2E_USER2_PASSWORD` | `API_URL`, `E2E_JOB_TIMEOUT`, `E2E_SEND_RESET_EMAIL`, `E2E_RESET_REDIRECT` |

Only the publishable anon key belongs in the frontend. `LEON_API_KEY` is server-side only. The backend does not use a service-role key.

## Testing

```bash
# Backend, from the repository root
.venv/bin/python -m pip install -r requirements-dev.txt   # requirements.txt plus pytest and the database tests' driver and server
.venv/bin/python -m pytest -q

# Frontend, from the frontend directory
npm run lint
npm run typecheck
npm run build
npm run check:app-info
```

The backend tests are in four suites:

| Suite | What it runs against | What it covers |
| --- | --- | --- |
| `tests/unit` | An in-memory stand-in for the Supabase REST API, a test signing key, a mocked Nmap and a mocked AI provider | Token verification, the data client, projects, scans, findings, jobs, scan limits, reports and Leon |
| `tests/api_authz` | The same stand-in, with two signed-in users | Which user may reach which project, scan, finding, report and job through the API; requests without a valid token |
| `tests/db_rls` | A real PostgreSQL server, with `supabase/migrations` applied | The schema the migrations build, and the row level security policies with two users, the anonymous role and an admin claim |
| `tests/hosted` | A disposable Supabase project, when one is configured | The same two-user flows through Supabase Auth, PostgREST and the real policies |

The database suite needs `requirements-dev.txt`; it starts its own temporary PostgreSQL server unless `SECURESCOPE_TEST_DATABASE_URL` points at one. The hosted suite is skipped unless its variables are set. No default test can reach a real Supabase project.

The same commands run in GitHub Actions (`.github/workflows/ci.yml`) on every pull request into `main` and every push to `main`.

Three things are not covered:

- **No frontend tests.** There is no test runner or test file in `frontend/`.
- **No run against Supabase itself.** The hosted suite has not been run, because no disposable project was configured. The end-to-end script `scripts/supabase_e2e_test.py` also tests two users against a live project, and needs two existing accounts.
- **No coverage measurement.**

The last recorded results and their date are in [docs/TESTING.md](docs/TESTING.md).

## Deployment overview

| Component | Host | Configuration |
| --- | --- | --- |
| Frontend | Vercel | `frontend/vercel.json` rewrites `/api`, `/scans`, `/jobs` and `/health` to the API and falls back to `index.html` for the two deep links. |
| Backend | Render (Docker) | `Dockerfile` installs Nmap, runs one Uvicorn process as a non-root user and listens on `PORT`. |
| Database and Auth | Supabase | URL configuration, signing keys and the SQL files above. |

The backend must run as a single process: a scan job is executed by the process that received the request, and the scan limits are counted per process. The API's CORS list contains four localhost origins only, which is why the frontend and the API are served from one origin in production.

A hosted instance is configured at `https://securescope-delta.vercel.app` (frontend) with the API at `https://securescope-api-et4p.onrender.com`. On 2026-12-05 the frontend answered with the sign-in page, the Vercel production deployment was built from `main` at `358cd76`, and the API answered on `/` and `/health` with an OpenAPI document equal to the one this release builds. Which commit the API runs, its environment values and its installed package versions were not inspected, and no signed-in request has been made against the hosted instance. The step-by-step guide is [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Known limitations

- **Loopback-only scanning.** Real scans accept `127.0.0.1` and `::1` only. A backend hosted on Render scans its own container and cannot reach a visitor's private network.
- **Port discovery, not vulnerability detection.** The scanner reports open ports from the top 100 TCP ports, with no service or version detection. The risk engine applies three rules; there is no CVE matching and no exploit testing.
- **The encrypted flag is a heuristic** based on the service name, not a TLS assessment.
- **In-process state.** Jobs, scan limits, Leon conversations and Leon consent live in the API process. A restart loses running jobs and Leon state, and several instances would each count their own limits.
- **Leon is optional and unverified live.** It needs a configured provider and the user's consent. No request has been sent to Groq or Ollama from this project.
- **Row level security is tested on PostgreSQL, not on Supabase.** The policies are applied from `supabase/migrations` to an isolated PostgreSQL 16.2 server and exercised with two users by `tests/db_rls`. A request from one real account against another account's rows, through Supabase Auth and PostgREST, has not been run.
- **No frontend tests and no coverage data.** Lint, type-check and build run in GitHub Actions; they are not tests.
- **Rate limiting covers scan creation and Leon chat only.** Reads, report downloads and project writes are not limited by the API.
- **No Content-Security-Policy.** Session tokens are kept in `localStorage`.
- **Public API documentation.** `/docs`, `/redoc` and `/openapi.json` are served without authentication.
- **Unpinned transitive Python dependencies.** Direct dependencies are pinned in `requirements.txt`; the rest are resolved at install time.
- **Workspace pages are not addressable.** Navigation is React state, so there are no deep links to a page and the browser's Back button does not move between pages.

## Future improvements

Nothing here is scheduled. The full list, with the reason for each item, is in [docs/ROADMAP.md](docs/ROADMAP.md).

- **A durable job queue with a worker process.** Jobs and limits are kept in the API process, so the backend must run as one process and loses running jobs on restart.
- **A shared store for rate limits and Leon state**, so that more than one API instance counts the same numbers.
- **URL-based routing for the workspace pages**, so a page can be linked and the Back button moves between pages.
- **Frontend tests.** The continuous integration workflow runs lint, type-check and build, which do not test behaviour.
- **The security fixes listed in the audit** (dependency locking, a Content-Security-Policy, rate limits on every route).

## Documentation

| Document | Contents |
| --- | --- |
| [docs/README.md](docs/README.md) | Index of all documentation |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, request flows, job lifecycle, Leon integration |
| [docs/DATABASE.md](docs/DATABASE.md) | Tables, columns, relationships, row level security, migrations |
| [docs/SECURITY.md](docs/SECURITY.md) | Implemented protections, threat model, known security limitations |
| [docs/API.md](docs/API.md) | Every HTTP endpoint with parameters, bodies and status codes |
| [docs/TESTING.md](docs/TESTING.md) | Test organisation, commands, results and gaps |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Technical decisions, reasons, trade-offs |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Implemented, needs verification, planned |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Deployment guide and environment variables |
| [docs/RELEASE_READINESS.md](docs/RELEASE_READINESS.md) | Dated record of release candidate 1 (2026-12-04), with a note added after the release |
| [docs/BASELINE.md](docs/BASELINE.md) | Backend, frontend and database baselines recorded before the Phase 2 changes |
| [SECURESCOPE_SECURITY_AUDIT.md](SECURESCOPE_SECURITY_AUDIT.md) | Security audit of 2026-12-05 |
| [SECURITY.md](SECURITY.md) | How to report a vulnerability |

## Screenshots

No screenshots are stored in the repository yet. The images below should be captured from a running instance and added under `docs/screenshots/`. Nothing here is a placeholder image.

| File to add | What it should show |
| --- | --- |
| `docs/screenshots/login.png` | The sign-in page with email, password and the Google button |
| `docs/screenshots/dashboard.png` | The dashboard with totals, the severity chart and the risk index after a demo assessment |
| `docs/screenshots/jobs.png` | The Jobs page with one completed job |
| `docs/screenshots/findings.png` | A finding with its risk level, reasons, explanation and remediation |
| `docs/screenshots/reports.png` | The Reports page with the CSV and PDF download actions |
| `docs/screenshots/leon-consent.png` | The Leon page with both sharing switches and the provider description |

## Development note

AI-assisted tools were used during development. Every commit after the initial one carries a `Co-authored-by: arena-agent` trailer, and the repository contains agent-workflow directories. The design, implementation, testing and verification of the application remain the responsibility of the developer. The security audit in this repository lists what was verified and what was not.

## Disclaimer

This project is intended for educational and authorised security assessment purposes only. Only scan systems you own or have explicit permission to assess.
