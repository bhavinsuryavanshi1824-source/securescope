# Testing

This document describes the tests that exist, how to run them, what was recorded when they were last run, and what is not covered. Every result is labelled with the date it was recorded.

## Contents

- [What exists](#what-exists)
- [How the tests run without a live project](#how-the-tests-run-without-a-live-project)
- [Running the backend tests](#running-the-backend-tests)
- [Database and row level security tests](#database-and-row-level-security-tests)
- [Hosted Supabase tests](#hosted-supabase-tests)
- [Frontend checks](#frontend-checks)
- [Continuous integration](#continuous-integration)
- [End-to-end script](#end-to-end-script)
- [Recorded results](#recorded-results)
- [Known gaps](#known-gaps)
- [What the tests do not cover](#what-the-tests-do-not-cover)
- [Recommendations](#recommendations)

## What exists

`tests/` holds four suites. Each is a directory with its own marker, so a suite can be run on its own with `pytest -m <marker>`.

| Suite | Directory | Marker | Needs | Collected cases |
| --- | --- | --- | --- | --- |
| Unit | `tests/unit` | `unit` | `requirements-dev.txt` | 475 |
| API authorization | `tests/api_authz` | `api_authz` | `requirements-dev.txt` | 87 |
| Database and row level security | `tests/db_rls` | `db_rls` | `requirements-dev.txt`, and a PostgreSQL server | 25 |
| Hosted Supabase, optional | `tests/hosted` | `hosted` | A disposable Supabase project and two users | 10 |

Several files use `@pytest.mark.parametrize`, so the number of collected cases is higher than the number of test functions.

### `tests/unit`

One module or function at a time, with no network and no database. These are the tests that existed before this layout; they moved here unchanged apart from the import of `create_token`.

| File | Test functions | Covers |
| --- | --- | --- |
| `test_leon.py` | 86 | Leon: authentication, configuration, data access and bounds, consent, safety screens, limits, conversations, the provider adapter, Groq response handling, Groq integration, Ollama, and that existing routes still answer |
| `test_supabase_client.py` | 32 | The PostgREST client: request shapes, ordering, filters, error mapping, redirects, empty responses, missing configuration |
| `test_token_verification.py` | 34 | ES256 tokens: signature, issuer, audience, expiry, subject, algorithm confusion against a set with one key type and a set with two, the key a token names, keys that cannot be used, unsigned tokens, key caching and rotation, the first refresh after start-up, signing-key outage, and that the auth dependency and the data client judge a token identically |
| `test_reports.py` | 20 | CSV and PDF downloads, ownership, filename sanitisation, formula neutralisation, generic error handling |
| `test_jobs.py` | 19 | Job routes, ordering, ownership with and without row level security, stale-job rules, deletion, authentication |
| `test_projects.py` | 17 | Project CRUD, validation, ownership, and that database details stay out of error responses |
| `test_scan_limits.py` | 17 | Rate limit, active-scan limits, duplicate refusal, process-wide slots, slot release |
| `test_scans.py` | 14 | Demo and real scan flows, job transitions, loopback enforcement in the route and in the worker, project association, ownership, authentication |
| `test_scanner.py` | 9 | Target validation, XML parsing of open ports, timeout, missing Nmap, the Windows fallback path |
| `test_findings.py` | 8 | Findings list and single finding, ownership, malformed data |
| `test_main.py` | 7 | Root and health responses, that each route is registered once, and that the API version matches the `VERSION` file |
| `test_jwt_verification.py` | 6 | Valid, expired, wrong audience, wrong issuer, forged and missing tokens |
| `test_explanations.py` | 5 | Explanation, remediation and priority text, and that original fields are preserved |
| `test_riskk_engine.py` | 4 | The scoring rules and the invalid-port case |

### `tests/api_authz`

Which signed-in user may reach which row through the FastAPI routes. User A and user B each hold a token of their own, and every request goes through the real routes, the real auth dependency and `supabase_client`.

| File | Test functions | Covers |
| --- | --- | --- |
| `test_authentication.py` | 6 | Every protected route without a token or with a token that does not verify answers `401` and reads nothing; the root and the health check stay public |
| `test_ownership.py` | 19 | With the data layer filtering by token, A and B see, change and delete only their own projects, scans, findings, reports and jobs; a client cannot choose an owner or attach a scan to another user's project |
| `test_api_ownership_checks.py` | 9 | With the data layer returning every row, the API's own checks answer `403` for another user's project, scan, findings, reports and job, and filter the lists |
| `test_admin.py` | 6 | The API's admin branch: a token with a `role` claim of `admin` passes the ownership checks; `app_metadata.role` does not |

The data layer is `FakePostgrest` (see below). It models row level security, so these tests show what the API does with the rows the data layer returns. They are not a test of the database's policies; that is `tests/db_rls`.

### `tests/db_rls`

The migrations and the policies on a real PostgreSQL server. Nothing is mocked: the SQL in `supabase/migrations` is applied to a throwaway database, and each test acts as one of the roles PostgREST switches to, with the claims of a request's token.

| File | Test functions | Covers |
| --- | --- | --- |
| `test_migrations.py` | 6 | The three migrations in version order build the schema documented in [DATABASE.md](DATABASE.md) on an empty database; applying them again changes nothing; a fresh install matches the upgrade path of the live project; the baseline leaves an existing database and its rows untouched |
| `test_rls_policies.py` | 19 | Two users with their own rows: the owner reads, changes and deletes them; the other user reads nothing and changes nothing; a row cannot be created for or given to another owner; a token without a subject and the anonymous role see nothing and write nothing; the admin claim reaches every project but no scan or job of another user; `service_role` and the table owner bypass the policies; foreign keys behave as documented |

One test is marked `xfail` on purpose: the database does not check that a scan references a project owned by the same user. The marker turns into a failure when a policy or trigger starts enforcing it.

### `tests/hosted`

The same two-user flows as `tests/api_authz`, run against a real Supabase project through Supabase Auth, PostgREST and the real policies. `test_hosted_authorization.py` has 10 test functions. All of them are skipped unless a project is configured.

### Support files

| File | Purpose |
| --- | --- |
| `pytest.ini` | Sets `testpaths = tests`, puts the repository root on `sys.path`, and declares the four markers |
| `tests/conftest.py` | Replaces `SUPABASE_URL`, `SUPABASE_ANON_KEY` and `SUPABASE_JWKS` with test values so that no default test can reach a real project; resets the signing-key cache and the scan limits before every test; provides the `supabase` and `supabase_without_rls` fixtures; gives every test the marker of its directory |
| `tests/support.py` | `create_token`, the test signing key and its JWK set |
| `tests/postgrest_double.py` | `FakePostgrest`, an in-memory stand-in for the Supabase REST API, with row level security on or off |
| `tests/api_authz/conftest.py`, `support.py` | The two users' tokens, the test client, and helpers that create a project and run a demo scan through the API |
| `tests/db_rls/conftest.py`, `support.py` | Starts or connects to PostgreSQL, creates and drops one database per test, and runs a statement as the owner or as an API role with JWT claims |
| `tests/db_rls/fixtures/supabase_stub.sql` | The parts of a Supabase project the migrations depend on: the `anon`, `authenticated` and `service_role` roles, `auth.users`, `auth.uid()`, `auth.role()` and the default privileges of `public`. Test-only; never applied to a project by the application |
| `tests/db_rls/fixtures/legacy_baseline.sql` | The six statements that created the live project's tables and first policies ([RELEASE_READINESS.md, Appendix A](RELEASE_READINESS.md#appendix-a--baseline-migrations)), used to build the "database before this repository's migrations" |
| `tests/hosted/conftest.py` | Signs the two users in, points the API at the hosted project, and deletes what a test created |

## How the tests run without a live project

| Dependency | Replacement | Used by |
| --- | --- | --- |
| Supabase REST API | `FakePostgrest` is installed in place of `httpx.Client`. It stores rows in memory, applies `owner_id = <token subject>` when row level security is on, and returns PostgREST-shaped errors | `tests/unit`, `tests/api_authz` |
| Supabase signing keys | `SUPABASE_JWKS` holds a test key. `test_token_verification.py` generates its own ES256 key and also checks the loader against a copy of the project's public JWK set | `tests/unit`, `tests/api_authz` |
| Nmap | `subprocess.run` is replaced; the tests feed XML to the parser | `tests/unit` |
| AI provider | A fake provider object, and `httpx.MockTransport` for the adapter tests | `tests/unit` |
| Time | Scan-limit and stale-job tests pass explicit timestamps | `tests/unit` |
| Supabase project (roles, `auth` schema, policies) | A real PostgreSQL server with the test-only stub for the parts Supabase provides | `tests/db_rls` |

The application has no local fallback store. The double exists only in the test package.

## Running the backend tests

From the repository root:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

On Windows use `.venv\Scripts\python.exe`.

Notes:

- **Run from the repository root.** `pytest.ini` sets `testpaths = tests` and `pythonpath = .`, so `pytest` and `python -m pytest` collect the same 597 cases and nothing outside `tests/` is collected.
- **`pytest` is pinned in `requirements-dev.txt`**, with the PostgreSQL driver and server the database tests need. `requirements.txt` holds only what the API runs with.
- **The default suites never contact a Supabase project.** `tests/conftest.py` replaces `SUPABASE_URL`, `SUPABASE_ANON_KEY` and `SUPABASE_JWKS` with test values, whatever the shell exports or `.env` holds. Only `tests/hosted` uses a real project, and only when its own variables are set.
- **The database tests skip when their requirements are missing**: without `psycopg`, or without a PostgreSQL server, the affected tests are skipped and say why (`pytest -rs`).

To run one suite, one file or one test:

```bash
.venv/bin/python -m pytest -m unit -q
.venv/bin/python -m pytest tests/unit/test_scans.py -q
.venv/bin/python -m pytest tests/unit/test_leon.py -k consent -q
```

## Database and row level security tests

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -m db_rls -q
```

The server is chosen in this order:

1. `SECURESCOPE_TEST_DATABASE_URL`, a DSN for a PostgreSQL instance on which the tests may create and drop their own databases:

   ```bash
   SECURESCOPE_TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres \
     .venv/bin/python -m pytest -m db_rls -q
   ```

   The database named in the DSN is only used to connect. The role needs `CREATEDB` and `CREATEROLE`, because the stub creates the three API roles on the server when they do not exist. Use a disposable server.
2. `pgserver`, which starts a temporary PostgreSQL 16 instance in a temporary directory and stops it afterwards. `requirements-dev.txt` requests it on Linux x86_64, macOS and Windows, the platforms it ships wheels for.

If neither is available, every test that needs a server is skipped with the reason printed by `pytest -rs`. Without `psycopg` the two test modules skip themselves in the same way.

What the suite does:

- **One database per test.** It is created with the Supabase stub in place and dropped afterwards, so no test can see another test's rows.
- **Real policies.** `as_role("authenticated", claims)` does what PostgREST does for a request: it switches to the role and sets `request.jwt.claims` for the transaction. The policies are the ones the migrations created.
- **A refused statement keeps the session.** `assert_denied` runs the statement in a savepoint, so a later statement in the same test still runs as the same role.
- **The documented schema is the expectation.** `test_migrations.py` compares columns, constraints, indexes, row level security flags, policies and grants with the tables in [DATABASE.md](DATABASE.md), which were read from the live project.

What it does not do: it does not run PostgREST, and the `auth` helpers are the stub's, not Supabase's. The hosted suite covers the Supabase side.

## Hosted Supabase tests

These are the only tests that exercise Supabase Auth, PostgREST and the real policies together. They run the real API against a disposable project and are skipped unless all of the following are set:

| Variable | Value |
| --- | --- |
| `SECURESCOPE_TEST_SUPABASE_URL` | `https://<project-ref>.supabase.co` |
| `SECURESCOPE_TEST_SUPABASE_ANON_KEY` | The project's anon (public) key |
| `SECURESCOPE_TEST_USER_A_EMAIL`, `SECURESCOPE_TEST_USER_A_PASSWORD` | An existing user of that project |
| `SECURESCOPE_TEST_USER_B_EMAIL`, `SECURESCOPE_TEST_USER_B_PASSWORD` | A second, unrelated user |

```bash
.venv/bin/python -m pytest -m hosted -q
```

- The project must have `supabase/migrations` applied, and it must not be the production project.
- No service key is read or used. The tests can only touch rows the two users already may touch: each test creates rows with its users' tokens and deletes exactly those rows afterwards, as the user who owns them.
- The API verifies the project's own tokens: the suite removes the test signing keys for the duration of its tests.

## Frontend checks

There is no frontend test runner and no test file. The available checks are lint, type-check and build:

```bash
cd frontend
npm ci
npm run lint            # ESLint over the project
npm run typecheck       # tsc -b
npm run build           # tsc -b again, then the Vite production build
npm run check:app-info  # appInfo.ts and package.json match VERSION and the Git remote
```

`package.json` requires Node 22.13 or 24. `npm run typecheck` fails on a TypeScript error, and so does `npm run build`, which runs the same compiler first.

## Continuous integration

`.github/workflows/ci.yml` runs the backend tests and the frontend checks on GitHub-hosted Ubuntu runners. It runs on every pull request into `main`, on every push to `main`, and on demand from the Actions tab.

| Job | Steps |
| --- | --- |
| Backend tests | Python 3.11; `pip install -r requirements-dev.txt`; `python -m pytest -q -rsxX` |
| Frontend checks | Node 22; `npm ci`; `npm run lint`; `npm run typecheck`; `npm run build`; `npm run check:app-info` |

`requirements-dev.txt` brings `pgserver`, so the database suite runs in the backend job against its own temporary PostgreSQL server. The hosted suite is skipped, as it is locally. The workflow's token has read access to the repository only, and it uses no secret.

`.github/dependabot.yml` asks Dependabot to propose weekly updates for the Python requirements, `frontend/package-lock.json` and the workflow's actions. Dependabot reads the configuration from the default branch, so it takes effect once it is merged into `main`.

## End-to-end script

`scripts/supabase_e2e_test.py` checks a running API against a live Supabase project with two existing accounts. It:

1. compares the routes and success statuses it expects with the API's OpenAPI document;
2. signs both users in and checks that the API accepts their tokens and refuses an invalid one;
3. refreshes an access token;
4. runs a demo scan and waits for the job;
5. checks that the second user cannot see or change the scan;
6. downloads both reports;
7. deletes the scan and job it created.

It needs `.env` with `SUPABASE_URL`, `SUPABASE_ANON_KEY` and the four `E2E_USER*` variables, and a backend at `API_URL` (default `http://127.0.0.1:8000`). It prints `PASS` or `FAIL` per check, never prints a token, and exits with status 1 if any check fails. It sends no email unless `E2E_SEND_RESET_EMAIL=1`.

It has not been run against the live project. The hosted suite covers the same two-user checks without a separate backend process, and adds projects, findings, jobs and cleanup.

## Recorded results

### 2026-12-04: release candidate 1

Recorded in [RELEASE_READINESS.md](RELEASE_READINESS.md) at commit `4eca8d5`, before the Leon commits. These are historical results and are not current results.

| Check | Command | Recorded result |
| --- | --- | --- |
| Backend tests | `.venv/bin/python -m pytest -q` | 334 passed, 1 skipped, 1 xfailed, 1 warning |
| Backend tests, fresh Python 3.11 environment | `python -m venv`, `pip install -r requirements.txt`, `python -m pytest -q` | 334 passed, 1 skipped, 1 xfailed, 1 warning |
| Frontend lint | `npm run lint --prefix frontend` | exit 0, no findings |
| Frontend build | `npm run build --prefix frontend` | exit 0 (`index` 248.58 kB, `Workspace` 252.76 kB, `AuroraLayer` 19.70 kB, CSS 43.51 kB) |
| Browser checks | `oauth-check.mjs`, `functional-check.mjs`, `redesign-shots.mjs` | 44/44, 21/21, 11/11 |
| Scan limits script | `limits_check.py` | 13/13 |
| Real Nmap scan | `real_scan_check.py` | all checks passed, against `127.0.0.1` with a stand-in for authentication |

The record states that the skipped test was the admin test in the old `tests/test_supabase_rls.py` and the xfailed test was the isolation test in the same file. The warning was a Starlette deprecation notice about `httpx` in the test client.

The browser checks and the two scripts are not in the repository, so their results cannot be reproduced from it.

### 2026-12-05: release 1.6.0

Recorded on the branch `arena/e57bb86c-securescope` at `6b3d3fb`, the code released as `v1.6.0`, with Python 3.11.2, Node 22.22.3 and PostgreSQL 16.2 from `pgserver` 0.1.4.

| Check | Command | Result |
| --- | --- | --- |
| Backend tests before the change | `.venv/bin/python -m pytest -q -rsxX` | 455 passed, 1 skipped, 1 xfailed, 1 warning in 3.59 s |
| Backend tests, default run | `.venv/bin/python -m pytest -q -rsxX` | 586 passed, 10 skipped, 1 xfailed, 1 warning (about 9 s) |
| Backend tests with a real-looking environment exported | `SUPABASE_URL=… SUPABASE_ANON_KEY=… SUPABASE_JWKS=… pytest -q` | 586 passed, 10 skipped, 1 xfailed, 1 warning |
| Unit suite | `pytest -m unit -q` | 475 passed |
| API authorization suite | `pytest -m api_authz -q` | 87 passed |
| Database and row level security suite | `pytest -m db_rls -q -rsxX` | 24 passed, 1 xfailed (about 4 s) |
| Policies switched off after the migrations (a one-off check that the tests can fail) | `pytest tests/db_rls/test_rls_policies.py -q` with a plugin that disables row level security | 11 of the 19 tests in the file failed, as expected |
| Hosted Supabase suite | `pytest -m hosted -q -rs` | 10 skipped: no project configured |
| Frontend install | `npm ci --no-audit --no-fund` | exit 0, 186 packages added |
| Frontend lint | `npm run lint` | exit 0 |
| Frontend type-check | `npm run typecheck` | exit 0 |
| Frontend build | `npm run build` | exit 0 (Vite 8.3.4; `index` 250.71 kB, `Workspace` 291.97 kB) |
| Frontend app info | `npm run check:app-info` | exit 0 |
| Python dependency audit | `pip-audit -r requirements.txt` and `pip-audit -r requirements-dev.txt` | No known vulnerabilities found; 3 findings in 2 packages before the move to PyJWT (see [SECURITY.md](SECURITY.md#known-security-limitations)) |
| Frontend dependency audit | `npm audit` | 10 findings before (1 critical, 9 moderate, all in development dependencies), none after `npm audit fix --package-lock-only` |
| Continuous integration | The workflow's run on pull request #1 | Backend tests and frontend checks passed |

The 10 skipped cases are the hosted suite. The xfailed case is the cross-owner project reference described in [DATABASE.md](DATABASE.md#cross-owner-references-are-possible). The warning is the Starlette deprecation notice about `httpx` in the test client.

The first run of the workflow on the pull request failed three tests in `tests/unit/test_token_verification.py`. They passed on the development machine because they depended on how long the machine had been running: a key id that is not in the cache triggers one more fetch only when the last attempt was at least a minute ago, and the module recorded "no attempt yet" as `0.0` on a clock that counts from the machine's start. The runner had been up for less than a minute. The module now records "never" as minus infinity, and `test_the_first_refresh_is_allowed_on_a_machine_that_has_just_started` covers it.

## Known gaps

| Gap | Detail |
| --- | --- |
| The hosted suite has not been run | It needs a disposable Supabase project with two users. No project was configured, so all 10 cases were skipped. It is the only suite that exercises Supabase Auth, PostgREST and the policies together |
| PostgREST is not exercised locally | `tests/db_rls` runs the policies on PostgreSQL with the test stub for `auth.uid()` and `auth.role()`. The stub reads the claims the way Supabase's functions do; it is not Supabase's own code |
| No frontend tests | No test runner, no test file and no `test` script in `frontend/package.json` |
| No coverage measurement | No coverage tool, configuration or report |
| Verification scripts are missing | `oauth-check.mjs`, `functional-check.mjs`, `redesign-shots.mjs`, `limits_check.py` and `real_scan_check.py` are cited with results but are not tracked |
| End-to-end script not run | `scripts/supabase_e2e_test.py` has not been run against the live project |
| Live services not exercised | Sign-in, Google sign-in, email delivery, the hosted API and the AI provider have not been exercised by any test in this repository |

## What the tests do not cover

- **Supabase itself.** The policies are tested on PostgreSQL with a stub for the `auth` helpers, and the API is tested against a stand-in for PostgREST. The two are tested together only by the hosted suite, which has not been run.
- **PostgREST's own behaviour.** How it maps a token to a database role, and what it answers when a token names a role that does not exist, is not tested.
- **Real Nmap.** The parser is tested with fixed XML. The scanner has not been run against the hosted container.
- **A real AI provider.** No request has been sent to Groq or Ollama. Provider behaviour is tested only through a mocked transport.
- **The browser.** Navigation, forms, the consent switches and the download flow have no automated test.
- **Supabase Auth.** Sign-up, sign-in, OAuth, password reset and email delivery are outside the suite, except for the password sign-in the hosted suite performs.
- **Several instances.** The limits are tested in one process. Behaviour with more than one API process is not tested.
- **Load and concurrency.** One test uses threads: concurrent requests during a signing-key promotion. The scan limits are tested in a single thread, and there is no load test.

## Recommendations

None of the following is implemented.

| Priority | Recommendation |
| --- | --- |
| High | Run the hosted suite against a disposable Supabase project and record the result |
| Medium | Add frontend tests, starting with the API client, the derived dashboard figures and the consent switches |
| Medium | Add the verification scripts to `scripts/`, or remove their results from the documentation |
| Medium | Run `scripts/supabase_e2e_test.py` against the live project with two test accounts |
| Medium | Enforce same-owner project references in the database, which turns the `xfail` into a passing test |
| Low | Add coverage measurement |
