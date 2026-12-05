# Production deployment guide

SecureScope AI 1.6.0 is released on `main` and tagged `v1.6.0`. A hosted
instance is configured: Vercel serves the frontend at
`https://securescope-delta.vercel.app`, and `frontend/vercel.json` forwards
`/api`, `/scans`, `/jobs` and `/health` to the API on Render at
`https://securescope-api-et4p.onrender.com`, so the browser makes same-origin
requests and CORS does not apply (sections 3 and 4). When this guide was
reviewed on 2026-12-05 the frontend answered with the sign-in page and the API
answered on `/` and `/health`. This guide does not record which commit the
hosted instance runs, which environment values it has, or the result of any
check in section 10.

The connected Supabase project has the changes of the two
`supabase/migrations/20261203*` files applied outside its migration history
(section 5); no other change to a production setting is recorded here. Every
value below is a placeholder.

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
| `SUPABASE_JWKS` | no | Replaces the signing keys fetched from Supabase. Used by the tests; leave unset in production or a key rotation will not be picked up. |

#### Leon AI (optional, backend only)

Leon is the assistant behind **Leon AI** in the application. It is off until it
has an address and a model. Until then `GET /api/leon/status` reports
`configured: false` with a setup message, `POST /api/leon/chat` answers `503`,
and no data is sent to any AI provider. `LEON_PROVIDER` says which provider is
configured: `ollama` for a local Ollama server, `groq` for Groq, or `auto` (the
default) when the provider is worked out from the address, as in earlier
versions. An unknown value leaves Leon off and the setup message says so.

The backend calls one OpenAI-compatible endpoint, `POST
{LEON_API_BASE_URL}/chat/completions`, whatever the provider. Every variable
below is read by the backend only: none of them is embedded in the frontend
bundle, and the API never returns the key or the provider's address to the
browser. Setting them on a production host changes its configuration and
**needs approval**.

| Variable | Required | Purpose |
|---|---|---|
| `LEON_PROVIDER` | no | `ollama`, `groq` or `auto`. `auto` (unset) keeps the earlier behaviour: `api.groq.com` is Groq, any other address is a generic hosted or local provider. With `ollama`, the two variables below fall back to Ollama's own defaults. |
| `LEON_API_BASE_URL` | yes, except for `ollama` | Base address of the OpenAI-compatible API, without `/chat/completions`. Must start with `http://` or `https://`. With `LEON_PROVIDER=ollama` and nothing set: `http://127.0.0.1:11434/v1`. |
| `LEON_MODEL` | yes, except for `ollama` | Model id the provider should use. Take it from the provider's current model list; do not copy an old name. With `LEON_PROVIDER=ollama` and nothing set: `llama3.2:3b`. |
| `LEON_API_KEY` | for a hosted provider | Sent as `Authorization: Bearer …`. Leave unset for Ollama, which needs none: no header is sent when it is empty. Keep it in the host's secret store and never commit it. |
| `LEON_PROVIDER_LABEL` | no | Name shown to users. Without it users see `Ollama (Local)` for Ollama, `Groq` for Groq, `Local model` for another local address or `Hosted provider` otherwise. The provider's address is never shown. |
| `LEON_EXTERNAL` | no | `1` or `true` when data sent to the provider leaves the deployment, `0` or `false` when it does not. By default a local address counts as inside and anything else as outside. |
| `LEON_TIMEOUT_SECONDS` | no | Seconds allowed for one provider call. Default 30, clamped to 1–100. |
| `LEON_MAX_OUTPUT_TOKENS` | no | Tokens the model may generate for one answer. Default 4096, clamped to 100–8192. Reasoning models such as OpenAI's gpt-oss on Groq think before they answer and the thinking tokens count towards this limit. |
| `LEON_MAX_MESSAGE_CHARS` | no | Longest question a user may send. Default 4000, clamped to 100–20000. |
| `LEON_MAX_REQUEST_BYTES` | no | Largest request body accepted. Default 16384, clamped to 1024–262144. |
| `LEON_MAX_CONTEXT_CHARS` | no | Longest SecureScope summary added to a question. Default 6000, clamped to 500–50000. |
| `LEON_MAX_HISTORY_MESSAGES` | no | Earlier messages sent along with a question. Default 12, clamped to 0–50. |
| `LEON_RATE_LIMIT_PER_MINUTE` | no | Questions per user per minute. Default 20, clamped to 1–1000. |

**Groq.** The OpenAI-compatible address is `https://api.groq.com/openai/v1`,
with the API key sent as a bearer token; keys are created at
https://console.groq.com/keys. SecureScope does not choose or hardcode a model.
Before you set `LEON_MODEL`, look the model id up in Groq's official model list
(https://console.groq.com/docs/models) and confirm that the account may use it
without a payment method. Checked on 2026-12-04: `openai/gpt-oss-120b` was
listed under Groq's production models (131,072-token context, up to 65,536
output tokens), and the rate-limit page
(https://console.groq.com/docs/rate-limits) listed 30 requests per minute, 1,000
requests per day, 8,000 tokens per minute and 200,000 tokens per day for it.
That page's wording about which plan the table belongs to is ambiguous, so read
the account's own limits at https://console.groq.com/settings/limits before you
rely on them. A listing can change at any time, so verify it again when you
configure the deployment. No request has been sent to Groq from this project.

The adapter sends `model`, `messages` (system, user and assistant roles),
`temperature` 0.2, `max_tokens` and `stream: false`, all of which Groq
documents; `max_tokens` is marked deprecated in favour of
`max_completion_tokens` but is still accepted. For `openai/gpt-oss-120b` and
`openai/gpt-oss-20b`, the two models for which Groq documents
`reasoning_effort`, it also sends `reasoning_format: hidden` and
`reasoning_effort: low`, so the answer text holds the final answer only and the
reasoning stays short; any other model receives the plain request. Groq answers `400` to `messages[].name`,
`logprobs`, `logit_bias`, `top_logprobs` and `n` other than 1; the adapter
sends none of them. The limits are per organization. When one is exceeded Groq
answers `429`, the user is told to wait, and nothing is stored. The
tokens-per-minute limit counts the question, the conversation, any scan summary
and the answer together, so a lower `LEON_MAX_OUTPUT_TOKENS` leaves more room
for the rest.

Groq's Services Agreement says that what is sent and generated is not used to
train or fine-tune models unless the customer gives permission, and its data
page (https://console.groq.com/docs/your-data) says inference requests are not
retained by default but may be logged for up to 30 days for reliability and
abuse monitoring unless Zero Data Retention is switched on. Settings → Privacy
and the Leon AI page describe this next to the two sharing switches and link
Groq's data page, Services Agreement, Acceptable Use & Responsible AI Policy
and privacy policy.

**Ollama (local).** Ollama serves an OpenAI-compatible API on the computer it
runs on: base address `http://127.0.0.1:11434/v1`, endpoint
`/chat/completions`. It needs no API key; with `LEON_API_KEY` empty Leon sends
no `Authorization` header. `LEON_PROVIDER=ollama` supplies that address and
the model `llama3.2:3b` when `LEON_API_BASE_URL` and `LEON_MODEL` are not set,
and names the provider `Ollama (Local)`; both variables can be set to use
another machine or another model. Ollama accepts the parameters the adapter
sends (`model`, `messages`, `temperature`, `max_tokens`, `stream`). Checked on
2026-12-04 against Ollama's OpenAI-compatibility page
(https://docs.ollama.com/api/openai-compatibility) and the server's source: a
model that is not installed is answered with `404`, which Leon reports as
"the model is missing" with the `ollama pull` command to run. Leon makes one
request, to the configured address, and has no fallback provider: a local
failure is never answered by a hosted model.

The Ollama application must be running for Leon to use it. With Ollama
stopped the connection is refused, and Leon answers `502` with a message that
says so. The Privacy information on the Leon page and under Settings → Privacy
then says that the model runs locally, that requests are not intentionally sent
to an external AI provider, and that sign-in and the database still use the
configured Supabase services. A model whose name ends in `:cloud` is run by
Ollama's servers even when the address is local, so use a model downloaded to
the machine when the request must stay on it. The first question after a start
can take longer while the model loads; `LEON_TIMEOUT_SECONDS` (up to 100)
gives it more time, and a lower `LEON_MAX_OUTPUT_TOKENS` (for example 1024)
keeps answers short on a computer without a GPU.

##### Ollama on Windows, with the backend on the same PC

Render cannot reach Ollama on a Windows PC through `127.0.0.1`: that address
means "this computer" for whoever makes the request, so a backend on Render
would look for Ollama on Render's own machine. Local Ollama testing therefore
needs the backend running on the same PC.

1. Install Ollama from https://ollama.com/download/windows.
2. Open PowerShell.
3. Download the model:

   ```powershell
   ollama pull llama3.2:3b
   ```

4. Verify Ollama:

   ```powershell
   ollama list
   ```

5. Start the model:

   ```powershell
   ollama run llama3.2:3b
   ```

6. Configure the backend `.env` in the project root with the Ollama settings:

   ```
   LEON_PROVIDER=ollama
   LEON_API_BASE_URL=http://127.0.0.1:11434/v1
   LEON_MODEL=llama3.2:3b
   LEON_API_KEY=
   LEON_PROVIDER_LABEL=Ollama (Local)
   LEON_EXTERNAL=false
   ```

   `LEON_PROVIDER=ollama` on its own gives the same address and model; the
   other lines are written out so they can be changed. Keep the Supabase
   variables already in `.env`: sign-in and the database still need them.

7. Restart FastAPI from the project root, with the virtual environment active:

   ```powershell
   .\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```

8. Sign in to SecureScope and test Leon. Run the frontend on the same PC
   (`cd frontend`, `npm run dev`, then open http://localhost:5173): the dev
   server forwards `/api` to `http://127.0.0.1:8000`. On the Leon page, turn on
   "Send my chat messages and conversation history to the AI provider" and ask
   a question. Privacy information should show "Local model (Ollama)".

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
   was tested with (Python 3.11.2). `requirements-dev.txt` installs the same
   packages plus `pytest`, the PostgreSQL driver and a temporary PostgreSQL
   server that `tests/db_rls` uses; none of the three is needed to run the API.
   `fastapi` and `uvicorn` at those versions require Python 3.11 or newer, so
   3.10 is no longer enough. Transitive
   dependencies are not pinned: a fresh install can resolve slightly different
   versions of them, so record the exact build command and, when a build has to
   be repeatable, the output of `pip freeze`.

   One transitive dependency is constrained: `opentelemetry-api>=1.44.0,<1.46`.
   FastAPI 0.165.1 requires `opentelemetry-api>=1.44.0` with no upper bound and
   calls its `get_logger` with positional arguments. `1.46.0` made those
   arguments keyword-only, so with it every request fails with
   `TypeError: get_logger() takes 1 positional argument but 3 positional
   arguments …`. Reproduced on 2026-12-04 in a clean environment, on a minimal
   FastAPI app and on this API: `1.46.0` fails, and `1.44.0`, `1.45.0`, `1.45.1`,
   `1.45.2` and `1.45.3` all answer `GET /health` with `200`. No other package
   was changed. Remove the constraint only after a newer FastAPI that works with
   the newer `opentelemetry-api` has been tested.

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
- Leon logs a provider failure as `Leon provider failure for user <id>: <status
  or a fixed reason>` and a provider rate limit as `Leon provider rate limit
  for user <id>`. The question, the answer, the provider's address and the key
  are never written to the log. `httpx` logs `HTTP Request: POST <url>` at
  `INFO` on its own logger; uvicorn's default configuration leaves the root
  logger at `WARNING`, so that line is not printed unless the root level is
  lowered.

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

| Setting | Development value (2026-12-04 snapshot) | Production value |
|---|---|---|
| Site URL | `http://localhost:5173/` | `https://<production-origin>` |
| Redirect URLs | `http://localhost:5173/**` | `https://<production-origin>/oauth/callback` and `https://<production-origin>/reset-confirm` |

The development column is a historical snapshot of what the connected project
had on 2026-12-04. The project's settings were read again, read-only, on
2026-12-05: the Site URL is the production origin and the Redirect URLs are
`<production-origin>/oauth/callback`, `<production-origin>/reset-confirm` and
`http://localhost:5173/**`. Check the values in the Supabase dashboard before
relying on them.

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
- **Rate limiting covers scan creation and Leon chat only.** `POST /scans/demo`
  and `POST /scans/real` are limited per user: 10 requests per 60 seconds, 2
  active scans per user, no identical scan while one is active, and 8 active
  scans per process (section 8). `POST /api/leon/chat` is limited to
  `LEON_RATE_LIMIT_PER_MINUTE` questions per user per minute, 20 by default
  (section 2); its `429` can also be the AI provider's own limit. No other
  endpoint is rate limited by the API: not the public `/` and `/health`, nor
  scan, finding, job and project reads and writes, report downloads, or the
  Leon status, conversation and consent routes. Sign-in does not pass through
  this API: it goes from the browser to Supabase Auth. Both request counters
  live in the API process, so several instances would each count their own.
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
- **Unused code.** `frontend/src/Header.tsx`, `frontend/src/Sidebar.tsx` and
  `frontend/src/Pages.tsx` are not imported. `tests/unit/test_jwt_verification.py`
  holds a truncated, unused RSA key string. Nothing was removed.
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

## 11. Recovering this release

Release 1.6.0 is on `main`: pull request #1 merged the branch
`arena/e57bb86c-securescope` into `main` on 2026-12-05. `83058e1` holds the
backend-availability work and `8e2a031` the profile menu, Settings and Leon AI.
The commits after them include the Leon consent changes, the Groq and Ollama
provider support, the Leon page changes, the security audit of 2026-12-05, and
the database baseline migration, the test suites, the move to PyJWT, the
removal of unused packages and legacy modules, the GitHub Actions workflow and
Dependabot. `main` is at the merge commit `358cd76`. The annotated tags on the
remote are `v1.6.0` on `358cd76` and `v1.6.0-rc.1` on `e3a48e7`. `git log` on
`main` is the full history.

To recover or deploy this release, check out the tag `v1.6.0`, or `main` at
`358cd76`, and review `git log` and `git status`. Vercel's production branch is
`main` and its root directory is `frontend`; the backend image for Render is
built from the `Dockerfile`. The commit the hosted instance runs is not
recorded in this guide, so check it against `main` before relying on this
document for that deployment.
