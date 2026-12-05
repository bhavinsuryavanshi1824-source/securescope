# Architecture

This document describes the system as implemented in release `1.6.0` on `main` (merge commit `358cd76`, 2026-12-05). It was written on the branch `arena/e57bb86c-securescope` and last revised at `3f84526`; the later commits up to `6b3d3fb` changed version metadata, the CI workflow and the timing of the first signing-key refresh, not the components described here. Every component named here exists in the repository; planned components are described only in [ROADMAP.md](ROADMAP.md).

## Contents

- [System diagram](#system-diagram)
- [Responsibilities](#responsibilities)
- [Request and response flow](#request-and-response-flow)
- [Supabase Auth and JWT verification](#supabase-auth-and-jwt-verification)
- [Database access and row level security](#database-access-and-row-level-security)
- [Scan execution](#scan-execution)
- [Background job lifecycle](#background-job-lifecycle)
- [Findings and reports](#findings-and-reports)
- [Leon integration](#leon-integration)
- [Frontend structure](#frontend-structure)
- [Deployment topology](#deployment-topology)
- [In-process state](#in-process-state)
- [Trust boundaries](#trust-boundaries)
- [File map](#file-map)

## System diagram

```mermaid
flowchart TB
    subgraph Client["Browser"]
        UI["React SPA<br/>workspace pages"]
        AuthCtx["AuthContext<br/>session and token replacement"]
        ApiClient["api.ts and leon.ts<br/>fetch, timeouts, error classes"]
        UI --> AuthCtx --> ApiClient
    end

    subgraph Edge["Vercel"]
        Static["Static build<br/>frontend/dist"]
        Rewrite["Rewrites<br/>/api /scans /jobs /health"]
    end

    subgraph Backend["Render container, one Uvicorn process"]
        Middleware["LeonBodyLimitMiddleware<br/>then CORS"]
        Dep["get_current_user<br/>JWT verification"]
        Routers["Routers<br/>scans, findings, projects, jobs, leon"]
        Worker["Background task<br/>run_scan_job"]
        Scanner["scanner<br/>run_nmap_scan"]
        Risk["risk_engine<br/>assess and explain"]
        Reports["reports<br/>CSV and PDF"]
        LeonSvc["leon.service<br/>consent, safety, context"]
        Store["In-memory state<br/>scan limits, Leon store"]
        Routers --> Worker --> Scanner
        Worker --> Risk
        Routers --> Reports
        Routers --> LeonSvc --> Store
        Routers --> Store
    end

    subgraph Supabase["Supabase"]
        Auth["Auth<br/>sign-in and JWK set"]
        Postgrest["PostgREST<br/>/rest/v1"]
        Postgres[("PostgreSQL 17<br/>scans, jobs, projects<br/>row level security")]
        Postgrest --> Postgres
    end

    Provider["OpenAI-compatible provider<br/>Groq or local Ollama"]

    ApiClient -->|"HTTPS"| Static
    ApiClient -->|"same origin"| Rewrite --> Middleware --> Dep --> Routers
    AuthCtx -->|"sign-in and refresh"| Auth
    Dep -->|"signing keys"| Auth
    Routers -->|"caller JWT and anon key"| Postgrest
    Worker -->|"insert scan, update job"| Postgrest
    LeonSvc -->|"only after consent"| Provider
```

## Responsibilities

### Frontend

| Module | Responsibility |
| --- | --- |
| `src/supabase.ts` | Creates the Supabase client with session persistence, automatic refresh, URL session detection and the PKCE flow. Exposes a check for whether the Google provider is enabled. |
| `src/AuthContext.tsx` | Holds the session, signs in and out, and supplies the API client with a way to replace a token the backend refused. Signs the user out when the backend still answers `401` after a replacement. |
| `src/AuthRoutes.tsx` | The two addressable pages, `/oauth/callback` and `/reset-confirm`. |
| `src/api.ts` | One `fetch` wrapper for every call: bearer token, 60-second timeout, error classification, report download. |
| `src/leon.ts` | Typed calls for the Leon routes and the mapping of Leon's `403` and `502` answers to specific errors. |
| `src/Workspace.tsx` | The signed-in application. Chooses the visible page by React state. |
| `src/pages/*` | Dashboard, Projects, Scans, Scan details, Findings, Jobs, Reports, Settings, Leon. |
| `src/lib/analytics.ts` | Figures derived from API rows: severity counts, score ceiling, risk index. |
| `src/lib/useBackendHealth.ts` | Checks `/health` when the app opens and again when the tab is focused or the page changes, and distinguishes a backend that is still waking from one that is unavailable. |

### Backend

| Module | Responsibility |
| --- | --- |
| `app/main.py` | Creates the FastAPI application, registers the routers and middleware, and serves `/`, `/health` and the two report routes. |
| `app/auth.py` | The `get_current_user` dependency. Verifies the bearer token and returns the user id, role, email and the token itself. |
| `app/token_verification.py` | Fetches and caches the project's JWK set; verifies signature, issuer, audience and expiry; handles key rotation. |
| `app/supabase_client.py` | Builds PostgREST requests with the caller's token, maps errors, and exposes one function per query. |
| `app/routers/scans.py` | Scan CRUD, target validation, project ownership, job creation. |
| `app/routers/findings.py` | Reads the findings stored on a scan. |
| `app/routers/projects.py` | Project CRUD with sanitised errors. |
| `app/jobs.py` | Job routes, the scan worker, stale-job handling. |
| `app/scan_limits.py` | Per-user request rate, per-user active scans, process-wide slots. |
| `app/errors.py` | Converts a failed Supabase call into a response whose text does not leak the database's wording. |
| `app/leon/*` | Configuration, consent and conversation store, rate limit, keyword screens, context builder, provider adapter, routes, body-size middleware. |
| `scanner/scanner.py` | Target validation and the Nmap subprocess. |
| `risk_engine/*` | Scoring rules and the explanation, remediation and priority text. |
| `reports/*` | CSV and PDF generation. |

### Supabase

- **Auth** issues and refreshes tokens and publishes the signing keys.
- **PostgREST** executes the API's queries as the caller's PostgreSQL role (`anon` or `authenticated`), so row level security applies.
- **PostgreSQL** stores `scans`, `jobs` and `projects` in the `public` schema and the users in `auth.users`.

## Request and response flow

Every request except `GET /` and `GET /health` follows the same path.

```mermaid
sequenceDiagram
    participant B as Browser
    participant E as Vercel rewrite
    participant A as FastAPI
    participant V as token_verification
    participant P as PostgREST
    participant D as PostgreSQL

    B->>E: GET /scans/{id} with Bearer token
    E->>A: forwarded request
    A->>V: verify_access_token(token)
    V->>V: use cached JWK set, or fetch it from Supabase Auth
    V-->>A: claims (sub, role, email)
    A->>P: GET /rest/v1/scans?id=eq.{id}&limit=1 with the caller JWT
    P->>D: SELECT with row level security (owner_id = auth.uid())
    D-->>P: zero or one row
    P-->>A: rows
    alt row not visible to this user
        A-->>B: 404 Scan not found
    else row visible but owner_id differs from sub
        A-->>B: 403 Forbidden
    else row belongs to the caller
        A-->>B: 200 scan row
    end
```

Response conventions:

- Success bodies are JSON, except the two report routes.
- Errors use FastAPI's `{"detail": "..."}` shape. Validation failures use `422` with a list of field errors.
- Collection routes answer with and without a trailing slash; neither spelling is redirected.
- The API sets no cookies, so there is no CSRF surface; authentication is the bearer token alone.

## Supabase Auth and JWT verification

**Sign-in.** The browser calls Supabase Auth directly. Email and password sign-in uses `signInWithPassword`. Google sign-in uses `signInWithOAuth` with a redirect to `<origin>/oauth/callback`; the client first reads the project's public settings so that a disabled provider produces a message instead of a raw error. Password reset sends an email that returns to `<origin>/reset-confirm`. The client is configured with `flowType: "pkce"`, so the address never carries a token.

**Session.** The Supabase client stores the session in `localStorage` and refreshes the access token before it expires. `AuthContext` subscribes to auth state changes and exposes the current access token to the pages.

**Refused tokens.** When the API answers `401`, `api.ts` asks `AuthContext` for a replacement token once: the current token is used if it already differs from the refused one, otherwise Supabase is asked to refresh the session. The request is repeated with the new token. A second `401` dispatches an event that signs the user out.

**Verification.** `backend/app/token_verification.py` is the only place tokens are verified, and both the auth dependency and the data client use it.

| Check | Implementation |
| --- | --- |
| Signature | `PyJWT` with the project's JWK set. |
| Algorithm | The allowed algorithms are derived from the key types present in the JWK set (`EC` to ES256/384/512, `RSA` to RS256/384/512, `oct` to HS256/384/512), narrowed to ES256, RS256 and HS256. A token whose algorithm does not match its key type is refused. |
| Issuer | Must be `{SUPABASE_URL}/auth/v1`. |
| Audience | Must be `authenticated` or the configured anon key. |
| Expiry | Required; `nbf` is checked when present. |
| Subject | A token without `sub` is refused. |

Key handling:

- The JWK set is cached for one hour.
- A token naming a key that is not cached triggers one more fetch, at most once per minute, to cover a key rotation. Unknown key ids from clients therefore cannot make the server hammer Supabase.
- A single lock ensures that only one request fetches the key set at a time.
- If the key set cannot be loaded, or contains no supported key, the API answers `503 Authentication is temporarily unavailable.` rather than `401`.

The `role` claim is read from the token and defaults to `analyst`. Routes treat the value `admin` as a bypass of their own ownership check. Supabase issues `authenticated` or `anon` in that claim, so no ordinary token reaches the admin branch, and the database's admin policies do not apply either (see [DATABASE.md](DATABASE.md)).

## Database access and row level security

`backend/app/supabase_client.py` is a thin PostgREST client.

| Aspect | Behaviour |
| --- | --- |
| URL | `{SUPABASE_URL}/rest/v1{path}` |
| Headers | `Authorization: Bearer <caller token>`, `apikey: <anon key>`, `Content-Type: application/json` |
| Writes | Add `Prefer: return=representation` so the affected rows come back |
| Client | A new `httpx.Client` per call, with the library's default timeout of 5 seconds |
| Ordering | `created_at.desc,id.desc` for scans and jobs; `name.asc` for projects |
| Limit | 100 rows by default; the scan list route accepts 1 to 500 |
| Owner on insert | `owner_id` is set from the verified token's `sub` |
| Owner on update | `owner_id` is removed from every update payload |
| Errors | Statuses 400, 401, 403, 404, 409 and 422 are relayed; anything else becomes `502`. Only PostgREST's `message` and `code` are kept; `details` and `hint` are dropped because they can contain row values |
| Redirects | A 3xx is not followed and is treated as a failure |

Row level security is the first authorization layer. The API's own checks are the second:

- **Single rows.** `select_scan`, `select_project` and `select_job` fetch the row through PostgREST; the route then compares `owner_id` with the token subject.
- **Lists.** The routes filter the returned rows by `owner_id` in Python.
- **Project references.** A `project_id` supplied with a scan is resolved through an ownership check before the scan or job is attached.
- **Reports.** `find_saved_scan` applies the same check before a report is generated.
- **Leon.** The context builder keeps only rows whose `owner_id` equals the caller's id.

Several tests repeat a workflow with the stand-in's row level security switched off (jobs, scans, findings, scan limits and Leon), so that the API's own checks are shown to refuse another user's rows on their own.

## Scan execution

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI route
    participant L as scan_limits
    participant D as PostgreSQL
    participant W as Background task
    participant N as Nmap

    B->>A: POST /scans/real with target 127.0.0.1
    A->>A: parse IP, require loopback
    A->>L: check_rate_limit(user)
    A->>L: reserve_slot()
    A->>D: read the caller's queued and running jobs
    A->>D: insert job with status queued
    A-->>B: 202 with the job row
    A->>W: schedule run_scan_job
    W->>D: update job to running, set started_at
    W->>W: validate the target again
    W->>N: nmap -sT -T3 --top-ports 100 -oX - 127.0.0.1
    N-->>W: XML output
    W->>W: keep open ports, assess and explain each
    W->>D: insert scan with findings, summary and project_id
    W->>D: update job to completed, set scan_id
    B->>A: GET /jobs/status/{job_id} every 2 seconds
    A-->>B: status completed and scan_id
```

| Step | Code | Detail |
| --- | --- | --- |
| Target validation | `routers/scans.py`, `scanner/scanner.py` | The value must parse as an IPv4 or IPv6 address. Anything other than `127.0.0.1` or `::1` is refused with `403`. |
| Limits | `scan_limits.py`, `jobs.enqueue_scan` | Rate check, then a process-wide slot, then the per-user rules read from the `jobs` table. A refusal creates no job. |
| Job creation | `supabase_client.insert_job` | One row with `scan_type`, `target`, `project_id` and `status`. |
| Worker | `jobs.run_scan_job` | Runs as a FastAPI background task in the request's process. The caller's token is held in memory for its duration. |
| Demo findings | `jobs.DEMO_FINDINGS` | Port 80 `http` unencrypted and port 443 `https` encrypted. |
| Nmap | `scanner.run_nmap_scan` | Argument list without a shell, 90-second timeout, XML written to standard output. Only ports whose state is `open` are kept. The `encrypted` flag is true when the service name is `https`, `ssh`, `imaps` or `pop3s`. |
| Assessment | `risk_engine.engine.assess_finding`, `explanations.explain_finding` | Three scoring rules, then fixed explanation, remediation and priority text. |
| Storage | `supabase_client.insert_scan` | `target`, `findings`, `summary` and `project_id` in one row. |
| Completion | `supabase_client.update_job` | `completed` with `scan_id`, or `failed` with a reason of at most 500 characters. The process-wide slot is released in every case. |

## Background job lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued: POST /scans/demo or POST /scans/real
    queued --> running: worker starts and writes started_at
    running --> completed: scan row stored and scan_id written
    queued --> failed: worker error
    running --> failed: worker error
    queued --> failed: 15 minutes without progress, marked on the next read
    running --> failed: 15 minutes without progress, marked on the next read
    completed --> [*]
    failed --> [*]
```

- Only the worker advances a job. The one other transition is the stale check.
- **Stale jobs.** A `running` job whose `started_at` (or `created_at`) is more than 15 minutes old, or a `queued` job whose `created_at` is more than 15 minutes old, is written as `failed` when it is next listed or when its owner starts a scan. A scan takes at most 90 seconds, so the check cannot fail a scan that is still working. A job without a usable timestamp is left alone.
- **No queue.** There is no external queue and no worker process. A restart loses the running job; the stale check reconciles the row afterwards.
- **Polling.** The dashboard polls the job status every 2 seconds while a job is active. The Jobs page reloads its list every 3 seconds while any job is active, every 10 seconds otherwise, and when the tab becomes visible. Supabase Realtime is not used.

## Findings and reports

Findings are not a table. They are a JSON array stored in `scans.findings`, and each element is one open port with the fields added by the scanner, the risk engine and the explanation module: `port`, `service`, `encrypted`, `risk_level`, `risk_score`, `reasons`, `explanation`, `remediation`, `priority`. `scans.summary` holds the counts `total_findings`, `high`, `medium`, `low` and `info`.

The findings routes read that array and address an element by its zero-based index.

Reports are produced on request and are not stored:

| Format | Generator | Safety |
| --- | --- | --- |
| CSV | `reports/report_generator.py` | A text cell whose first meaningful character is `=`, `+`, `-` or `@` is prefixed with an apostrophe. Numbers are unchanged. |
| PDF | `reports/pdf_generator.py` | Every value is escaped for `&`, `<` and `>` before it is placed in a paragraph. |

Both routes first call `find_saved_scan`, so the ownership rules of a scan read apply. The download filename is `securescope-report-<scan id>.<ext>`, with every character outside letters, digits, dot, underscore and hyphen replaced. A generation failure is logged with the traceback and answered with a fixed `500` message.

## Leon integration

```mermaid
sequenceDiagram
    participant B as Browser
    participant R as Leon router
    participant S as Leon store
    participant C as Context builder
    participant D as PostgreSQL
    participant P as Provider

    B->>R: GET /api/leon/status
    R-->>B: configured, provider label, model, consent, limits
    B->>R: PUT /api/leon/consent/chat with consent true
    R->>S: set_consent(user, chat, true)
    R-->>B: both flags as stored
    B->>R: POST /api/leon/chat with one message
    R->>S: read chat consent
    alt chat consent is off
        R-->>B: 403, nothing sent, read or stored
    else chat consent is on
        R->>R: rate limit, clean the message, keyword screen
        alt screened
            R-->>B: 200 with a canned answer and evidence refusal or scope
        else passes
            opt question mentions the user's data and data consent is on
                R->>C: build_context(user, token, message)
                C->>D: read scans, jobs and projects with the caller JWT
                C-->>R: bounded summary
            end
            R->>P: POST /chat/completions with system prompt, history and question
            P-->>R: answer text
            R->>R: screen the answer
            R->>S: store the question and the answer
            R-->>B: 200 with the reply and an evidence label
        end
    end
```

| Concern | Implementation |
| --- | --- |
| Configuration | `leon/config.py` reads `LEON_*` variables on every request. Leon is off until a base URL and a model are present. `LEON_PROVIDER` selects `ollama`, `groq` or `auto`. |
| Consent | `leon/store.py` keeps two independent flags per user id, both off by default. Only an explicit `PUT` for that purpose changes one. |
| Gate | The router checks chat consent before the rate limit; `service.reply` checks it again immediately before the provider call. Without it nothing is read, sent or stored. |
| Data decision | A regular expression decides whether the question refers to the user's data. If it does and data consent is on, a summary is built; otherwise the question is sent without data. |
| Context bounds | At most 5 scans, 20 findings of the newest scan and 3 of each older scan, 8 jobs, 10 projects, 160 characters per field, and `LEON_MAX_CONTEXT_CHARS` in total (6,000 by default). |
| Untrusted data | Control characters are removed, angle brackets are dropped so a value cannot close the data block, and the system prompt states that the block is data and not instructions. |
| Provider | `leon/providers.py` sends one request to `{base}/chat/completions` with `temperature` 0.2, `max_tokens` and `stream: false`. For Groq's two GPT-OSS models it adds `reasoning_format: hidden` and `reasoning_effort: low`. There is no fallback provider. |
| Screens | `leon/safety.py` holds keyword patterns that decline offensive requests and requests to act on a system, and two patterns that replace an answer that looks like attack material. The module states that these can be wrong in both directions. |
| Evidence label | Every answer carries one of `securescope`, `general`, `no_consent`, `unavailable`, `refusal` or `scope`, and the interface shows it. |
| Limits | 20 requests per user per minute, 4,000 characters per message, 16 KB per request body (enforced by middleware before the body is buffered), 12 history messages, a 30-second provider timeout. |
| Secrets | `LEON_API_KEY` is read from the environment, sent only to the provider, never returned by the status route and never logged. Provider error bodies are not logged or shown. |

## Frontend structure

- **No router.** `App.tsx` reads `window.location.pathname` once. Only `/`, `/oauth/callback` and `/reset-confirm` are real addresses; after those pages finish, the address is replaced with `/`. Inside the workspace, `Workspace.tsx` keeps the current page in React state, so pages have no URLs and the browser's Back button does not move between them.
- **Lazy workspace.** The workspace, its charts and its animation code are loaded on demand after sign-in, so the login page stays small.
- **One API client.** Every call goes through `apiRequest`. It adds the bearer token, applies a 60-second timeout (a scan-start request is never abandoned by the browser, because the job may already exist), maps failures to a fixed set of user-facing messages, and keeps the backend's own wording only for validation, not-found and rate-limit answers.
- **Backend health.** A hook checks `/health` once when the application opens, and again when the tab regains focus or the user moves to another page and the last answer has gone stale. It reports `checking`, `online`, `waking` or `unavailable`. A banner explains that a backend which is waking has not lost any data. The state says only that the API process answered; it says nothing about Supabase, the scanner or the risk engine.

## Deployment topology

| Piece | Where it runs | How it is reached |
| --- | --- | --- |
| Static frontend | Vercel | Public HTTPS. `frontend/vercel.json` adds `X-Content-Type-Options`, `X-Frame-Options` and `Referrer-Policy` to page responses and `Cache-Control: no-store` to proxied API paths. |
| API | Render, Docker image from `Dockerfile` | Public HTTPS at `https://securescope-api-et4p.onrender.com`. Vercel forwards `/api`, `/scans`, `/jobs` and `/health` to it. |
| Nmap | Inside the API container | Installed from the Debian package; the process runs as a non-root user. |
| Database and Auth | Supabase | The browser and the API both call it over HTTPS. |

The API's CORS list contains four localhost origins. A browser request from any other origin is refused, which is why the frontend and the API share one origin in production. `VITE_API_BASE_URL` can point the build at another origin, but that needs the origin added to `allow_origins` in `backend/app/main.py`.

## In-process state

| State | Location | Lost on restart | With several API instances |
| --- | --- | --- | --- |
| Scan request counter | `scan_limits._requests` | Yes | Each instance counts its own, so N instances accept up to N times the limit |
| Process-wide scan slots | `scan_limits._active_total` | Yes | Per instance |
| Active scans per user | `jobs` table | No | Shared through the database; two instances can accept the last free slot together |
| Leon conversations | `leon.store` | Yes | Not shared between instances |
| Leon consent | `leon.store` | Yes, and both choices return to off | Not shared |
| Leon request counter | `leon.limits` | Yes | Per instance |

This is why the deployment guide requires exactly one API process.

## Trust boundaries

| Boundary | What crosses it | Controls |
| --- | --- | --- |
| Browser to Vercel and the API | Access token, request bodies, report downloads | TLS; tokens are short-lived and refreshed; the API verifies every token |
| API to Supabase | The caller's token and the anon key; scan, job and project rows | TLS; row level security; the API's own ownership checks |
| API to Nmap | A loopback target | Target validated twice; argument list without a shell; timeout; non-root user |
| API to AI provider | The question, recent conversation and, with consent, a bounded data summary | Two consents; no call without chat consent; no token or email is sent; the provider's address and key are never shown |
| Database rows to the Leon prompt | Scan targets, project names, finding text, job states | Treated as untrusted: sanitised, shortened, delimited, and declared to be data in the system prompt |
| Public to the API | Unauthenticated requests | Only `/`, `/health` and the documentation routes are reachable without a token |

## File map

| Path | Purpose |
| --- | --- |
| `backend/app/main.py` | Application assembly, middleware, report routes |
| `backend/app/auth.py`, `token_verification.py` | Authentication |
| `backend/app/supabase_client.py`, `errors.py` | Data access and error mapping |
| `backend/app/routers/` | Scan, finding and project routes |
| `backend/app/jobs.py`, `scan_limits.py` | Jobs, worker, limits |
| `backend/app/leon/` | Leon: `config`, `store`, `limits`, `safety`, `context`, `providers`, `service`, `router`, `middleware` |
| `backend/scanner/scanner.py` | Nmap wrapper |
| `backend/risk_engine/` | `engine.py` (rules), `explanations.py` (text) |
| `backend/reports/` | `report_generator.py` (CSV), `pdf_generator.py` (PDF) |
| `frontend/src/` | React application |
| `frontend/vercel.json`, `vite.config.ts` | Production rewrites and headers; development proxy |
| `Dockerfile`, `.dockerignore` | Backend image |
| `supabase/migrations/` | Baseline, alignment and row level security SQL |
| `tests/` | pytest suites: `unit`, `api_authz`, `db_rls`, `hosted`; `postgrest_double.py` |
| `scripts/supabase_e2e_test.py` | Two-user check against a live project |
