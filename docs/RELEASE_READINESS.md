# Release readiness — SecureScope AI 1.6.0

**Release candidate 1 · audit date 2026-12-04 · branch `arena/e57bb86c-securescope` (HEAD `4eca8d5`)**

**Verdict.** The working tree is ready for an approved Git release checkpoint: every automated check passes, the Phase 7 hardening is in place and was reviewed again in this phase, the tree holds no secret and no whitespace error, and the commit and tag in section 12 are ready for your approval. It is not ready for production: no hosting configuration exists, the backend's CORS list and the Supabase URL configuration are development-only, Nmap cannot be installed on Render's native runtime, and the items in sections 6 and 7 that are marked open still apply.

This file records status, decisions and gaps. The step-by-step instructions for each platform stay in `docs/DEPLOYMENT.md` and are not repeated here. Nothing was staged, committed, pushed, tagged or deployed, and nothing in Supabase, Vercel or Render was changed; the only database access in this phase was read-only.

**Update, 2026-12-05.** The test files named in this record have moved: every `tests/test_*.py` named below is now under `tests/unit/`, except `tests/test_supabase_rls.py`, which has been removed and replaced by the suites described in `docs/TESTING.md`. The API metadata and `frontend/package.json` now hold the `VERSION` value `1.6.0` (section 12), and `.github/workflows/ci.yml` and `.github/dependabot.yml` have been added. The results in section 1 are the ones recorded on 2026-12-04 and are not restated.

**Update, 2026-12-05, after the release.** Release 1.6.0 was merged into `main` by pull request #1 (merge commit `358cd76`), tagged `v1.6.0`, and deployed: the frontend from `main` on Vercel, the API on Render. The statements in this file that describe the state before that — the uncommitted working tree, `main` at `4eca8d5`, the absent hosting configuration — are historical. The hosted instance was not exercised end to end, and the items marked open in sections 6 and 7 still apply unless [SECURITY.md](SECURITY.md) records them as addressed.

## Release checkpoint and production readiness

These are two different decisions, and this file answers them separately.

| | Release checkpoint (now) | Production release (later) |
| --- | --- | --- |
| What it is | A named, restorable snapshot of the reviewed working tree. | A version running on the production domain that real users can sign up for. |
| What it needs | Passing checks, findings fixed or recorded as open, no secrets, a clean diff, an approved commit and tag. | Everything on the left, plus the open blockers in section 6, the open findings in section 7 and the manual tests in section 9. |
| State today | Ready, on your approval (section 12). | Not ready. |
| What it does not prove | That the real Supabase project, the hosts, email delivery, monitoring or backups behave the same as the local stand-in. | — |

A checkpoint is a source-control milestone. It says nothing about hosting, domains, email delivery, monitoring or backups, and the automated tests run against an in-memory stand-in for Supabase (section 1). The items under "Unverified" (section 3) are exactly the things a checkpoint cannot settle.

## 1. Test status

| Check | Command | Result | Run |
| --- | --- | --- | --- |
| Frontend lint | `npm run lint --prefix frontend` | exit 0, no findings | 2026-12-04, this phase |
| Frontend build | `npm run build --prefix frontend` | exit 0 (`index` 248.58 kB, `Workspace` 252.76 kB, `AuroraLayer` 19.70 kB, CSS 43.51 kB) | 2026-12-04, this phase |
| Backend tests, workspace environment | `.venv/bin/python -m pytest -q` | 334 passed, 1 skipped, 1 xfailed, 1 warning | 2026-12-04, this phase |
| Backend tests, fresh Python 3.11 install | `python -m venv` then `pip install -r requirements.txt`, then `python -m pytest -q` | 334 passed, 1 skipped, 1 xfailed, 1 warning | 2026-12-04, this phase |
| Dependency pins | the same fresh install, compared with `importlib.metadata` | all eight direct dependencies at the pinned version | 2026-12-04, this phase |
| Whitespace and conflict markers | `git diff --check` | exit 0, no output | 2026-12-04, this phase |
| Browser checks | `oauth-check.mjs`, `functional-check.mjs`, `redesign-shots.mjs` | 44/44, 21/21, 11/11 | 2026-12-04, Phase 7, against a local stand-in for Supabase |
| Scan limits script | `limits_check.py` | 13/13 | 2026-12-04, Phase 7, local stand-in |
| Real Nmap scan | `real_scan_check.py` | all checks passed | 2026-12-04, Phase 4, nmap 6.49BETA1 static build, target 127.0.0.1, stand-in auth |

The single warning is a Starlette deprecation notice about `httpx` in the test client; it does not affect the application. The skipped test is an admin test in `tests/test_supabase_rls.py` that needs a service role key. The xfailed test is the real-Supabase isolation test in the same file, which needs a network connection to the project.

**What the 334 passing tests do and do not cover.** They run entirely offline: `tests/postgrest_double.py` answers the Supabase REST API from memory and the tokens are signed with a test key. None of them reaches the real project. The real database was checked separately, read-only, with SQL (sections 2 and 4).

Environment: Linux workspace, Python 3.11.2 (fastapi 0.165.1, uvicorn 0.55.0, httpx 0.28.1, python-jose 3.5.0, reportlab 5.1.3, supabase 2.34.1, pytest 9.2.0), Vite 8.3.4. On Windows the equivalent commands are `npm run lint --prefix frontend`, `npm run build --prefix frontend` and `.\.venv\Scripts\python.exe -m pytest -q`.

## 2. Confirmed working

Verified in this workspace against a local Supabase stand-in unless noted.

- Email and password sign-in, session persistence across reloads, token refresh, sign-out on a refused token.
- Google sign-in logic: provider pre-check, redirect to `/oauth/callback`, PKCE code exchange, error messages (44 browser checks).
- Password-reset request and the `/reset-confirm` page.
- Projects: list, create, rename, delete.
- Demo scan and real scan (loopback only) with the job lifecycle `queued → running → completed` or `failed`.
- Scan limits: 10 scan requests per minute per user, 2 active scans per user, no identical scan while one is active, 8 active scans per process. Every refusal is `429` with `Retry-After` and creates no job (17 tests, the limits script, and a threaded probe).
- Stale jobs: a `running` or `queued` job that has not moved for 15 minutes is marked `failed` with a fixed reason when it is read, and no longer blocks new scans.
- Findings list and detail, risk scores, explanations and remediation text.
- CSV and PDF report downloads under the filename the server chooses. CSV cells that a spreadsheet would run as a formula are written as text.
- Fixed error messages for the report and project endpoints, with the cause in the server log.
- Jobs page polling (3 s while a job is active, 10 s when idle) and stale-job handling.
- Layout at desktop and mobile widths; reduced-motion and reduced-transparency behaviour.
- The login page shows Google sign-in and no Apple button (Phase 7 screenshots).
- Row isolation on the **real** database, checked with read-only SQL and simulated user claims on 2026-12-04: a second user sees none of the first user's rows, update and delete affect 0 rows, and a forged insert is rejected.

## 3. Unverified

- The application signing in to the **real** Supabase project (email/password and Google) after the RLS policies were added. This sandbox has no outbound HTTPS to Supabase or Google; only the Supabase connector could reach the project.
- The new active-job query (`select_active_jobs`, behind the per-user scan limit) as a PostgREST request with a real user token. The request shape is covered by unit tests and the local stand-in, and a read-only SQL equivalent was run on the live database (section 4). The procedure for the real request is in section 9.
- Delivery of confirmation and password-reset emails. The project uses the built-in mailer (2 emails per hour) with no custom SMTP.
- Apple sign-in (section 8).
- Any hosted environment. Nothing has been deployed to Vercel or Render.
- The scan limits with more than one API instance. They are counted per instance (finding M5).
- Monitoring, alerting and backup restore. None exists and none has been tested (blocker B12).
- Nmap from a distribution package on a real host. The only scan run used a third-party static build with official data files.
- Supabase CLI workflows (`init`, `link`, `migration fetch`, `migration repair`). The CLI is not installed here.

## 4. Database and migration status

Facts read from the live project `ctpvhgjvflmtsilumasu` on 2026-12-04 with read-only queries.

| Item | Live database | `20261203000000_securescope_app_schema.sql` |
| --- | --- | --- |
| `scans.project_id` | uuid, nullable, FK to `projects(id) ON DELETE SET NULL` | added |
| `scans.summary` | jsonb, nullable | added |
| `jobs.project_id` | uuid, nullable, FK to `projects(id) ON DELETE SET NULL` | added |
| `jobs.scan_type` | text, NOT NULL, default `'demo'` | added |
| `jobs.target`, `error`, `started_at`, `finished_at` | present | added |
| `jobs.scan_id` | uuid, nullable, FK to `scans(id) ON DELETE SET NULL` | added |
| `scans_project_id_idx`, `scans_owner_id_idx`, `jobs_owner_id_idx`, `jobs_scan_id_idx`, `jobs_project_id_idx`, `projects_owner_id_idx` | all six present | created |
| RLS on `scans`, `jobs`, `projects` | enabled on all three | enabled by the RLS file |
| Owner policies | 18 in total; five carry the RLS file's names (`scans_owner_insert`, `jobs_owner_select`, `jobs_owner_insert`, `jobs_owner_update`, `jobs_owner_delete`) | the other seven owner rules already existed under older names |

**Conclusion.** The changes in both files are present in the live database. Running the six recorded baseline migrations and then the two files against an empty database reproduces the live schema exactly: the same columns, types, nullability, defaults, foreign keys, indexes, RLS flags and the same 18 policies. Two things look different from a literal reading of the files but are not missing changes:

- The three `created_at` columns are nullable. They were created by the baseline migrations and the files only add them when they are missing. No row has a null value (6 scans, 5 jobs, 0 projects).
- Seven owner policies keep their original names and the `public` role. The RLS file deliberately skips a command that already has an owner policy.

The discrepancy is therefore **bookkeeping only**: `supabase_migrations.schema_migrations` holds six rows (2026-11-26 and 2026-11-27) and none for the two 2026-12-03 files.

Two consequences:

1. `supabase db push` would try to apply the two files again. That is harmless, because every statement is guarded and nothing is dropped, but it should not be the normal path.
2. The repository cannot rebuild a database on its own. The six baseline migrations exist only in the remote history (Appendix A).

**Safest reconciliation.** Not executed; every remote write needs your approval.

1. Add `supabase/.temp/` to `.gitignore` before using the CLI, because that folder can hold connection details. `supabase/.env` is already covered by the `.env.*` rule.
2. `supabase init` creates `supabase/config.jsonc` and leaves the two migration files alone.
3. `supabase link ctpvhgjvflmtsilumasu`.
4. `supabase migration fetch` writes the six remote migrations into `supabase/migrations` (local only). Commit them.
5. `supabase migration repair --status applied 20261203000000 20261203000100` inserts the two history rows **without running any SQL**. Confirm the flag spelling with `supabase migration repair --help`.
6. `supabase migration list` or `supabase db push --dry-run` should then report nothing pending.

Do not use `supabase db pull` for step 4: against a hosted database it also inserts a row into the remote history table.

Without the CLI, step 5 is one `INSERT` per file into `supabase_migrations.schema_migrations` in the SQL Editor. The table's columns are `version`, `statements`, `name`, `created_by`, `idempotency_key`, `rollback`.

Leaving the history alone for the first release is also acceptable, because the live database is correct and re-applying the files is a no-op. In that case do not run `supabase db push` against a new project from this repository until step 4 has been done.

### Active-job query, checked read-only on 2026-12-04

`backend/app/supabase_client.py` (`select_active_jobs`) asks PostgREST for

```text
GET /rest/v1/jobs
    select=id,owner_id,scan_type,target,project_id,status,created_at,started_at
    status=in.(queued,running)
    order=created_at.desc,id.desc
    limit=100
```

with the caller's access token. The SQL equivalent was run on the live database through the Supabase connector, read-only:

```sql
SELECT id, owner_id, scan_type, target, project_id, status, created_at, started_at
FROM public.jobs
WHERE status IN ('queued', 'running')
ORDER BY created_at DESC, id DESC
LIMIT 100;
```

- It returned 0 rows, which is correct: all five jobs in the table are `completed`.
- Every column in the `select` list exists in `public.jobs`.
- `jobs.created_at` is `timestamp with time zone`, nullable, with default `now()`. A job created by the application therefore always has the timestamp the stale-job check reads. A row can only lack one if it was inserted with an explicit `NULL`.

This confirms the filter, the column list and the ordering against the real table. It does not exercise PostgREST or row level security, because the connector runs as a privileged role. The per-user behaviour is covered by the local stand-in with RLS modelled, and needs the real request from a machine that can reach the project (section 9).

## 5. Production architecture

Target: frontend on Vercel, backend on Render, database and auth on Supabase, Nmap on the backend host.

| Layer | Choice | Why it fits, and what it needs |
| --- | --- | --- |
| Frontend | Vercel, root directory `frontend`, Vite preset, build `npm run build`, output `dist` | A static single-page app with two deep links (`/oauth/callback`, `/reset-confirm`). Needs `frontend/vercel.json`. |
| API path | Same origin. Vercel rewrites `/api/*`, `/scans*` and `/jobs*` to the Render URL; `VITE_API_BASE_URL` stays unset | The backend's CORS list holds only localhost origins and has no environment override. Same-origin calls avoid CORS, so the backend needs no change. |
| Backend | Render Web Service, **Docker runtime**, one instance | Nmap is an OS package. Render's native runtimes do not include it and do not allow installing system packages; Render's guidance is to use Docker when OS-level packages are required. |
| Database and auth | Supabase project `ctpvhgjvflmtsilumasu` | Unchanged. |
| Nmap | Debian package `nmap` in the image | Installs the binary and its data files; the scanner finds it on `PATH`. The scan uses `-sT`, which needs no raw-socket privileges. |

`frontend/vercel.json` to create. The first matching rewrite wins, so the API paths come before the single-page fallback.

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "rewrites": [
    { "source": "/api/:path*", "destination": "https://<render-service>.onrender.com/api/:path*" },
    { "source": "/scans", "destination": "https://<render-service>.onrender.com/scans" },
    { "source": "/scans/:path*", "destination": "https://<render-service>.onrender.com/scans/:path*" },
    { "source": "/jobs", "destination": "https://<render-service>.onrender.com/jobs" },
    { "source": "/jobs/:path*", "destination": "https://<render-service>.onrender.com/jobs/:path*" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

The backend sends no cache headers. Add a response header `x-vercel-enable-rewrite-caching: 0` for the three API paths if you want to be certain that nothing is cached.

`Dockerfile` to create at the repository root:

```dockerfile
FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends nmap \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
```

Add a `.dockerignore` containing at least `.env`, `.venv`, `node_modules`, `frontend`, `scratch`, `docs`, `supabase` and `.git`. A `COPY . .` without it would bake a local `.env` into the image.

Render settings:

- Health check path `/health`. It answers 200 without touching the database, which is what Render's HTTP check expects.
- Start command is the image's `CMD`: one Uvicorn process, bound to `0.0.0.0` on `$PORT`. No `--reload`, no extra workers.
- One instance. Scan jobs run inside the web process, and the scan limits are counted per process, so this is the supported shape.
- A paid plan. Free instances spin down after 15 minutes without traffic, lose in-flight scans, and are documented by Render as unsuitable for production.
- Environment: `SUPABASE_URL` and `SUPABASE_ANON_KEY`. Leave `SUPABASE_JWKS`, `SUPABASE_SERVICE_KEY` and the `E2E_*` variables unset.

Vercel environment (build time): `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`. The anon key is public by design; no other secret belongs in a `VITE_` variable. Preview deployments get their own origin, which must be on the Supabase redirect list or sign-in there falls back to the Site URL.

Supabase production values (Dashboard → Authentication → URL Configuration):

- Site URL: `https://<production-domain>`.
- Redirect URLs: `https://<production-domain>/oauth/callback` and `https://<production-domain>/reset-confirm` as exact paths.
- Remove `http://localhost:5173/**` once local development stops, or keep it only while it is needed.
- A `redirectTo` that is not on the list is ignored and the Site URL is used, which breaks Google sign-in and password reset on the new domain.

Google Cloud: add `https://<production-domain>` to the OAuth client's Authorized JavaScript origins and keep the redirect URI `https://ctpvhgjvflmtsilumasu.supabase.co/auth/v1/callback`.

Background jobs: a deploy, restart or spin-down kills a running scan. It is shown as failed the next time the user opens the Jobs page after 15 minutes, with "The scan worker stopped before this job finished." A job that was queued but never started is failed the same way with "The scan was queued but never started."

Scan limits in production: the request counter (10 per minute per user) and the process-wide cap (8 active scans) live in the API process's memory; the per-user cap (2 active scans) is read from the `jobs` table. With one instance the limits are exact. With several instances each one counts its own (finding M5).

Real scans on a hosted backend only scan the backend container's own loopback interface. That is the intended safety limit, not a defect, and belongs in the release notes.

## 6. Deployment blockers

| # | Blocker | Needed action |
| --- | --- | --- |
| B1 | Nothing is committed or pushed. The branch has no upstream and `origin` has only `main` at `4eca8d5`. Vercel and Render deploy from Git. | Approve the release commit (section 12), push the branch, tag it. |
| B2 | No `frontend/vercel.json` | Create the file from section 5. |
| B3 | No `Dockerfile` and no `.dockerignore`; Nmap cannot be installed on Render's native runtime | Create both files from section 5. |
| B4 | CORS allows only `localhost:5173` and `localhost:5174` and has no override | Use the same-origin rewrite (no code change), or approve a change to the origin list. |
| B5 | Supabase Site URL and redirect list are `http://localhost:5173` values | Set the production values from section 5. |
| B6 | The Google OAuth client has no production origin | Add it in Google Cloud. |
| B7 | No environment variables on either host | Set them from section 5. |
| B8 | Email delivery uses the built-in mailer (2 emails per hour, no custom SMTP) | Configure SMTP before inviting users, otherwise confirmations and resets mostly fail. |
| B10 | The migration history lacks the two 2026-12-03 files and the repository lacks the six baseline migrations | Reconcile as in section 4, or record the decision to postpone it. |
| B12 | No monitoring, alerting or backup verification. There is no error tracking, no log retention decision and no tested restore. The Free plan has no downloadable backups; point-in-time recovery needs a paid plan. | Decide how failures are noticed (host logs, Supabase logs, an uptime check on `/health`) and test one restore before real data is collected. |
| B13 | The scan limits are per instance and cover only the two scan POST endpoints (finding M5) | Keep one instance. If public sign-up is opened, add a rate limit at the edge or a shared store, and extend it to the other write and report endpoints. |
| B14 | The active-job query and the per-user scan limit have not been exercised against the real Supabase project | Run the read-only procedure in section 9 from a machine that can reach the project. |

Closed in Phase 7:

- **B9 — Python and dependency versions are not pinned.** `requirements.txt` now pins the eight direct dependencies and the project requires Python 3.11 (finding M2).
- **B11 — The Apple button is visible while the provider is disabled.** The button is hidden for the first release (section 8).

## 7. Security findings

No Critical finding. Severity assumes a public deployment where anyone can create an account, since Google sign-in creates one without email confirmation.

### Closed in Phase 7

**H1 — No rate limit or concurrency cap on the scan endpoints.** Closed.

- What changed: `backend/app/scan_limits.py` (new) and `backend/app/jobs.py` (`enqueue_scan`).
- The limits: 10 scan requests per 60 seconds per user; 2 `queued` or `running` jobs per user; the same scan refused while one is active; 8 active scans in the process. A refusal is `429` with `Retry-After` and creates no job. A request that never queues (a target that is not loopback, an unknown project) is refused before the counter is touched.
- Verified by 17 tests in `tests/test_scan_limits.py`, the local limits script (13/13) and a threaded probe.
- Still open: the limits are per instance and cover only these two endpoints (M5).

**M1 — CSV formula injection through the scan target.** Closed.

- What changed: `backend/reports/report_generator.py` (`neutralise_formula`), applied to the target, the service, the risk level and the joined reasons.
- The rule: a string whose first character that is not whitespace, a control character or a format character is `=`, `+`, `-` or `@` is written with a leading apostrophe. Numbers and other strings are unchanged.
- Verified by `tests/test_reports.py` and a one-off probe that also covered a leading tab, carriage return, NUL, byte order mark and zero-width character.
- `port` and `risk_score` are written as they are. They are numbers produced by the scanner and the risk engine and cannot be set through the API.

**M2 — Unpinned Python dependencies and Python version.** Closed.

- What changed: `requirements.txt` pins `fastapi==0.165.1`, `uvicorn[standard]==0.55.0`, `pytest==9.2.0`, `httpx==0.28.1`, `reportlab==5.1.3`, `passlib[bcrypt]==1.9.6`, `python-jose==3.5.0` and `supabase==2.34.1`. `fastapi`, `uvicorn` and `supabase` at those versions require Python 3.11 or newer.
- Verified by a new Python 3.11.2 environment: every pin installed at the pinned version and the full suite passed there (section 1).
- Still open: transitive dependencies are not pinned (48 packages were resolved at install time); `pytest` is pinned in the same file and would be installed in the production image; no `.python-version` file exists, so the `Dockerfile` base image is what fixes the interpreter.

**M4 — A job that never starts stays `queued` forever.** Closed.

- What changed: `backend/app/jobs.py` (`_stale_error`) fails a `queued` job older than 15 minutes with "The scan was queued but never started.", the same way a `running` job is failed with "The scan worker stopped before this job finished."
- Stale jobs are failed before the active count is taken, so an orphaned job cannot keep its owner from starting scans.
- Verified by `tests/test_jobs.py` and `tests/test_scan_limits.py`.

**L1 — Raw exception text returned to clients for reports and projects.** Closed for those endpoints.

- What changed: `backend/app/errors.py` (`supabase_http_error`) and fixed messages in `backend/app/main.py` and `backend/app/routers/projects.py`. The cause is written to the server log.
- The messages: `404` "Scan not found." or "Project not found."; `401` and `403` "Not authorized."; other `4xx` "The request could not be processed. Please try again."; `5xx` "The service is temporarily unavailable. Please try again."; a report that cannot be generated `500` "Could not generate the report. Please try again."; a project write that fails `400` "Could not create, update or delete the project. Please try again."
- Still open: the other endpoints (L7).

### Medium, open

**M3 — Weak sign-up protections in the Supabase project.**

- Risk: the minimum password length is 6, the leaked-password check is off and there is no CAPTCHA. Sign-up is throttled only by the mailer's 2-emails-per-hour limit, and Google sign-in creates confirmed accounts without it.
- Location: Supabase Dashboard → Authentication (project settings, not code).
- Minimal fix: raise the minimum length to 8 or more, enable the leaked-password check, enable CAPTCHA for sign-up.

**M5 — The scan limits are per instance and cover only the scan endpoints.**

- Risk: with N API instances the request rate and the process-wide cap are N times the configured values, and two instances can accept the last free per-user slot at the same moment. Reads, report downloads and project writes are not limited by the API at all.
- Location: `backend/app/scan_limits.py`, `backend/app/jobs.py` (`enqueue_scan`).
- Minimal fix: keep one instance (the supported shape), or move the counters to a shared store or a database function. Add a rate limit at the edge for the other endpoints if sign-up is public.

### Low, open

**L2 — No security headers, and the API documentation is public.**

- Risk: there is no Content-Security-Policy, HSTS or X-Content-Type-Options on either side, and `/docs` and `/openapi.json` describe every endpoint to anyone.
- Location: `backend/app/main.py`, `frontend/index.html`.
- Minimal fix: add response headers on the frontend host through `vercel.json`; disable the documentation URLs in production if the API shape should not be public.

**L3 — The admin role is inert in three places.**

- Risk: none today, but it misleads. The backend reads the token's `role` claim, which Supabase always sets to `authenticated`, so the admin branches never run. `admin_create_user` sets `app_metadata.role`, which nothing reads. The `*_admin` RLS policies test `auth.role() = 'admin'`, which no user token satisfies. No user gains access from this.
- Location: `backend/app/auth.py` (`get_current_user`), `backend/app/supabase_client.py` (`admin_create_user`), live policies `scans_*_admin` and `projects_*_admin`.
- Minimal fix: document that there is no admin role, or read `app_metadata.role` consistently.

**L4 — Unused code and dependencies.**

- Risk: a small extra surface and some confusion. `passlib[bcrypt]` and the `supabase` Python package are pinned but not imported by the backend, the scripts or the tests. `supabase_client.py` has an unused `import base64` and unreachable code after a `return`. The old SQLite layer (`backend/app/config.py`, `database.py`, `database_extended.py`) is used only by `tests/test_database.py`.
- Location: `requirements.txt`, `backend/app/supabase_client.py`, `backend/app/database*.py`.
- Minimal fix: remove them in a later maintenance change. Removing dependencies needs your approval.

**L5 — `SUPABASE_JWKS` must stay unset in production.**

- Risk: when it is set, the backend verifies tokens against a fixed key set and never fetches the project's keys, so a signing-key rotation would reject every session until the variable is updated.
- Location: `backend/app/token_verification.py` (`_fetch_jwks`).
- Minimal fix: a deployment check that the variable is absent.

**L6 — Broad table grants for the anonymous role.**

- Risk: `anon` holds SELECT, INSERT, UPDATE and DELETE on all three tables (Supabase defaults). RLS returns no rows and rejects writes for it, which was verified, so there is no access today; the grants are simply wider than needed.
- Location: live grants on `public.scans`, `public.jobs`, `public.projects`.
- Minimal fix: revoke the `anon` privileges in a later migration.

**L7 — The other endpoints still relay Supabase messages.**

- Risk: the global `SupabaseError` handler returns the message and code PostgREST sent, which can name tables, columns and constraints. A failed scan job stores the exception text in `jobs.error`, which its owner can read. The report and project endpoints no longer do this (L1).
- Location: `backend/app/main.py` (`handle_supabase_error`), `backend/app/jobs.py` (`_failure_reason`), `backend/app/routers/scans.py` (`_resolve_project` does not catch `SupabaseError`).
- Minimal fix: route the remaining endpoints through `supabase_http_error`, and store a fixed reason in the job when the database is the cause.

### Checked and found sound

- **Authentication:** every data route depends on `get_current_user`, which verifies signature, issuer, audience and expiry against the project's signing keys. A signing-key outage answers 503 rather than 401.
- **Authorization:** each route re-checks `owner_id`, list routes filter by owner, and `owner_id` cannot be written through the API.
- **RLS:** enabled on all three tables, with 18 owner-scoped policies; cross-user isolation was verified on the live database.
- **Nmap:** only `127.0.0.1` and `::1` pass, checked in the route and again in the worker. The command is a list (no shell), no user input reaches the flags, and there is a 90-second timeout.
- **Secrets:** no `.env` exists in the repository or the build output, only the anon key is bundled, the frontend has no `console.*` calls, and the backend forwards only PostgREST's `message` and `code`, never `details` or `hint`.
- **Reports:** generated on demand and never stored, owner-checked and RLS-protected, with a sanitised download filename.
- **Scan limits:** counting and inserting for one user are serialised by a per-user lock; the process counter is released in the worker's `finally` block and when a request fails before its job is created. A threaded probe found no double acceptance, no leaked slot and no counter drift.
- **Stale jobs:** only `queued` and `running` jobs are judged, a job without a usable timestamp is left alone, and a finished job is never changed.
- **Logging:** the records added in Phase 7 contain a job id, a user id, a status code and the exception text. No token, header or request body is logged.

### Phase 7.1 review of the Phase 7 code

`backend/app/scan_limits.py`, `backend/app/jobs.py`, `backend/app/errors.py`, `backend/reports/report_generator.py` and `backend/app/routers/scans.py` were read again and probed for the five defect classes below. No defect was found and no code was changed.

| Looked for | Result |
| --- | --- |
| Race conditions | Two identical requests sent at the same moment create one job and one `429`. The per-user and process caps hold when two requests arrive together. The rate counter is thread-safe. |
| Counter release | The slot is returned after a scan completes, after a scan fails and when the job cannot be created (tests), and after the job row was deleted before or during the scan (one-off probe). No path reserves a slot without a worker or an immediate release. |
| Stale-job handling | A `queued` job ages from `created_at`, a `running` job from `started_at`. The worker writes `running` and `started_at` together, so the two agree. A stale job is failed before it is counted. |
| CSV edge cases | Leading whitespace, tab, carriage return, NUL, byte order mark and zero-width characters before a trigger are handled. `None`, numbers and ordinary text are unchanged. A `reasons` list that holds non-strings, or a `findings` value of `null`, raises `TypeError`; the report endpoint answers that with the generic `500`, and neither value can be produced by the application. |
| Unsafe logging | No token, header, request body or row value is written to a log record. |

## 8. Apple sign-in

- **UI.** The login page shows "Continue with Google" only. The Apple button is hidden by `APPLE_SIGN_IN_ENABLED = false` in `frontend/src/Login.tsx`; the `handleApple` function is unchanged, so setting the constant to `true` shows the button again. The registration page never had one.
- **Provider.** Not configured. The live project reports `external_apple_enabled: false`, with no client ID and no secret.
- **Flow.** The button calls `signInWithOAuth({ provider: "apple", redirectTo: <origin>/oauth/callback })` on the same PKCE client and returns to the same callback route as Google, so the callback handling exists. Unlike Google there is no pre-check: the client builds the authorize URL locally and navigates, so with the provider disabled the user would leave the app and meet Supabase's own error response. If a failure did return through the callback, the message for `provider_disabled` says "Google sign-in is not enabled". Neither case was exercised against the live project.
- **Decision for this release.** Hidden. The provider is disabled and the flow is untested, so a visible button would only lead users to an error page.
- **To enable it later.** An Apple Developer Program account; an App ID with Sign in with Apple; a Services ID whose Website URLs use the domain `ctpvhgjvflmtsilumasu.supabase.co` and the return URL `https://ctpvhgjvflmtsilumasu.supabase.co/auth/v1/callback`; a signing key (`.p8`) used to generate the client secret; then the Services ID (listed first) and the secret in Supabase → Authentication → Providers → Apple, a successful sign-in on the production origin, and `APPLE_SIGN_IN_ENABLED = true`. The secret must be regenerated at least every six months, and Apple does not return the user's name in this flow.

## 9. Required manual tests

On the deployed URLs, with two accounts:

1. Sign up, receive the confirmation email, confirm, sign in, reload, sign out.
2. Google sign-in from the production origin; cancel once to see the cancellation message.
3. Password reset: request the email, open `/reset-confirm`, set a new password, sign in.
4. Create a project, run a demo scan, watch the job reach `completed`, open the scan and its findings.
5. Run a real scan of `127.0.0.1`; confirm Nmap runs on the host (`nmap --version` in the Render shell) and that `8.8.8.8` is refused with 403 and `example.com` with 400.
6. Download the CSV and PDF reports and open the CSV in a spreadsheet program.
7. Sign in as the second account: none of the first account's scans, jobs, projects or reports are visible, and a direct request for the first account's scan returns 404 or 403.
8. Open `/oauth/callback` and `/reset-confirm` directly to confirm the single-page fallback.
9. In the browser's developer tools: API requests go to the Vercel origin, there are no CORS errors, and no 401 after a token refresh.
10. `curl https://<render-service>.onrender.com/health` returns `{"status":"healthy"}`.
11. Free plan only: leave the service idle for 20 minutes and confirm the first request afterwards still finds the user signed in.
12. After the migration repair: `supabase migration list` shows the two 2026-12-03 versions as applied.
13. Scan limits: start two different scans, then a third; the third is refused with `429` and `Retry-After` ("You already have 2 scans in progress"). Repeat a scan while the same one is active; it is refused with "An identical scan is already in progress". Send eleven scan requests within a minute; the eleventh is refused with "Too many scan requests". No refused request creates a job.
14. Stale job: restart the API while a job is `queued` or `running`, wait 15 minutes, open the Jobs page; the job shows `failed` with the matching fixed reason and no longer blocks new scans.

### Verifying the active-job query on the real project

This has to run from a machine that can reach `https://ctpvhgjvflmtsilumasu.supabase.co`. None of it writes to the database.

**1. The request the application sends.** In PowerShell, with the anon key from Supabase Dashboard → Settings → API and an access token of a signed-in user (browser developer tools → Application → Local Storage → `sb-ctpvhgjvflmtsilumasu-auth-token` → `access_token`):

```powershell
$url   = "https://ctpvhgjvflmtsilumasu.supabase.co"
$anon  = "<anon public key>"
$token = "<access token of the signed-in user>"

$query = "select=id,owner_id,scan_type,target,project_id,status,created_at,started_at" +
         "&status=in.(queued,running)&order=created_at.desc,id.desc&limit=100"
Invoke-RestMethod -Method Get -Uri "$url/rest/v1/jobs?$query" `
  -Headers @{ apikey = $anon; Authorization = "Bearer $token" }
```

Expected: a JSON array with only that user's `queued` and `running` jobs, newest first. With no active job the array is empty and PowerShell prints nothing. `401` means the token is wrong or expired. An empty result for a user who does have an active job, visible on the Jobs page, means the filter or row level security is wrong.

**2. The same filter in SQL, without a token.** In the Supabase SQL Editor:

```sql
SELECT id, owner_id, scan_type, target, project_id, status, created_at, started_at
FROM public.jobs
WHERE status IN ('queued', 'running')
ORDER BY created_at DESC, id DESC
LIMIT 100;
```

This confirms the filter and the ordering on the real table. The SQL Editor bypasses row level security, so it lists every user's rows and does not prove per-user isolation.

**3. The limit in the running application.** With the backend pointed at the real project, start a demo scan and send the same request again while the job is `queued` or `running`. Expect `429` with "An identical scan is already in progress." The second request can only be refused if the first query returned the active job.

**4. The end-to-end script.** `scripts/supabase_e2e_test.py` with `E2E_USER1_EMAIL`, `E2E_USER1_PASSWORD`, `E2E_USER2_EMAIL` and `E2E_USER2_PASSWORD` set, a running backend and a `.env` file. It deletes only the scan and job it creates.

Still to be run from that machine: steps 1, 3 and 4 above, real email/password sign-in and Google sign-in against the real project, and email delivery.

## 10. Recommended release sequence

1. Approve and create the release commit on `arena/e57bb86c-securescope`, push it, and tag `v1.6.0-rc.1` (section 12).
2. Run the real-project checks in section 9 from a machine that can reach Supabase.
3. Reconcile the migration history (section 4), or record the decision to postpone it.
4. Create the `Dockerfile`, `.dockerignore` and `frontend/vercel.json`, and commit them.
5. Deploy the backend on Render (Docker, one instance, health check `/health`) and set its two environment variables.
6. Deploy the frontend on Vercel with its two build variables.
7. Set the Supabase Site URL and redirect URLs, configure SMTP, and adjust the password and CAPTCHA settings.
8. Add the production origin in Google Cloud.
9. Decide on monitoring, alerting and backups (B12).
10. Run the manual tests in section 9.
11. Promote the candidate: tag `v1.6.0` and record the results in this file.

## 11. Rollback and recovery

- **Frontend.** Vercel → Deployments → select the previous deployment → Promote. Takes effect immediately.
- **Backend.** Render → Rollback to the previous deploy (the Free plan keeps only the two most recent deploys). In-flight jobs are lost; a job left `running` or `queued` turns to `failed` on the next read after 15 minutes.
- **Database.** The schema changes are additive and guarded, and nothing in the two files drops or rewrites data. For data recovery use Supabase Dashboard → Backups; on the Free plan backups are not downloadable and point-in-time recovery needs a paid plan. Never run `supabase db reset` against the remote project.
- **Migration history.** The repair in section 4 adds two rows. To undo it: `DELETE FROM supabase_migrations.schema_migrations WHERE version IN ('20261203000000','20261203000100')`. This is a remote write; run it only if the rows were added by mistake.
- **Supabase URL configuration.** The values before any production change are Site URL `http://localhost:5173/` and redirect list `http://localhost:5173/**`. Restore them to return to local development.
- **Repository.** Before the release commit, the release candidate is the working tree described in section 12 and the last committed state is `4eca8d5`. The annotated tag `checkpoint/pre-glass-redesign-20261204` (commit `897e0bf`) still marks the pre-redesign tree; it exists only in this clone and is not an ancestor of the branch.

## 12. Repository state

- Branch `arena/e57bb86c-securescope`, HEAD `4eca8d5` ("Initial commit: SecureScope AI"), no upstream. `origin/main` is at the same commit. The remote has no tags.
- 35 modified tracked files and 62 untracked files (this file included). Nothing is staged. `git diff --check` is clean.
- Ignored: `.venv/`, `frontend/node_modules/`, `frontend/dist/`, `scratch/`, `docs/redesign/screenshots/`, Python caches.
- No `.env` file exists. `.env` and `.env.*` are ignored, except `.env.example`. No secret is tracked or staged.
- Secret scan of every tracked and untracked file (JWTs, `sk-`, `sbp_`, `ghp_`, Google API keys, private key blocks, `service_role`): the only matches are placeholders in `.env.example`, the variable name `SUPABASE_SERVICE_KEY` in `backend/app/supabase_client.py`, a test name in `tests/test_token_verification.py`, and a truncated, unused RSA key string in `tests/test_jwt_verification.py`.
- No generated artifact or temporary file is among the untracked files: no build output, log, archive, screenshot or database file. The largest untracked file is this one (48 kB).

### Version and tag

Two names have been proposed for the release tag: `v0.1.0-rc.1` and `v1.6.0-rc.1`. The string `v0.1.0-rc.1` appears nowhere in the repository.

| Source | Value | What it is |
| --- | --- | --- |
| `VERSION` (tracked, in the initial commit) | `1.6.0` | the only file whose purpose is to state the application version |
| `backend/app/main.py` | `1.0.0` | the API's OpenAPI metadata |
| `frontend/package.json` | `0.0.0` | the default for a private npm package |
| `.gsd/ROADMAP.md` front matter | `1.0.0` | the version of the roadmap document, not of the application |
| `README.md` | none | the README states no version and no tag convention |

**Recommendation: `v1.6.0-rc.1`.** It is the only name that agrees with a file that exists to state the version, and with the title of this file and the commit subject below. If you would rather the first release were `0.1.0`, change `VERSION` to `0.1.0` and the title of this file in the same commit and tag `v0.1.0-rc.1`; do not tag one number while `VERSION` says another. Aligning the API metadata and the frontend package version with `VERSION` is a small optional change for the release commit; neither value is used to build or deploy.

- Proposed commit message:

```text
Release candidate 1.6.0: redesign, Supabase auth, scan jobs, reports and hardening

- Redesign the workspace, auth pages and charts, with reduced-motion and
  reduced-transparency support
- Add Supabase email/password sign-in with session refresh and password reset,
  Google sign-in, and the Apple sign-in entry point hidden for this release
- Verify access tokens against the project's signing keys (JWKS)
- Add scan jobs with status polling, and fail queued and running jobs whose
  worker is gone
- Limit scan requests per user, active scans per user and per process, and
  refuse an identical scan that is already in progress
- Add projects, findings, risk explanations and CSV/PDF report downloads
- Write CSV cells that a spreadsheet would run as a formula as text
- Answer report and project failures with fixed messages and log the cause
- Pin the direct Python dependencies and require Python 3.11
- Report a missing Nmap installation instead of a path that cannot start
- Add deployment and release-readiness documentation
```

- Proposed tag: `v1.6.0-rc.1` (the `VERSION` file says `1.6.0`). Not created.

## Appendix A — baseline migrations

Read from the remote history on 2026-12-04. They are not in this repository.

```sql
-- 20261126141056 create_scans_table
CREATE TABLE scans (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES auth.users (id), target text NOT NULL, findings jsonb NOT NULL, created_at timestamp with time zone DEFAULT now());

-- 20261126141249 policy_scans_select
CREATE POLICY owner_select ON public.scans FOR SELECT USING (owner_id = auth.uid());

-- 20261127114514 create_projects_table
CREATE TABLE IF NOT EXISTS public.projects (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES auth.users (id), name text NOT NULL, created_at timestamp with time zone DEFAULT now());

-- 20261127114542 create_jobs_table
CREATE TABLE IF NOT EXISTS public.jobs (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES auth.users (id), status text NOT NULL, payload jsonb, created_at timestamp with time zone DEFAULT now());

-- 20261127114556 rls_projects
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
CREATE POLICY projects_select_user ON public.projects FOR SELECT USING (owner_id = auth.uid());
CREATE POLICY projects_select_admin ON public.projects FOR SELECT USING (auth.role() = 'admin');
CREATE POLICY projects_insert_user ON public.projects FOR INSERT WITH CHECK (owner_id = auth.uid());
CREATE POLICY projects_insert_admin ON public.projects FOR INSERT WITH CHECK (auth.role() = 'admin');
CREATE POLICY projects_update_user ON public.projects FOR UPDATE USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid());
CREATE POLICY projects_update_admin ON public.projects FOR UPDATE USING (auth.role() = 'admin') WITH CHECK (auth.role() = 'admin');
CREATE POLICY projects_delete_user ON public.projects FOR DELETE USING (owner_id = auth.uid());
CREATE POLICY projects_delete_admin ON public.projects FOR DELETE USING (auth.role() = 'admin');

-- 20261127114619 rls_scans_update_delete
ALTER TABLE public.scans ENABLE ROW LEVEL SECURITY;
CREATE POLICY scans_update_user ON public.scans FOR UPDATE USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid());
CREATE POLICY scans_update_admin ON public.scans FOR UPDATE USING (auth.role() = 'admin') WITH CHECK (auth.role() = 'admin');
CREATE POLICY scans_delete_user ON public.scans FOR DELETE USING (owner_id = auth.uid());
CREATE POLICY scans_delete_admin ON public.scans FOR DELETE USING (auth.role() = 'admin');
```

`jobs.payload` comes from the baseline and is not used by the application.
