# SecureScope AI

**AI-Assisted Network Assessment and Security Reporting Platform**

SecureScope AI is an educational cybersecurity project that combines network port discovery, rule-based risk assessment, assessment history, and CSV/PDF reporting in a web dashboard. Data is stored in Supabase (PostgreSQL) and protected by Supabase authentication and row level security.

## Features

- **Authentication:** Supabase email/password sign-in with a session that survives a reload and refreshes its own access token, plus password reset by email. A Google sign-in button is present on the login and registration pages and works once the provider is enabled in the Supabase project. The Apple sign-in button is hidden for the first release, because its provider is disabled and the flow has not been tested.
- **Projects:** Create, rename and delete projects, and group assessments under them.
- **Scans:** Start a demo assessment (sample findings) or a real Nmap scan of the local machine. Every scan runs as a background job.
- **Jobs:** Track each scan execution through `queued`, `running`, `completed` and `failed`. The list refreshes on its own: every 3 seconds while a job is active, every 10 seconds while none is, and at once when the tab is shown again.
- **Findings:** Risk level, risk score, plain-language explanation, remediation guidance and priority for every discovered service.
- **Reports:** Download a CSV or PDF report for any scan you own.
- **Dashboard:** Totals across saved assessments, the findings of the selected assessment, and the assessment history.
- **Automated tests:** Backend workflow tests cover authentication, ownership, jobs, scans, findings, projects and reports.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | Supabase (PostgreSQL) with row level security |
| Authentication | Supabase Auth (JWT) |
| Network scanning | Nmap |
| Testing | pytest, FastAPI TestClient |

## Project Structure

```text
securescope/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app, report endpoints
│   │   ├── auth.py            JWT verification for API requests
│   │   ├── token_verification.py  shared token and signing key verification
│   │   ├── jobs.py            scan jobs and the scan worker
│   │   ├── supabase_client.py PostgREST client
│   │   └── routers/           scans, findings, projects
│   ├── scanner/               Nmap wrapper and target validation
│   ├── risk_engine/           risk scoring, explanations, remediation
│   └── reports/               CSV and PDF generators
├── frontend/
│   └── src/                   React application
├── supabase/
│   └── migrations/            SQL to run in the Supabase SQL Editor
├── tests/                     pytest suite
├── scripts/                   end-to-end script against a live project
├── docs/
│   ├── DEPLOYMENT.md          production deployment guide
│   └── redesign/              design research for the interface redesign
├── requirements.txt
└── .env.example
```

## Prerequisites

- Python 3.11 (tested with 3.11.2). The pinned dependencies in `requirements.txt` require Python 3.11 or newer.
- Node.js and npm
- Nmap installed and available on the `PATH`, with its data files (only needed for real scans); check with `nmap --version`
- A Supabase project with the `scans`, `jobs` and `projects` tables

For production you also need a web server or reverse proxy that serves the frontend build and forwards `/api`, `/scans` and `/jobs` to the API. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Setup

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd securescope
```

### 2. Prepare the database

Run these files in the Supabase SQL Editor, in this order:

1. `supabase/migrations/20261203000000_securescope_app_schema.sql` — **required.** Adds `scans.project_id`, `scans.summary`, `scans.created_at` and the job columns (`scan_type`, `target`, `project_id`, `error`, `started_at`, `finished_at`, `created_at`). `jobs.scan_id` is created when it is missing and made nullable otherwise, so a job can exist before its scan. It is safe to run again and never drops anything.
2. `supabase/migrations/20261203000100_securescope_rls_policies.sql` — **required unless the tables are already fully protected.** Enables row level security on `scans`, `jobs` and `projects` and creates one owner policy per table and command where none exists. It never drops, replaces or alters an existing policy. Without it, a table with RLS disabled (for example `jobs`) is readable and writable by every signed-in user and by the anonymous role, and a table that lacks an INSERT policy (for example `scans`) cannot be written at all. Check first with:

   ```sql
   select tablename, policyname, cmd
     from pg_policies
    where schemaname = 'public'
      and tablename in ('scans', 'jobs', 'projects');
   ```

### 3. Allow the app's address in Supabase Auth

In **Supabase Dashboard → Authentication → URL Configuration**:

- **Site URL**: the address the app runs on, `http://localhost:5173` in development.
- **Redirect URLs**: add `http://localhost:5173/**`.

Without this, confirmation, OAuth and password-reset links return to the Site URL that was set when the project was created, not to the app. The wildcard covers the two addresses the app handles: `/oauth/callback` (Google and Apple sign-in) and `/reset-confirm` (choosing a new password). An email confirmation link returns to the Site URL itself.

For production, set the Site URL to the production origin and add its exact paths `https://<production-origin>/oauth/callback` and `https://<production-origin>/reset-confirm`. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### 4. Configure the backend

Copy `.env.example` to `.env` in the project root and fill in the values from **Supabase Dashboard → Settings → API**:

```env
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_ANON_KEY=sb_anon_XXXXXXXXXXXXXXXXXXXXXXXXXXXX
```

Never commit `.env`. The optional `SUPABASE_SERVICE_KEY` is server-side only.

The backend verifies access tokens with the public keys the project publishes at `{SUPABASE_URL}/auth/v1/.well-known/jwks.json`, so the project has to sign tokens with an asymmetric signing key (ES256 or RS256). A project that still signs with the legacy shared secret publishes no key there, and every request is refused with `503` until the project is moved to a signing key.

### 5. Configure the frontend

Copy `frontend/.env.example` to `frontend/.env` and set the same project URL and anon key:

```env
VITE_SUPABASE_URL=https://your-project-id.supabase.co
VITE_SUPABASE_ANON_KEY=sb_anon_XXXXXXXXXXXXXXXXXXXXXXXXXXXX
```

Without these values the application shows a setup message instead of a blank page.

### 6. Start the backend

From the project root:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.app.main:app --reload
```

On Windows use `.venv\Scripts\python.exe` instead of `.venv/bin/python`.

API documentation: http://127.0.0.1:8000/docs

### 7. Start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, create an account and sign in. The dev server forwards `/scans`, `/jobs` and `/api` to `http://127.0.0.1:8000`; set `VITE_DEV_API_TARGET` to use another backend address.

For a production build run `npm run build` in `frontend/`. The build calls the API on its own origin unless `VITE_API_BASE_URL` is set; when it is, add that frontend origin to the `allow_origins` list in `backend/app/main.py`. The web server that hosts the build has to answer `/oauth/callback` and `/reset-confirm` with `index.html`, the way the dev server does; otherwise those links return a 404.

### 8. Run tests

From the project root:

```bash
.venv/bin/python -m pytest -q
```

The suite runs without a Supabase project: `tests/test_token_verification.py` checks token verification (ES256, issuer, audience, expiry, signature, key rotation), and the other files cover ownership, jobs, scans, findings, projects and reports against an in-memory stand-in for the Supabase REST API.

`scripts/supabase_e2e_test.py` exercises a live Supabase project with two users: it signs both in, checks that the API accepts their tokens and refuses invalid ones, refreshes an access token, runs a demo scan, checks that the other user cannot see or change it, downloads both reports and deletes the scan. It needs `.env`, a running backend and two existing accounts (`E2E_USER1_EMAIL`, `E2E_USER1_PASSWORD`, `E2E_USER2_EMAIL`, `E2E_USER2_PASSWORD`). It sends no email unless `E2E_SEND_RESET_EMAIL=1` is set.

Before it sends anything, the script compares the routes and success statuses it expects with the running API's OpenAPI document, so a backend from another checkout is reported as such instead of failing later with a 404 or 307. It prints `PASS` or `FAIL` for every check, exits with status 1 if any check fails, and deletes only the scan and job it created.

## Google sign-in (optional)

The login and registration pages have a **Continue with Google** / **Sign up with Google** button. Supabase performs the whole sign-in; the application only starts the flow and receives the session. Until the provider is configured, the button answers "Google sign-in is not enabled for this Supabase project yet."

**Google Cloud Console** (`console.cloud.google.com`):

1. Create a project, or pick an existing one.
2. **APIs & Services → OAuth consent screen**: choose *External*, enter the app name and support email, add the scopes `openid`, `.../auth/userinfo.email` and `.../auth/userinfo.profile`, and add your own Google account as a test user while the consent screen is in *Testing*.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID → Web application**:
   - **Authorized JavaScript origins**: `http://localhost:5173`, plus every other address the app is opened on.
   - **Authorized redirect URIs**: `https://<project-ref>.supabase.co/auth/v1/callback`. This is the Supabase callback, not the application's `/oauth/callback`.
4. Copy the **Client ID** and the **Client secret**.

**Supabase Dashboard**:

1. **Authentication → Providers → Google**: enable it, paste the Client ID and Client secret, and save.
2. **Authentication → URL Configuration → Redirect URLs**: the app returns to `<origin>/oauth/callback`. `http://localhost:5173/**` already covers localhost; add the same path for any other origin the app is opened on, for example `https://<development-host>/oauth/callback`.

Sign-in and sign-up are the same flow: Supabase creates the account the first time a Google user signs in, as long as new sign-ups are allowed (**Authentication → Sign In / Providers → Email → Allow new users to sign up**). An account that already exists with the same email address is linked to the Google identity when that email is confirmed.

**Apple sign-in.** The code for a **Continue with Apple** button is in the login page, but the button is hidden for the first release: the Apple provider is disabled in the Supabase project and the flow has not been tested. Set `APPLE_SIGN_IN_ENABLED` to `true` in `frontend/src/Login.tsx` to show it again. It starts the same Supabase flow with the Apple provider and returns to `/oauth/callback`, and it needs the Apple provider enabled in **Supabase Dashboard → Authentication → Providers → Apple** with credentials from an Apple Developer account. The callback message for a disabled provider still says "Google sign-in is not enabled".

## Production deployment

The full guide is [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). These are the points that decide whether a deployment works.

**Backend**

- Start one process: `uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`, without `--reload` and without several workers. A scan job runs inside the process that received the request; there is no queue. A job left `running` for 15 minutes is marked `failed` with "The scan worker stopped before this job finished.", and a job left `queued` that long is marked `failed` with "The scan was queued but never started."
- The API needs outbound HTTPS to `https://<project-ref>.supabase.co`.
- CORS allows only `localhost:5173`, `127.0.0.1:5173`, `localhost:5174` and `127.0.0.1:5174`. Serve the frontend and the API from one origin (recommended), or add the production origin to `allow_origins` in `backend/app/main.py`.

**Frontend**

- Build with `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` set; they are embedded at build time.
- Serve `frontend/dist` and answer `/oauth/callback` and `/reset-confirm` with `index.html`.
- Forward `/api`, `/scans` and `/jobs` to the API, or set `VITE_API_BASE_URL` at build time (which then requires the CORS change).

**Supabase**

- Set the Site URL to the production origin.
- Add `https://<production-origin>/oauth/callback` and `https://<production-origin>/reset-confirm` to the Redirect URLs. Exact paths are recommended in production instead of `**`.
- The project must sign tokens with an asymmetric signing key (ES256 or RS256).

**Google**

- Add `https://<production-origin>` to the OAuth client's authorized JavaScript origins.
- The authorized redirect URI stays `https://<project-ref>.supabase.co/auth/v1/callback`.
- Publish the consent screen, or only listed test users can sign in.

**Nmap**

- Install Nmap with its data files on the API host and check `nmap --version` as the user that runs the API. Without it, real scans fail with "Nmap was not found. Install Nmap or configure its PATH."

**Not yet verified against the real project**

Sign-in, Google sign-in and `scripts/supabase_e2e_test.py` have not been run against the real Supabase project from the release environment. Run the script and a Google sign-in on the production origin before the release.

## API Endpoints

All endpoints except `/` and `/health` require `Authorization: Bearer <supabase access token>`.

The collection endpoints (`/scans/`, `/jobs/`, `/api/projects/`, `/scans/{scan_id}/findings/`) answer with and without the trailing slash; neither spelling is redirected. A scan or job that the caller cannot see is reported as `404` when row level security hides it, and as `403` when the API's own ownership check refuses it.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | API welcome response |
| GET | `/health` | Health check |
| GET | `/scans/` | List saved scans (`project_id`, `limit`) |
| GET | `/scans/{scan_id}` | Read one scan |
| POST | `/scans/demo` | Queue a demo assessment (202, returns the job; 429 over a scan limit) |
| POST | `/scans/real` | Queue a scan of `127.0.0.1` or `::1` (202, returns the job; 429 over a scan limit) |
| PATCH | `/scans/{scan_id}` | Change `target` or `project_id` |
| DELETE | `/scans/{scan_id}` | Delete a scan and its jobs |
| GET | `/scans/{scan_id}/findings/` | Findings of a scan |
| GET | `/scans/{scan_id}/findings/{index}` | One finding (zero-based) |
| GET | `/scans/{scan_id}/report.csv` | CSV report |
| GET | `/scans/{scan_id}/report.pdf` | PDF report |
| GET | `/jobs/` | List jobs |
| GET | `/jobs/{job_id}` | Job status and result |
| GET | `/jobs/status/{job_id}` | Compact job status |
| DELETE | `/jobs/{job_id}` | Delete a job |
| GET | `/api/projects/` | List projects |
| POST | `/api/projects/` | Create a project (`name`) |
| GET | `/api/projects/{project_id}` | Read one project |
| PATCH | `/api/projects/{project_id}` | Rename a project |
| DELETE | `/api/projects/{project_id}` | Delete a project |

## Security and Limitations

- Only scan systems you own or have explicit permission to assess.
- Real scans are restricted to loopback addresses (`127.0.0.1` and `::1`).
- Demo findings are sample data, not real vulnerability detections.
- Risk scoring is rule-based and should not be treated as a professional security audit.
- Port discovery alone does not establish that a system is vulnerable.
- The backend forwards the caller's JWT to Supabase, so row level security is what keeps one user's rows invisible to another. The API's own ownership checks are a second line of defence.
- Access tokens are verified by one module (`backend/app/token_verification.py`) against the project's published signing keys: signature, issuer, audience and expiry are all checked, and the key set is fetched again when a token names a key that is not cached (a key rotation). An unreachable key set answers `503`, never `401`.
- The browser keeps the session through the Supabase client (in `localStorage`), and the client refreshes the access token before it expires. When the API refuses a token, the request is repeated once with a new token; the user is signed out only if that fails too. A token in `localStorage` is readable by any script running on the page, so keep the frontend free of untrusted third-party scripts.
- OAuth and password-reset links return to `/oauth/callback` and `/reset-confirm`, which the app handles: an external sign-in continues straight into the dashboard, and a reset link asks for a new password. Both use the authorization code flow with PKCE, so no token appears in the address. Google sign-in needs the provider enabled as described under *Google sign-in*. Apple sign-in is implemented but its button is hidden for the first release, because the provider is disabled and the flow has not been tested.
- Scan jobs run inside the API process that received the request. Run a single API process: a job that is still `queued` or `running` 15 minutes after it was created or started is marked `failed`, and a restart loses a running job.
- `POST /scans/demo` and `POST /scans/real` are limited per signed-in user: 10 requests a minute, at most 2 scans queued or running at once, and no identical scan while one is active. The process runs at most 8 scans at once. A request over a limit is refused with `429` and creates no job; other endpoints are not rate limited. The limits are counted in the API process, so several instances would each count their own.
- CSV reports prefix a text cell that begins with `=`, `+`, `-` or `@` (after whitespace and control characters) with an apostrophe, so spreadsheet software shows it as text. Numbers are written unchanged.
- The report and project endpoints answer a failure with a fixed message; the cause is written to the server log.
- The direct Python dependencies are pinned in `requirements.txt`; their own dependencies are resolved at install time.
- Real scans cover only the machine the API runs on (`127.0.0.1` or `::1`). A hosted API cannot reach devices on a private network; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for what that would require.
- AI-assisted explanations are a planned enhancement; the current engine is rule-based.

## Future Improvements

- More detailed service detection and scan configuration.
- Additional risk rules and remediation guidance.
- AI-assisted security report summaries.
- A queue that survives API restarts (jobs currently run in the API process).
- An authorised local scanning agent for private networks. It would be a separate component that runs on the network to be scanned, not a change to the hosted scanner.

## Disclaimer

This project is intended for educational and authorized security assessment purposes only.
