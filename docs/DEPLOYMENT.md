# Production deployment guide

SecureScope AI is a release candidate. Nothing in this guide has been applied to a
production environment: no deployment was made, and no Supabase, Google Cloud or
backend production setting was changed. Every value below is a placeholder.

The steps that change production settings are marked **needs approval**.

## 1. What runs where

| Component | Runs on | Talks to |
|---|---|---|
| Frontend (static Vite build) | A web server or CDN | The API on `/api`, `/scans`, `/jobs`; Supabase Auth at `https://<project-ref>.supabase.co` directly from the browser |
| API (FastAPI, one process) | A host with Python | Supabase (`/auth/v1/.well-known/jwks.json` for signing keys, `/rest/v1` for data); Nmap on the same host |
| Nmap | The API host | Loopback only (`127.0.0.1`, `::1`) |

The API verifies the caller's Supabase access token and forwards it to Supabase, so
row level security is what keeps one user's rows invisible to another.

## 2. Environment variables

Placeholders only. Never commit a real value.

### Backend

The backend reads the process environment first and then `.env` in the project
root (loaded by `backend/app/supabase_client.py`). It does not read `frontend/.env`.

| Variable | Required | Purpose |
|---|---|---|
| `SUPABASE_URL` | yes | `https://<project-ref>.supabase.co` |
| `SUPABASE_ANON_KEY` | yes | Publishable anon key. Sent to Supabase as `apikey`; safe to expose. |
| `SUPABASE_SERVICE_KEY` | no | Server-side only. Only enables `admin_create_user` in `supabase_client.py`. Leave unset unless that function is used. Never give it to the frontend. |
| `SUPABASE_JWKS` | no | Replaces the signing keys fetched from Supabase. Used by the tests; leave unset in production or a key rotation will not be picked up. |

#### Leon AI (optional, backend only)

Leon is the assistant behind **Leon AI** in the application. It is off until
`LEON_API_BASE_URL` and `LEON_MODEL` are both set. Until then `GET
/api/leon/status` reports `configured: false` with a setup message, `POST
/api/leon/chat` answers `503`, and no data is sent to any AI provider.

The backend calls one OpenAI-compatible endpoint, `POST
{LEON_API_BASE_URL}/chat/completions`. Every variable below is read by the
backend only: none of them is embedded in the frontend bundle, and the API
never returns the key or the provider's address to the browser. Setting them on
a production host changes its configuration and **needs approval**.

| Variable | Required | Purpose |
|---|---|---|
| `LEON_API_BASE_URL` | yes, for Leon | Base address of the OpenAI-compatible API, without `/chat/completions`. Must start with `http://` or `https://`. |
| `LEON_MODEL` | yes, for Leon | Model id the provider should use. Take it from the provider's current model list; do not copy an old name. |
| `LEON_API_KEY` | for a hosted provider | Sent as `Authorization: Bearer …`. Leave unset for a local model that needs none. Keep it in the host's secret store and never commit it. |
| `LEON_PROVIDER_LABEL` | no | Name shown to users. Without it users see `Google Gemini` for Google's Gemini API, `Local model` for a local address or `Hosted provider` otherwise. The provider's address is never shown. |
| `LEON_EXTERNAL` | no | `1` or `true` when data sent to the provider leaves the deployment, `0` or `false` when it does not. By default a local address counts as inside and anything else as outside. |
| `LEON_TIMEOUT_SECONDS` | no | Seconds allowed for one provider call. Default 30, clamped to 1–100. |
| `LEON_MAX_OUTPUT_TOKENS` | no | Tokens the model may generate for one answer. Default 4096, clamped to 100–8192. Gemini models think before they answer and the thinking tokens count towards this limit. |
| `LEON_MAX_MESSAGE_CHARS` | no | Longest question a user may send. Default 4000, clamped to 100–20000. |
| `LEON_MAX_REQUEST_BYTES` | no | Largest request body accepted. Default 16384, clamped to 1024–262144. |
| `LEON_MAX_CONTEXT_CHARS` | no | Longest SecureScope summary added to a question. Default 6000, clamped to 500–50000. |
| `LEON_MAX_HISTORY_MESSAGES` | no | Earlier messages sent along with a question. Default 12, clamped to 0–50. |
| `LEON_RATE_LIMIT_PER_MINUTE` | no | Questions per user per minute. Default 20, clamped to 1–1000. |

**Google Gemini.** The OpenAI-compatible address is
`https://generativelanguage.googleapis.com/v1beta/openai/`, with the API key sent
as a bearer token. SecureScope does not choose or hardcode a model. Before you
set `LEON_MODEL`, look the model id up in Google's official model list
(https://ai.google.dev/gemini-api/docs/models) and on that model's own page, and
confirm that it is still listed and that its free or paid tier suits the
deployment. Checked on 2026-12-04: `gemini-3.8-flash` was listed as a stable
model with no announced shutdown date; Google's pages describe it as a
previous-generation Flash model and point new projects to `gemini-4-hydrogen`
or `gemini-3.5-flash-lite`, which are on the free and paid API tiers. A listing
can change at any time, so verify it again when you configure the deployment.
No request has been sent to Google from this project.

Google's compatibility layer is documented as beta and silently ignores
parameters it does not support. The adapter sends `model`, `messages` (system,
user and assistant roles), `temperature`, `max_tokens` and `stream: false`.
Google's Gemini API page does not list `temperature` and `max_tokens`; Google's
Chat Completions documentation for Gemini models does. If the provider ignored
`max_tokens`, the output limit would not be enforced. With a free-tier key
Google may use prompts and responses to improve its products and have people
review them: Settings → Privacy and the Leon AI page say so next to the two
sharing switches.

**Privacy controls.** Leon makes no request to the provider until the signed-in
user allows it. The user allows two separate things, each with its own switch on
the Leon page and under Settings → Privacy. Both are off until the user turns
one on, and turning one on never turns the other on.

| Choice | Route | What it allows | Without it |
|---|---|---|---|
| Send my chat messages and conversation history to the AI provider | `PUT /api/leon/consent/chat` | Each request sends Leon's instructions, the question and the recent conversation (at most `LEON_MAX_HISTORY_MESSAGES` earlier messages) to the provider. | `POST /api/leon/chat` answers `403`; nothing is sent, read or stored. |
| Share my SecureScope scan and project data with the AI provider | `PUT /api/leon/consent/data` | When a question is about the user's data, a summary of at most `LEON_MAX_CONTEXT_CHARS` characters of recent scans, findings, jobs and projects is sent with it. | The question is sent without any SecureScope data, and the answer says so. |

The page names the provider, says whether it runs outside the deployment and
links the provider's terms before the first request can be made. Only an
explicit change from the user for that purpose writes a choice: asking a
question, clearing the conversation, another user's choices and a busy server
dropping old conversations leave both as they are. The choices are kept in
memory, so an API restart turns both off again; the page says so. A change that
could not be saved leaves the switch as the server has it. The API never sends
the caller's access token, email address or account details to the provider.

For a hosted provider, allow outbound HTTPS from the API host to the provider's
address. Keep the API on a single process: each Leon conversation is kept in
memory (the last 100 messages per user; the conversation of the least recently
active of 1000 users is dropped) and is lost when the API restarts, and it is
not shared between processes. Leon adds no table to the database.

### Frontend (build time)

Vite embeds these values into the bundle when `npm run build` runs.

| Variable | Required | Purpose |
|---|---|---|
| `VITE_SUPABASE_URL` | yes | `https://<project-ref>.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | yes | Publishable anon key |
| `VITE_API_BASE_URL` | no | Origin of the API when it is not the frontend's own origin, for example `https://api.example.com`. Empty means same origin. |
| `VITE_DEV_API_TARGET` | no | Development server only: where `npm run dev` forwards `/api`, `/scans` and `/jobs`. Not used by the production build. |

Without `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` the application shows a
setup message instead of a login page.

### End-to-end script (`scripts/supabase_e2e_test.py`)

| Variable | Required | Purpose |
|---|---|---|
| `E2E_USER1_EMAIL`, `E2E_USER1_PASSWORD` | yes | First test account |
| `E2E_USER2_EMAIL`, `E2E_USER2_PASSWORD` | yes | Second test account |
| `API_URL` | no | Backend address (default `http://127.0.0.1:8000`) |
| `E2E_JOB_TIMEOUT` | no | Seconds to wait for a scan job (default 60) |
| `E2E_SEND_RESET_EMAIL` | no | `1` sends a real password-reset email to user 1 |
| `E2E_RESET_REDIRECT` | no | Reset link target (default `http://localhost:5173/reset-confirm`) |

## 3. Backend deployment

1. Install Python 3.11 and the dependencies:

   ```bash
   python -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   `requirements.txt` pins the direct dependencies to the versions this release
   was tested with (Python 3.11.2). `fastapi`, `uvicorn` and `supabase` at those
   versions require Python 3.11 or newer, so 3.10 is no longer enough. Transitive
   dependencies are not pinned: a fresh install can resolve slightly different
   versions of them, so record the exact build command and, when a build has to
   be repeatable, the output of `pip freeze`.

2. Provide `SUPABASE_URL` and `SUPABASE_ANON_KEY` through the host's secret store
   or a `.env` file that only the service user can read.

3. Start **one** process, without `--reload`:

   ```bash
   .venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```

   Do not pass `--workers` above 1 and do not run several replicas. See section 8.

4. Put a TLS-terminating reverse proxy in front of the API and use `GET /health`
   (`{"status": "healthy"}`) for health checks.

5. Allow outbound HTTPS from the API host to `https://<project-ref>.supabase.co`.
   The signing keys are fetched at most once an hour, plus once a minute at most
   when a token names an unknown key.

### CORS

`backend/app/main.py` allows exactly these origins, with credentials:

```text
http://localhost:5173
http://127.0.0.1:5173
http://localhost:5174
http://127.0.0.1:5174
```

There is no environment variable for this list. A production frontend on another
origin is therefore refused by the browser. Two ways out:

- **Recommended:** serve the frontend and the API from one origin and forward
  `/api`, `/scans` and `/jobs` to the API (section 4). No cross-origin request is
  made and CORS does not apply.
- **Needs approval:** add the production origin to `allow_origins` in
  `backend/app/main.py`. This is a code change and was not made.

### Logging and errors

- Logging is uvicorn's default. `backend/app/jobs.py` logs a failed scan job at
  `WARNING` and a failure it could not record at `ERROR`. There is no request
  logging, log format or rotation configuration.
- A failed Supabase call is answered with the matching status (`400`, `401`, `403`,
  `404`, `409`, `422`) or with `502` for anything else. Row values are not
  forwarded.
- The report and project endpoints answer a failure with the status that
  matches it and a fixed message. The database's own wording and the traceback
  are written to the server log only.

## 4. Frontend build and hosting

```bash
cd frontend
npm ci
VITE_SUPABASE_URL=https://<project-ref>.supabase.co \
VITE_SUPABASE_ANON_KEY=sb_anon_XXXXXXXXXXXXXXXXXXXXXXXXXXXX \
npm run build
```

The static output is `frontend/dist` (about 0.8 MB). The build contains only the
anon key; no service-role key or other secret belongs in it.

The web server has to answer `/oauth/callback` and `/reset-confirm` with
`index.html`, the way the dev server does. Without that fallback those links
return 404.

Illustrative Nginx configuration for a single origin (not tested in this release):

```nginx
server {
    listen 443 ssl;
    server_name app.example.com;

    root /srv/securescope/dist;
    index index.html;

    location /api/   { proxy_pass http://127.0.0.1:8000; }
    location /scans/ { proxy_pass http://127.0.0.1:8000; }
    location /jobs/  { proxy_pass http://127.0.0.1:8000; }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

Add the usual proxy headers (`Host`, `X-Forwarded-For`, `X-Forwarded-Proto`) to the
three API locations. If the API is on a different origin, set `VITE_API_BASE_URL`
at build time and treat the CORS change in section 3 as required.

## 5. Supabase configuration

All of this is a production setting change and **needs approval**.

**Authentication → URL Configuration**

| Setting | Development value (current) | Production value |
|---|---|---|
| Site URL | `http://localhost:5173/` | `https://<production-origin>` |
| Redirect URLs | `http://localhost:5173/**` | `https://<production-origin>/oauth/callback` and `https://<production-origin>/reset-confirm` |

The development values are what the connected project had on 2026-12-04; they
were not changed for this release.

- The Site URL is where email confirmation links return, and the default target
  when no `redirectTo` is given. Supabase's own guidance is to set it to the
  production URL.
- Supabase recommends exact paths in production instead of the `**` wildcard.
  Keep `http://localhost:5173/**` only while developing.
- The application sends `redirectTo` to `<origin>/oauth/callback` for Google
  sign-in and to `<origin>/reset-confirm` for password reset. A `redirectTo` that
  is not on the allow list is ignored and the user lands on the Site URL.
- Check the password-reset email template: if it builds the link from
  `{{ .SiteURL }}`, change it to `{{ .RedirectTo }}` or use
  `{{ .ConfirmationURL }}`, otherwise the link returns to the Site URL instead of
  `/reset-confirm`.
- For production, configure your own SMTP credentials
  (**Authentication → Emails → SMTP Settings**). Without them, auth emails are
  limited to 2 per hour.

**Signing keys**

The API verifies tokens with the public keys published at
`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`, so the project must sign with an
asymmetric key (ES256 or RS256). A project on the legacy shared secret publishes
no key there and every request is answered with `503`.

**Database**

Run both SQL files in the Supabase SQL Editor (see the README) and confirm that
every table has row level security and an owner policy for each command:

```sql
select tablename, policyname, cmd
  from pg_policies
 where schemaname = 'public'
   and tablename in ('scans', 'jobs', 'projects');
```

The connected project's migration history does not contain the two
`supabase/migrations/20261203*` files; they were applied outside it. Decide
whether to record them (`supabase migration repair`) before relying on
`supabase db push`. This changes the remote migration history and **needs
approval**.

## 6. Google OAuth production configuration

**Google Cloud Console → Google Auth Platform → Clients** (the OAuth client whose
ID and secret are stored in the Supabase Google provider):

| Field | Value |
|---|---|
| Authorized JavaScript origins | `https://<production-origin>` (keep `http://localhost:5173` only while developing) |
| Authorized redirect URIs | `https://<project-ref>.supabase.co/auth/v1/callback` |

- The redirect URI is the Supabase callback and is the same for every environment.
  It is not the application's `/oauth/callback`.
- Supabase's guidance is to add the application's origin under JavaScript origins
  and to remove the localhost origin when the application goes into production.
- **Audience:** while the consent screen is in *Testing*, only listed test users
  can sign in. Publish it before the release.
- **Scopes:** `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`.

**Supabase Dashboard → Authentication → Providers → Google**: enabled, with the
same client ID and secret. The secret is stored there and must not be copied into
the repository.

**Supabase Dashboard → Authentication → URL Configuration**: the production
origin's `/oauth/callback` must be on the allow list (section 5).

Sign-in and sign-up are the same flow. Supabase creates the account the first time
a Google user signs in, as long as new sign-ups are allowed. An existing account
with the same confirmed email address is linked to the Google identity.

Real Google sign-in has not been exercised against the real project from the
release environment (section 10).

**Apple.** The login page contains a **Continue with Apple** button that starts
the same flow with the Apple provider, but it is hidden for the first release:
the provider is disabled and the flow was not tested. Set
`APPLE_SIGN_IN_ENABLED` to `true` in `frontend/src/Login.tsx` to show it, and
enable the Apple provider in Supabase with credentials from an Apple Developer
account. The callback message for a disabled provider still says "Google
sign-in is not enabled".

## 7. Nmap installation requirements

Nmap is needed only for real scans (`POST /scans/real`). Demo scans do not use it.

- **Debian/Ubuntu:** `sudo apt-get install nmap`
- **Fedora/RHEL:** `sudo dnf install nmap`
- **Windows:** the official installer, which adds Nmap to the `PATH`. The backend
  also looks for `C:\Program Files (x86)\Nmap\nmap.exe` when `nmap` is not on the
  `PATH`.

Verify it as the user that runs the API:

```bash
nmap --version
```

The scan command is `nmap -sT -T3 --top-ports 100 -oX - <ip>` with a 90-second
timeout. `--top-ports` needs the `nmap-services` data file that ships with the
packages; a bare binary without its data files fails with
`Unable to find nmap-services!`.

Failure messages recorded on the job:

| Message | Meaning |
|---|---|
| `Nmap was not found. Install Nmap or configure its PATH.` | No `nmap` on the `PATH` and no Windows installation at the default location |
| `Could not start Nmap. Check its installation path.` | The binary was found but could not be started (for example permissions) |
| `Nmap scan timed out.` | The scan took longer than 90 seconds |

Real scans are restricted to `127.0.0.1` and `::1`; any other target is refused
with `403`. The API scans the host it runs on.

### Remote deployment and private networks

A hosted API, for example a Render container, scans **its own** loopback
interface and nothing else. It cannot reach a device on your private network:
private addresses (`192.168.0.0/16`, `10.0.0.0/8`, `172.16.0.0/12`) are not
routed from the internet, and the container has no route to your LAN. So a
deployment on Render can never scan your router, your laptop or a server at
home; `POST /scans/real` there only scans the container itself.

This restriction is deliberate and stays. Target validation is checked in the
route and again in the worker, and nothing in this release weakens it or
exposes the scanner to arbitrary networks. Opening the scanner to other targets
would turn a hosted API into a scanning service for third parties, and every
target would need the owner's permission.

Scanning a private network would be a **separate architectural enhancement**:
an authorised local scanning agent that you install and run on that network.
The agent would carry the scan logic and Nmap, accept only scans you
authorised, and report the results back to the API. It is not designed, built
or scheduled in this release. It would be its own component, with its own
authentication, update and permission model, and it would not change the
hosted scanner's target validation.

## 8. Single-process background jobs

A scan job is executed by a FastAPI background task inside the API process that
received the request. There is no external queue and no worker process.

Consequences for deployment:

- Run exactly **one** API process. With several workers or replicas, a job is
  executed only by the process that created it; the others never see it.
- A job that still says `running` 15 minutes after it started, or `queued` 15
  minutes after it was created, is treated as orphaned. The next request that
  lists it, or the next scan its owner starts, marks it `failed` with
  `The scan worker stopped before this job finished.` or
  `The scan was queued but never started.` A finished job is never changed. A
  scan takes at most 90 seconds, so this never fails a scan that is still
  working. A job without a usable timestamp is left alone.
- Restarting the API while a job is running loses that job in the same way.
- The caller's access token is held in memory for the duration of the scan (up to
  90 seconds for Nmap). Tokens are valid for one hour.
- The job row is created as `queued`, then the worker writes `running`, and
  finally `completed` with the scan, or `failed` with the reason.

A durable queue is listed under *Future Improvements* in the README.

### Scan limits

`POST /scans/demo` and `POST /scans/real` are limited per signed-in user. A
request over a limit is answered with `429`, a `Retry-After` header and a short
explanation, and no job is created.

| Limit | Value | Message |
|---|---|---|
| Scan requests per user | 10 per 60 seconds | `Too many scan requests. …` |
| Active scans per user (`queued` or `running`) | 2 | `You already have 2 scans in progress. …` |
| The same scan while one is active | not allowed | `An identical scan is already in progress. …` |
| Active scans in the process, all users | 8 | `The scanner is busy with other scans. …` |

A request that never reaches the queue (a target that is not loopback, an
unknown project) does not count towards the rate limit, so ordinary loopback
testing is not restricted by it. Stale jobs are failed before the active count
is taken, so an orphaned job cannot keep its owner from starting scans. The
limits are defined in `backend/app/scan_limits.py`.

With more than one API instance:

- the request rate is counted per instance, so N instances accept up to N times
  the requests per window;
- the process-wide cap is per instance as well;
- the per-user cap is read from the `jobs` table, so it is shared, but two
  instances can accept the last free slot at the same moment.

Exact limits across instances would need a shared store or a database function;
neither is used. The limits also cover only these two endpoints: reads, report
downloads and project writes are not rate limited by the API. A user can write
rows straight to the `jobs` table through Supabase's REST API with their own
token; that bypasses these limits, but it can only change their own account's
active count.

## 9. Known limitations

- **Single process** for background jobs and scan limits (section 8).
- **Loopback only** for real scans; a hosted API cannot scan a private network
  (section 7). Demo findings are sample data.
- **Rule-based risk engine.** The highest risk score is 4. The dashboard's risk
  index is computed in the frontend; the API has no aggregate.
- **Rate limiting covers scan creation only.** `POST /scans/demo` and
  `POST /scans/real` are limited per user (section 8). Reads, report downloads
  and project writes are not rate limited by the API; only Supabase's own auth
  rate limits apply to sign-in.
- **CSV formula injection** is mitigated: a text cell that starts with `=`, `+`,
  `-` or `@`, after whitespace and control characters, is written with a leading
  apostrophe so spreadsheet software treats it as text. Numbers are unchanged.
- **Fixed error messages.** The report and project endpoints do not return the
  cause of a failure; it is in the server log. The other endpoints relay the
  message Supabase returned, which can name tables and columns.
- **Transitive Python dependencies are not pinned.** The direct dependencies are
  pinned in `requirements.txt` (section 3).
- **Jobs page polling.** The list refreshes every 3 seconds while a job is active
  and every 10 seconds while nothing is active, per visible tab. It does not use
  Supabase Realtime.
- **Unused code and dependencies.** `frontend/src/Header.tsx`,
  `frontend/src/Sidebar.tsx` and `frontend/src/Pages.tsx` are not imported.
  `passlib[bcrypt]` and `supabase` in `requirements.txt` are not imported by the
  backend, the script or the tests. `tests/test_jwt_verification.py` holds a
  truncated, unused RSA key string. Nothing was removed.
- **Cosmetic gaps in the interface.** `row__error` and `row__progress` (Jobs
  page), `field--grow` and `toolbar__group--grow` (Projects page) are used
  without a matching CSS rule, so those elements fall back to the browser's
  default styling. Eleven CSS class names are no longer referenced by any
  component in use. Nothing was changed.
- **Verification gap.** Real Supabase sign-in, real Google sign-in and the
  application-level end-to-end script have not been run against the real project
  from the release environment, which has no outbound network access. Row level
  security isolation between two real users was verified by SQL on the real
  database, and the real Nmap workflow was verified against loopback with a local
  authentication stand-in. The active-job query behind the scan limits (section
  8) was checked on the real database with a read-only SQL equivalent; the
  PostgREST request itself has not been sent to the real project. See
  `docs/RELEASE_READINESS.md`, section 9, for that procedure.

## 10. Pre-release checklist

- [ ] Run `scripts/supabase_e2e_test.py` against the real project with two test
      accounts; all checks must pass.
- [ ] Sign in with Google on the production origin, reload, and sign out.
- [x] Apple sign-in: the button is hidden for the first release
      (`APPLE_SIGN_IN_ENABLED` in `frontend/src/Login.tsx`); enable the Apple
      provider and test the flow before setting it to `true`.
- [ ] Request a password reset and confirm the email lands on
      `<origin>/reset-confirm`.
- [ ] Create a project, run a demo scan and a real scan, download the CSV and the
      PDF.
- [ ] Confirm that a second account cannot see the first account's rows.
- [ ] Confirm `/oauth/callback` and `/reset-confirm` load the application.
- [ ] Confirm Nmap is installed for the API user (`nmap --version`).
- [ ] Confirm the API runs as a single process.
- [ ] Confirm the Supabase Site URL and redirect URLs (section 5).
- [ ] Confirm the Google origins and redirect URI (section 6).
- [x] Python dependencies pinned in `requirements.txt`; build command on
      Python 3.11: `python -m venv .venv` then
      `.venv/bin/python -m pip install -r requirements.txt`.

## 11. Recovering this release candidate

The release candidate is committed on branch `arena/e57bb86c-securescope`.
`83058e1` holds the backend-availability work, `8e2a031` the profile menu,
Settings and Leon AI, and one follow-up commit on top of them corrects the Leon
sharing choices and this guide. `main` is at `4eca8d5` and was not changed; the
annotated tag `v1.6.0-rc.1` is on `e3a48e7`. The two newest commits were not
pushed: they exist in the working copy only.

To recover or deploy the candidate, check out the branch, review `git log` and
`git status`, and tag the commit you are deploying.
