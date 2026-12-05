# API

The API is a FastAPI application in `backend/app`. This document lists every route it registers, as read from the source on 2026-12-05. There are 26 distinct endpoints, plus the three documentation routes that FastAPI adds.

## Contents

- [Base URL and transport](#base-url-and-transport)
- [Authentication](#authentication)
- [Conventions](#conventions)
- [Status codes](#status-codes)
- [Public endpoints](#public-endpoints)
- [Scans](#scans)
- [Findings](#findings)
- [Reports](#reports)
- [Jobs](#jobs)
- [Projects](#projects)
- [Leon](#leon)
- [Data shapes](#data-shapes)
- [What the API does not provide](#what-the-api-does-not-provide)

## Base URL and transport

| Environment | How the browser reaches the API |
| --- | --- |
| Development | The Vite dev server forwards `/api`, `/scans`, `/jobs` and `/health` to `http://127.0.0.1:8000`, or to `VITE_DEV_API_TARGET` |
| Production | Vercel forwards the same paths to `https://securescope-api-et4p.onrender.com` |
| Direct | `http://127.0.0.1:8000` when the backend runs locally |

The frontend calls the API on its own origin unless `VITE_API_BASE_URL` is set at build time. The API's CORS list contains four localhost origins, so a browser request from any other origin is refused.

## Authentication

Every endpoint except `GET /` and `GET /health` requires a Supabase access token:

```http
Authorization: Bearer <access token>
```

The token is verified against the project's JWK set. A missing header, an invalid token or a token without a subject is answered with `401`. Signing keys that cannot be loaded are answered with `503`, so that a server-side outage is not treated as a rejected token.

The API sets no cookies. There is no separate API key and no session endpoint; the token comes from Supabase Auth in the browser.

## Conventions

- **Bodies.** Requests with a body send JSON. Responses are JSON, except the two report routes and `204` answers.
- **Errors.** An error body is `{"detail": "<message>"}`. A validation failure is `422` with `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}`.
- **Trailing slashes.** The collection routes answer with and without a trailing slash. Neither spelling is redirected.
- **Identifiers.** The live schema uses `uuid` for every id. The API does not validate the format of an id it receives.
- **Timestamps.** ISO 8601 strings with a time zone, as PostgREST returns them.
- **Ordering.** Scans and jobs are returned newest first (`created_at` descending, then `id`). Projects are returned by name.
- **Limits.** List routes return at most 100 rows unless stated otherwise. The scan list accepts `limit` from 1 to 500.
- **Ownership.** A row hidden by row level security is reported as `404`. A row that is visible but refused by the API's ownership check is reported as `403`.

## Status codes

| Code | Meaning |
| --- | --- |
| `200` | Success |
| `201` | Project created |
| `202` | Scan queued; the body is the job |
| `204` | Deleted, or Leon conversation cleared |
| `400` | Invalid target, no supported field to update, or a project write that failed |
| `401` | Not authenticated |
| `403` | Ownership check failed, target is not loopback, or Leon chat consent is off |
| `404` | Row not found or not visible, finding index out of range, or unknown consent purpose |
| `409` | Relayed from Supabase |
| `413` | Leon request body larger than the limit |
| `422` | Request body failed validation |
| `429` | Rate limit; the response carries `Retry-After` |
| `500` | Supabase is not configured, or a report could not be generated |
| `502` | Supabase could not be reached or answered unexpectedly; Leon provider failure, with a `code` field |
| `503` | Signing keys unavailable; Leon not configured |

## Public endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/` | None | Welcome response: `{"project": "SecureScope AI", "message": "...", "status": "running"}` |
| GET | `/health` | None | Health check: `{"status": "healthy"}` |
| GET | `/docs`, `/redoc`, `/openapi.json` | None | FastAPI's interactive documentation and schema |

The health check reports only that the API process answered. It does not check Supabase, Nmap or the AI provider.

## Scans

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/scans/` | Bearer | List the caller's scans |
| GET | `/scans/{scan_id}` | Bearer | Read one scan |
| POST | `/scans/demo` | Bearer | Queue a demo assessment |
| POST | `/scans/real` | Bearer | Queue a real scan of the local machine |
| PATCH | `/scans/{scan_id}` | Bearer | Change the target or the project of a scan |
| DELETE | `/scans/{scan_id}` | Bearer | Delete a scan and the jobs that produced it |

### GET /scans/

| Query parameter | Type | Required | Notes |
| --- | --- | --- | --- |
| `project_id` | string | No | Return only scans attached to this project |
| `limit` | integer | No | 1 to 500; default 100 |

Returns an array of [scan](#scan) objects, newest first, filtered to the caller's rows.

### GET /scans/{scan_id}

Returns one [scan](#scan). `404` `Scan not found` when the row is not visible to the caller; `403` `Forbidden` when the API's check refuses it.

### POST /scans/demo

Queues a job that stores the two sample findings. The body is optional.

```json
{ "project_id": null }
```

| Code | Body | Meaning |
| --- | --- | --- |
| `202` | [job](#job) | Queued |
| `404` | `Project not found` | The project does not exist or is not visible |
| `403` | `Forbidden` | The project belongs to another user |
| `429` | `Too many scan requests. …`, `You already have 2 scans in progress. …`, `An identical scan is already in progress. …` or `The scanner is busy with other scans. …` | A scan limit was reached; no job was created |

### POST /scans/real

Queues a job that runs Nmap against a loopback address.

```json
{ "target": "127.0.0.1", "project_id": null }
```

| Code | Body | Meaning |
| --- | --- | --- |
| `202` | [job](#job) | Queued |
| `400` | `Invalid target: Target must be a valid IP address.` | The target is not an IP address |
| `403` | `Real scans are restricted to 127.0.0.1 or ::1.` | The target is a valid address but not loopback |
| `404`, `403` | As for the demo route | Project problem |
| `429` | As for the demo route | Scan limit |

### PATCH /scans/{scan_id}

```json
{ "target": "127.0.0.1", "project_id": "00000000-0000-4000-8000-000000000010" }
```

Both fields are optional, and at least one must be present. `target` is 1 to 255 characters. Returns the updated [scan](#scan). `400` `No supported fields to update.` when the body has neither field.

### DELETE /scans/{scan_id}

Deletes the jobs that reference the scan, then the scan. Returns `204` with no body.

## Findings

Findings are stored inside the scan row. They are addressed through the scan.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/scans/{scan_id}/findings/` | Bearer | List the findings of a scan |
| GET | `/scans/{scan_id}/findings/{finding_idx}` | Bearer | Read one finding by its zero-based index |

The list returns an array of [finding](#finding) objects. The single-finding route returns `404` `Finding not found` when the index is negative or not less than the number of findings. Both routes apply the scan ownership check.

## Reports

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/scans/{scan_id}/report.csv` | Bearer | Download a CSV report |
| GET | `/scans/{scan_id}/report.pdf` | Bearer | Download a PDF report |

| Response | Value |
| --- | --- |
| `Content-Type` | `text/csv` or `application/pdf` |
| `Content-Disposition` | `attachment; filename="securescope-report-<scan id>.csv"` or `.pdf` |
| `404` | `Scan not found.` |
| `403` | `Forbidden` |
| `500` | `Could not generate the report. Please try again.` |

The CSV columns are `Target`, `Port`, `Service`, `Risk Level`, `Risk Score`, `Reasons`. Reports are generated on request and are not stored.

## Jobs

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/jobs/` | Bearer | List the caller's jobs |
| GET | `/jobs/{job_id}` | Bearer | Read one job |
| GET | `/jobs/status/{job_id}` | Bearer | Compact status of one job |
| DELETE | `/jobs/{job_id}` | Bearer | Delete a job |

- The list returns [job](#job) objects, newest first.
- Reading a job applies the stale check: a job that has been `queued` or `running` for more than 15 minutes is written as `failed` with `The scan was queued but never started.` or `The scan worker stopped before this job finished.`
- `GET /jobs/status/{job_id}` returns only:

  ```json
  {
    "job_id": "00000000-0000-4000-8000-000000000020",
    "status": "completed",
    "scan_id": "00000000-0000-4000-8000-000000000001",
    "error": null,
    "started_at": "2026-12-05T10:00:02.000000+00:00",
    "finished_at": "2026-12-05T10:00:03.000000+00:00"
  }
  ```

- `403` on a job reads `Not authorized to view this job`; `404` reads `Job not found`.
- Deleting a job returns `204`. It does not delete the scan the job produced.

## Projects

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/projects/` | Bearer | List the caller's projects |
| POST | `/api/projects/` | Bearer | Create a project |
| GET | `/api/projects/{project_id}` | Bearer | Read one project |
| PATCH | `/api/projects/{project_id}` | Bearer | Rename a project |
| DELETE | `/api/projects/{project_id}` | Bearer | Delete a project |

### POST /api/projects/

```json
{ "name": "Home lab" }
```

`name` is required and is 1 to 120 characters after surrounding whitespace is removed. Returns `201` with the created [project](#project). Any other field in the body is ignored.

### PATCH /api/projects/{project_id}

The same body as create. Returns the updated [project](#project).

### Errors

| Code | Body |
| --- | --- |
| `404` | `Project not found.` |
| `403` | `Forbidden` |
| `400` | `Could not create the project. Please try again.` or `Could not update the project. Please try again.` |
| `422` | Validation failure |

Deleting a project returns `204`. Its scans and jobs are kept and their `project_id` becomes null.

## Leon

All Leon routes are under `/api/leon` and require a bearer token. The user id is the token subject; no route accepts a user id in the body or query.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/leon/status` | Whether Leon is configured, the caller's consent and the limits |
| GET | `/api/leon/conversation` | The caller's conversation, oldest first |
| DELETE | `/api/leon/conversation` | Clear the conversation; consent is unchanged |
| PUT | `/api/leon/consent/{purpose}` | Allow or stop one purpose |
| POST | `/api/leon/chat` | Ask one question |

### GET /api/leon/status

```json
{
  "configured": true,
  "setup_message": null,
  "provider": "Ollama (Local)",
  "model": "llama3.2:3b",
  "external": false,
  "provider_terms": "ollama",
  "consent": { "chat": false, "data": false },
  "limits": {
    "max_message_chars": 4000,
    "max_history_messages": 12,
    "max_context_chars": 6000,
    "requests_per_minute": 20,
    "timeout_seconds": 30
  }
}
```

When Leon is not configured, `configured` is `false`, `setup_message` explains what to set, and `provider`, `model` and `provider_terms` are null. The response never contains the provider's address or API key.

### PUT /api/leon/consent/{purpose}

`purpose` is `chat` or `data`.

```json
{ "consent": true }
```

Returns both flags as stored: `{"chat": true, "data": false}`. An unknown purpose is `404` `There is no such consent purpose.` A body with any other field is `422`.

### POST /api/leon/chat

```json
{ "message": "Explain the findings in my latest scan." }
```

Only `message` is accepted. A body with any other field is `422`.

| Code | Body | Meaning |
| --- | --- | --- |
| `200` | [Leon reply](#leon-reply) | Answered. `evidence` says what the answer was based on |
| `400` | `Enter a message for Leon.` or `Your message is too long. The limit is 4000 characters.` | The message is empty or too long |
| `403` | `Leon did not send your message to the AI provider. Turn on "Send my chat messages and conversation history to the AI provider" first.` | Chat consent is off. Nothing was sent, read or stored |
| `413` | `The request is too large. Shorten your message and try again.` | The body is over the limit |
| `429` | `Too many Leon requests. Please wait <n> seconds before asking again.` | Rate limit; `Retry-After` is set |
| `502` | `{"detail": "...", "code": "leon_provider_..."}` | The provider failed. Nothing was stored |
| `503` | The setup message | Leon is not configured |

The `code` of a `502` is one of `leon_provider_failed`, `leon_provider_unavailable`, `leon_provider_model_missing` or `leon_provider_timeout`. For Ollama the `detail` is a specific instruction; for any other provider it is a general message.

## Data shapes

The examples use placeholder identifiers.

### Scan

```json
{
  "id": "00000000-0000-4000-8000-000000000001",
  "owner_id": "00000000-0000-4000-8000-000000000002",
  "target": "127.0.0.1",
  "findings": [],
  "created_at": "2026-12-05T10:00:03.000000+00:00",
  "project_id": null,
  "summary": { "total_findings": 0, "high": 0, "medium": 0, "low": 0, "info": 0 }
}
```

### Finding

```json
{
  "port": 80,
  "service": "http",
  "risk_level": "LOW",
  "risk_score": 1,
  "reasons": ["Unencrypted web service may expose traffic"],
  "encrypted": false,
  "explanation": "HTTP traffic is generally unencrypted. ...",
  "remediation": "Use HTTPS with a valid certificate. ...",
  "priority": "P3"
}
```

`risk_level` is `HIGH`, `MEDIUM`, `LOW` or `INFO`. `risk_score` is 0 to 4. `priority` is `P1` to `P4`. The findings routes preserve any extra field the scanner or the database added.

### Job

```json
{
  "id": "00000000-0000-4000-8000-000000000020",
  "owner_id": "00000000-0000-4000-8000-000000000002",
  "status": "completed",
  "payload": null,
  "created_at": "2026-12-05T10:00:01.000000+00:00",
  "project_id": null,
  "scan_type": "real",
  "target": "127.0.0.1",
  "error": null,
  "started_at": "2026-12-05T10:00:02.000000+00:00",
  "finished_at": "2026-12-05T10:00:03.000000+00:00",
  "scan_id": "00000000-0000-4000-8000-000000000001"
}
```

`status` is `queued`, `running`, `completed` or `failed`. `scan_type` is `demo` or `real`. `payload` is a column of the table that the application never writes.

### Project

```json
{
  "id": "00000000-0000-4000-8000-000000000010",
  "owner_id": "00000000-0000-4000-8000-000000000002",
  "name": "Home lab",
  "created_at": "2026-12-05T09:00:00.000000+00:00"
}
```

### Leon message

```json
{
  "id": "6f1c1d2e3f4a4b5c6d7e8f9a0b1c2d3e",
  "role": "assistant",
  "content": "Your latest scan found ...",
  "created_at": "2026-12-05T10:05:00.000000+00:00",
  "evidence": "securescope",
  "scans": ["00000000-0000-4000-8000-000000000001"],
  "truncated": false
}
```

`role` is `user` or `assistant`. `evidence` is null for a question and one of `securescope`, `general`, `no_consent`, `unavailable`, `refusal` or `scope` for an answer. `scans` lists the scan ids included in the data summary, and `truncated` says whether that summary was cut short.

### Leon reply

```json
{
  "user_message": {},
  "reply": {},
  "evidence": "securescope",
  "scans": ["00000000-0000-4000-8000-000000000001"],
  "truncated": false
}
```

`user_message` and `reply` are [Leon messages](#leon-message).

## What the API does not provide

- No endpoint to create, list or change users. Supabase Auth handles that.
- No endpoint that scans an arbitrary address. Real scans accept loopback only.
- No endpoint that reads another user's data, and no admin endpoint.
- No pagination cursor. List routes take a limit only.
- No endpoint for findings other than reading them. Findings are written by the scan worker.
- No stored reports and no endpoint that lists report files.
- No WebSocket or server-sent event stream. Job progress is polled.
- No endpoint that changes Leon's provider configuration. That is read from the backend environment.
