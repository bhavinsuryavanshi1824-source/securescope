# Database

SecureScope AI stores its data in a Supabase PostgreSQL 17 database. This document describes the live schema, read with read-only queries on 2026-12-05, and how the application uses it. It also describes how the repository recreates that schema: the three files in `supabase/migrations/` build it on an empty database.

## Contents

- [Overview](#overview)
- [Entity relationship diagram](#entity-relationship-diagram)
- [Tables and columns](#tables-and-columns)
- [Relationships and ownership](#relationships-and-ownership)
- [Row level security](#row-level-security)
- [Indexes](#indexes)
- [Privileges](#privileges)
- [How the application uses the database](#how-the-application-uses-the-database)
- [JSON shapes](#json-shapes)
- [Migrations in the repository](#migrations-in-the-repository)
- [Setting up a new database](#setting-up-a-new-database)
- [Migration history of the live project](#migration-history-of-the-live-project)
- [Schema limitations](#schema-limitations)
- [Cross-owner references are possible](#cross-owner-references-are-possible)
- [How this document was verified](#how-this-document-was-verified)

## Overview

| Item | Value |
| --- | --- |
| Engine | PostgreSQL 17 (Supabase) |
| Application tables | `public.scans`, `public.jobs`, `public.projects` |
| Users | `auth.users`, managed by Supabase Auth |
| Access path | The API calls PostgREST over HTTPS with the caller's access token and the anon key |
| Row level security | Enabled on all three tables |
| Other objects | No views, functions, triggers or sequences in `public` |
| Leon | Adds no table; conversations and consent are kept in the API process |

There is no table for findings. Findings are a JSON array in `scans.findings`.

## Entity relationship diagram

```mermaid
erDiagram
    AUTH_USERS ||--o{ SCANS : owns
    AUTH_USERS ||--o{ JOBS : owns
    AUTH_USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ SCANS : groups
    PROJECTS ||--o{ JOBS : groups
    SCANS ||--o{ JOBS : produced_by

    SCANS {
        uuid id PK
        uuid owner_id FK
        text target
        jsonb findings
        timestamptz created_at
        uuid project_id FK
        jsonb summary
    }
    JOBS {
        uuid id PK
        uuid owner_id FK
        text status
        jsonb payload
        timestamptz created_at
        uuid project_id FK
        text scan_type
        text target
        text error
        timestamptz started_at
        timestamptz finished_at
        uuid scan_id FK
    }
    PROJECTS {
        uuid id PK
        uuid owner_id FK
        text name
        timestamptz created_at
    }
```

## Tables and columns

### `public.scans`

One row per completed assessment.

| Column | Type | Nullable | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | `uuid` | no | `gen_random_uuid()` | Primary key |
| `owner_id` | `uuid` | no | none | Foreign key to `auth.users(id)` |
| `target` | `text` | no | none | `demo-target` for a demo assessment; `127.0.0.1` or `::1` for a real scan |
| `findings` | `jsonb` | no | none | Array of finding objects, one per open port |
| `created_at` | `timestamptz` | yes | `now()` | Set by the database on insert |
| `project_id` | `uuid` | yes | none | Foreign key to `projects(id)`, `ON DELETE SET NULL` |
| `summary` | `jsonb` | yes | none | Counts by risk level |

### `public.jobs`

One row per attempt to produce a scan.

| Column | Type | Nullable | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | `uuid` | no | `gen_random_uuid()` | Primary key |
| `owner_id` | `uuid` | no | none | Foreign key to `auth.users(id)` |
| `status` | `text` | no | none | `queued`, `running`, `completed` or `failed`; the database does not constrain the value |
| `payload` | `jsonb` | yes | none | Part of the original table; the application never reads or writes it |
| `created_at` | `timestamptz` | yes | `now()` | Set by the database on insert |
| `project_id` | `uuid` | yes | none | Foreign key to `projects(id)`, `ON DELETE SET NULL` |
| `scan_type` | `text` | no | `'demo'` | `demo` or `real` |
| `target` | `text` | yes | none | `demo-target`, `127.0.0.1` or `::1` |
| `error` | `text` | yes | none | Failure reason, at most 500 characters |
| `started_at` | `timestamptz` | yes | none | Written when the worker starts |
| `finished_at` | `timestamptz` | yes | none | Written when the job completes or fails |
| `scan_id` | `uuid` | yes | none | Foreign key to `scans(id)`, `ON DELETE SET NULL`; set when the job completes |

### `public.projects`

| Column | Type | Nullable | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | `uuid` | no | `gen_random_uuid()` | Primary key |
| `owner_id` | `uuid` | no | none | Foreign key to `auth.users(id)` |
| `name` | `text` | no | none | The API limits it to 1 to 120 characters; the database does not |
| `created_at` | `timestamptz` | yes | `now()` | Set by the database on insert |

### Constraints

| Table | Constraint | Definition |
| --- | --- | --- |
| `scans` | `scans_pkey` | `PRIMARY KEY (id)` |
| `scans` | `scans_owner_id_fkey` | `FOREIGN KEY (owner_id) REFERENCES auth.users(id)` |
| `scans` | `scans_project_id_fkey` | `FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL` |
| `jobs` | `jobs_pkey` | `PRIMARY KEY (id)` |
| `jobs` | `jobs_owner_id_fkey` | `FOREIGN KEY (owner_id) REFERENCES auth.users(id)` |
| `jobs` | `jobs_project_id_fkey` | `FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL` |
| `jobs` | `jobs_scan_id_fkey` | `FOREIGN KEY (scan_id) REFERENCES scans(id) ON DELETE SET NULL` |
| `projects` | `projects_pkey` | `PRIMARY KEY (id)` |
| `projects` | `projects_owner_id_fkey` | `FOREIGN KEY (owner_id) REFERENCES auth.users(id)` |

There are no `CHECK` constraints and no `UNIQUE` constraints other than the primary keys.

## Relationships and ownership

- **Ownership.** Every row has an `owner_id` that references `auth.users(id)`. The API sets it from the `sub` claim of the verified access token when it inserts a row, and removes it from every update payload.
- **Project link.** `scans.project_id` and `jobs.project_id` are optional. Deleting a project sets the column to null in its scans and jobs; the rows are kept.
- **Job to scan.** `jobs.scan_id` is set when a job completes. It is nullable so that a job can exist before its scan, and it becomes null if the scan is deleted.
- **Deleting a scan.** The API first deletes the jobs that reference the scan, then the scan itself.
- **No cross-owner enforcement in the database.** Nothing prevents a row from referencing a project that belongs to another user. The API prevents it by resolving the project through an ownership check before the reference is stored. See [Cross-owner references are possible](#cross-owner-references-are-possible).

## Row level security

Row level security is enabled on `scans`, `jobs` and `projects`. It is not set to `FORCE`, so the table owner and the `service_role` role bypass it; the API connects as the caller's role and is subject to it.

### Helper functions

Both functions were read from the live database.

| Function | Definition |
| --- | --- |
| `auth.uid()` | The `sub` claim of the request's JWT, cast to `uuid` |
| `auth.role()` | The `role` claim of the request's JWT |

### Policies

All 18 policies are `PERMISSIVE`. For a given command a row is allowed when at least one policy for that command passes.

| Table | Policy | Command | Role | `USING` | `WITH CHECK` |
| --- | --- | --- | --- | --- | --- |
| `jobs` | `jobs_owner_select` | SELECT | `authenticated` | `owner_id = auth.uid()` | |
| `jobs` | `jobs_owner_insert` | INSERT | `authenticated` | | `owner_id = auth.uid()` |
| `jobs` | `jobs_owner_update` | UPDATE | `authenticated` | `owner_id = auth.uid()` | `owner_id = auth.uid()` |
| `jobs` | `jobs_owner_delete` | DELETE | `authenticated` | `owner_id = auth.uid()` | |
| `projects` | `projects_select_user` | SELECT | `public` | `owner_id = auth.uid()` | |
| `projects` | `projects_insert_user` | INSERT | `public` | | `owner_id = auth.uid()` |
| `projects` | `projects_update_user` | UPDATE | `public` | `owner_id = auth.uid()` | `owner_id = auth.uid()` |
| `projects` | `projects_delete_user` | DELETE | `public` | `owner_id = auth.uid()` | |
| `projects` | `projects_select_admin` | SELECT | `public` | `auth.role() = 'admin'` | |
| `projects` | `projects_insert_admin` | INSERT | `public` | | `auth.role() = 'admin'` |
| `projects` | `projects_update_admin` | UPDATE | `public` | `auth.role() = 'admin'` | `auth.role() = 'admin'` |
| `projects` | `projects_delete_admin` | DELETE | `public` | `auth.role() = 'admin'` | |
| `scans` | `owner_select` | SELECT | `public` | `owner_id = auth.uid()` | |
| `scans` | `scans_owner_insert` | INSERT | `authenticated` | | `owner_id = auth.uid()` |
| `scans` | `scans_update_user` | UPDATE | `public` | `owner_id = auth.uid()` | `owner_id = auth.uid()` |
| `scans` | `scans_delete_user` | DELETE | `public` | `owner_id = auth.uid()` | |
| `scans` | `scans_update_admin` | UPDATE | `public` | `auth.role() = 'admin'` | `auth.role() = 'admin'` |
| `scans` | `scans_delete_admin` | DELETE | `public` | `auth.role() = 'admin'` | |

### What these policies mean

The following was checked on an isolated PostgreSQL 16.2 server on 2026-12-05, with the migrations applied and the claims set the way PostgREST sets them. The tests are in `tests/db_rls/test_rls_policies.py`.

- **A signed-in user** sees, inserts, updates and deletes only rows whose `owner_id` equals the `sub` claim of their token. An insert or update that would set another owner is rejected by the `WITH CHECK` clause. A user cannot give their own row to somebody else.
- **Another signed-in user** reads no row of the first user. An update or a delete matches nothing, and an insert for the other owner is rejected.
- **A token without a subject** reads nothing.
- **The anonymous role** has table privileges but no policy that can be true: `auth.uid()` is null, so `owner_id = auth.uid()` is never true, and `auth.role()` is `anon`. It reads no rows and cannot insert.
- **`service_role` and the table owner** bypass the policies, because row level security is not forced. The application uses neither for user data.
- **An `admin` role claim reaches every project, and no scan or job of another user.** With the claim `role: admin`, the six `*_admin` policies allow a request to select, insert, update and delete every project. There is no admin `SELECT` policy on `scans` or `jobs`, so another user's scan or job is not visible, and the admin update and delete policies on `scans` match nothing. An admin claim cannot create a scan for another owner either, because `scans_owner_insert` is an owner policy.

### Why the admin policies grant nothing to an ordinary request

`auth.role()` returns the JWT's `role` claim, which Supabase sets to `authenticated` or `anon` for requests made with a user token. No ordinary token carries `admin`, so the condition is false. The API's own `admin` branch reads the same claim and is unreachable for the same reason.

A token that does carry `role: admin` cannot reach these policies through Supabase either, as far as this document can tell: PostgREST switches to the database role named in the `role` claim, and a Supabase project has no `admin` database role. That was not observed on a live project. The tests set the database role to `authenticated` and the claim to `admin` to show what the policies permit if such a claim ever reaches the database.

### What row level security does not prove

The policies were read from the live database, and isolation was checked there with read-only SQL and simulated claims on 2026-12-04. On 2026-12-05 the same policies were applied from this repository to an isolated PostgreSQL server and exercised with two users, an anonymous request, an admin claim and `service_role`. What has not been run is a request from one real account against another account's rows through Supabase's own PostgREST and Auth. `tests/hosted` does that and is skipped until a disposable project is configured; see [TESTING.md](TESTING.md).

## Indexes

| Table | Index | Definition |
| --- | --- | --- |
| `scans` | `scans_pkey` | `UNIQUE (id)` |
| `scans` | `scans_owner_id_idx` | `(owner_id)` |
| `scans` | `scans_project_id_idx` | `(project_id)` |
| `jobs` | `jobs_pkey` | `UNIQUE (id)` |
| `jobs` | `jobs_owner_id_idx` | `(owner_id)` |
| `jobs` | `jobs_project_id_idx` | `(project_id)` |
| `jobs` | `jobs_scan_id_idx` | `(scan_id)` |
| `projects` | `projects_pkey` | `UNIQUE (id)` |
| `projects` | `projects_owner_id_idx` | `(owner_id)` |

There is no index on `jobs.status`, although the scan limits filter on it.

## Privileges

The roles `anon` and `authenticated` hold `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `REFERENCES`, `TRIGGER` and `TRUNCATE` on all three tables. Row level security, not the grants, is what restricts rows. The `service_role` role holds the same privileges and bypasses row level security; the application does not use it for user data.

## How the application uses the database

Every query is a PostgREST request sent with the caller's access token. The functions are in `backend/app/supabase_client.py`.

| Function | Request | Used by |
| --- | --- | --- |
| `select_scans` | `GET /scans?order=created_at.desc,id.desc&limit=100`, plus `project_id=eq.<id>` when a project filter is given | Scan list, dashboard, Leon context |
| `select_scan` | `GET /scans?id=eq.<id>&limit=1` | Scan read, findings, reports, update and delete |
| `insert_scan` | `POST /scans` | The scan worker |
| `update_scan` | `PATCH /scans?id=eq.<id>` | Scan update |
| `delete_scan` | `DELETE /scans?id=eq.<id>` | Scan delete |
| `select_projects` | `GET /projects?order=name.asc&limit=100` | Project list, Leon context |
| `select_project` | `GET /projects?id=eq.<id>&limit=1` | Project read, rename, delete, and resolving a scan's project |
| `insert_project` | `POST /projects` | Project create |
| `update_project` | `PATCH /projects?id=eq.<id>` | Project rename |
| `delete_project` | `DELETE /projects?id=eq.<id>` | Project delete |
| `select_jobs` | `GET /jobs?order=created_at.desc,id.desc&limit=100` | Job list, Leon context |
| `select_active_jobs` | `GET /jobs?status=in.(queued,running)&order=created_at.desc,id.desc&limit=100&select=id,owner_id,scan_type,target,project_id,status,created_at,started_at` | Scan limits |
| `select_job` | `GET /jobs?id=eq.<id>&limit=1` | Job read and delete |
| `insert_job` | `POST /jobs` | Job creation |
| `update_job` | `PATCH /jobs?id=eq.<id>` | The worker and the stale-job check |
| `delete_job` | `DELETE /jobs?id=eq.<id>` | Job delete |
| `delete_jobs_for_scan` | `DELETE /jobs?scan_id=eq.<id>` | Scan delete |

Behaviour worth knowing:

- **Owner on insert.** `insert_scan`, `insert_job` and `insert_project` add `owner_id` from the verified token's `sub`.
- **Owner on update.** `update_scan` and `update_job` remove `owner_id` from the payload.
- **Limits.** List queries request at most 100 rows. The scan list route accepts a `limit` of 1 to 500.
- **No transactions.** Each function is one HTTP request. Deleting a scan is two requests: jobs first, then the scan.
- **No connection pool.** A new HTTP client is created for every call.
- **Second check in Python.** After a row is fetched, the route compares `owner_id` with the token subject; list routes filter the rows they return.

## JSON shapes

### `scans.findings`

An array with one object per open port. The fields are added by the scanner, the risk engine and the explanation module.

```json
[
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
  },
  {
    "port": 443,
    "service": "https",
    "risk_level": "INFO",
    "risk_score": 0,
    "reasons": ["No risk condition matched the current rules"],
    "encrypted": true,
    "explanation": "HTTPS normally protects web traffic in transit. ...",
    "remediation": "Verify the TLS configuration, certificate validity, ...",
    "priority": "P4"
  }
]
```

The two objects above are the complete output of a demo assessment. A real scan produces the same shape for each open port.

### `scans.summary`

```json
{ "total_findings": 2, "high": 0, "medium": 0, "low": 1, "info": 1 }
```

## Migrations in the repository

`supabase/migrations/` holds three files. Applied in filename order to an empty database, they build the schema described above.

| File | Purpose |
| --- | --- |
| `20261201000000_securescope_baseline_schema.sql` | Creates the three tables, the six indexes, row level security, the 18 policies and the table privileges |
| `20261203000000_securescope_app_schema.sql` | Aligns a database that already has the tables with the application |
| `20261203000100_securescope_rls_policies.sql` | Adds the owner policies that are missing |

### `20261201000000_securescope_baseline_schema.sql`

Added on 2026-12-05 so that a new Supabase project can be set up from this repository alone. It:

- creates `public.projects`, `public.scans` and `public.jobs` with the columns, defaults, primary keys and foreign keys of the live schema;
- creates the six indexes, each only when its column exists;
- enables row level security on the three tables, without `FORCE`;
- creates the 18 policies listed above, with the names, commands, roles and expressions of the live project, skipping any policy that already exists under the same name;
- grants `USAGE` on `public` and all seven table privileges on the three tables to `anon`, `authenticated` and `service_role`;
- reloads the PostgREST schema cache.

Every statement is guarded. On a database that already has these tables, columns, indexes and policies it creates nothing, alters no column, drops nothing and deletes no row. On a database built from the older baseline statements it creates no table, column, constraint or policy; the alignment file then adds the columns those tables lack, with their indexes. It does not create `auth.users`, which Supabase Auth owns.

### `20261203000000_securescope_app_schema.sql`

Aligns an existing database with the application. It:

- adds `scans.project_id` and `jobs.project_id`, typed like `projects.id`, with `ON DELETE SET NULL`;
- adds `scans.summary` and `scans.created_at` when they are missing;
- adds `jobs.scan_type`, `target`, `error`, `started_at`, `finished_at` and `created_at` when they are missing;
- adds `jobs.scan_id` when it is missing, or makes an existing column nullable;
- adds `projects.created_at` when it is missing;
- creates six indexes;
- reloads the PostgREST schema cache.

It raises an exception if `public.projects` or `public.scans` does not exist. It is safe to run again and drops nothing.

### `20261203000100_securescope_rls_policies.sql`

- Enables row level security on the three tables.
- For each table and command, creates one policy named `<table>_owner_<command>` for the `authenticated` role when no policy for that table and command already restricts rows to `owner_id = auth.uid()`.

It never drops, replaces or alters an existing policy. On the live database it created five policies: the four on `jobs` and `scans_owner_insert`.

## Setting up a new database

**The repository builds a new database on its own.** Apply the three files in `supabase/migrations/` in filename order, with `supabase db push` or by running each file in the SQL Editor.

On 2026-12-05 this was done on an isolated PostgreSQL 16.2 server with nothing but the Supabase parts the migrations depend on (the three API roles, `auth.users`, `auth.uid()`, `auth.role()` and the default privileges of `public`). The result was compared with the live schema read on the same day, and matched: the same columns, types, nullability, defaults, keys, indexes, row level security flags, policy definitions and table privileges. The same suite also confirms that applying the files a second time changes nothing, and that a database built from the older baseline statements ends up with the same schema. The tests are in `tests/db_rls/test_migrations.py`; see [TESTING.md](TESTING.md).

Two details follow from the original statements and are expected:

- the three `created_at` columns are nullable, because the live tables were created that way;
- seven owner policies keep their original names and the `public` role, as in the live project.

This has not been run on a Supabase project. The SQL uses nothing beyond standard PostgreSQL and the `auth` schema, but the first run on a new Supabase project should be checked against the tables in this document.

## Migration history of the live project

The live project's migration history holds six rows:

| Version | Name |
| --- | --- |
| `20261126141056` | `create_scans_table` |
| `20261126141249` | `policy_scans_select` |
| `20261127114514` | `create_projects_table` |
| `20261127114542` | `create_jobs_table` |
| `20261127114556` | `rls_projects` |
| `20261127114619` | `rls_scans_update_delete` |

The three files in `supabase/migrations/` are not in the history, although their changes are present in the database. Consequences:

- `supabase db push` against the live project would try to apply all three. Every statement in them is guarded and nothing is dropped, so re-applying is harmless, but it should not be the normal path. The baseline file was written so that it changes nothing on the live database, and `tests/db_rls/test_migrations.py` confirms that on a copy of the live schema.
- A new project, which has none of the six rows, gets the whole schema from the three files.

## Schema limitations

| Limitation | Effect |
| --- | --- |
| No `CHECK` constraints | `jobs.status`, port numbers, project name length and the shape of `findings` are validated by the API only. A direct PostgREST write with a user token can store other values. |
| `created_at` columns are nullable | Rows always receive the default. A row inserted with an explicit null has no timestamp, and the stale-job check leaves such a job alone. |
| `jobs.payload` is unused | A nullable column that the application neither reads nor writes. |
| Grants are broader than needed | The `anon` role holds full table privileges; row level security is the only thing that stops it. |
| Cross-owner references are possible | A direct PostgREST insert can attach a scan or job to another user's project id. The API prevents this by resolving the project first. |
| No index on `jobs.status` | The active-job query filters on status and then sorts; it is bounded by `limit=100`. |
| Findings are not queryable | Findings live in a JSON column, so they cannot be filtered or aggregated in the database. Reports and the dashboard load whole scans. |
| Findings size is unbounded | Nothing limits the number or size of findings in a scan, which affects report generation time and memory. |
| No audit trail | Rows are updated and deleted in place; there is no history of changes. |

## Cross-owner references are possible

`scans.project_id` and `jobs.project_id` are foreign keys to `projects(id)`. A foreign key checks that the project exists; it does not check who owns it, and no policy or trigger compares the two `owner_id` values. A signed-in user who sends a direct PostgREST request can therefore store a scan or a job that references another user's project id.

What this does and does not allow:

- **The row is still private.** The scan or job belongs to the user who created it, and the other user cannot read, change or delete it.
- **The project is not changed.** The reference is one-way; nothing is written to the other user's project.
- **Deleting the project** sets the reference to null, as for any project.

The API prevents the reference. Before a scan is queued or a scan is moved, `routers/scans.py` resolves the project with the caller's token and requires `owner_id` to equal the caller's subject, answering `404` when row level security hides the project and `403` when it does not. `tests/api_authz` covers both answers.

`tests/db_rls/test_rls_policies.py::test_a_scan_cannot_reference_another_users_project` is marked `xfail` for this limitation: it expects the insert to be refused, and will fail, and so be reported as an unexpected pass, once the database enforces it. Closing the gap needs a trigger or a policy that can see the project's owner; that is a schema change for the live project and has not been made.

## How this document was verified

| Fact | Method | Date |
| --- | --- | --- |
| Tables, columns, types, nullability, defaults | Read-only query of `information_schema.columns` | 2026-12-05 |
| Keys and foreign keys | Read-only query of `pg_constraint` | 2026-12-05 |
| Row level security flags | Read-only query of `pg_class` | 2026-12-05 |
| Policies | Read-only query of `pg_policies` | 2026-12-05 |
| `auth.uid()` and `auth.role()` definitions | Read-only query of `pg_proc` | 2026-12-05 |
| Indexes | Read-only query of `pg_indexes` | 2026-12-05 |
| Privileges | Read-only query of `information_schema.role_table_grants` | 2026-12-05 |
| Triggers | Read-only query of `information_schema.triggers`; none exist | 2026-12-05 |
| Migration history | Supabase migration list | 2026-12-05 |
| Application queries | Source review of `backend/app/supabase_client.py` and the routers | 2026-12-05 |
| The three migrations on an empty database | Applied to an isolated PostgreSQL 16.2 server and compared with the tables above; kept by `tests/db_rls/test_migrations.py` | 2026-12-05 |
| The policies with two users, an anonymous request, an admin claim and `service_role` | `tests/db_rls/test_rls_policies.py` on PostgreSQL 16.2 | 2026-12-05 |

Not verified: a request from one real account against another account's rows through Supabase's own PostgREST and Auth, and the execution of the three migrations on a Supabase project.
