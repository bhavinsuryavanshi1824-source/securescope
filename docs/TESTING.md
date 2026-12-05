# Testing

This document describes the tests that exist, how to run the checks, what was recorded when they were last run, and what is not covered.

**No test, lint or build was run while this documentation was written.** The environment used for the documentation has no Python packages and no `frontend/node_modules`, and installing them was not part of the task. Every result below is labelled with the date it was recorded.

## Contents

- [What exists](#what-exists)
- [How the backend tests run without a live project](#how-the-backend-tests-run-without-a-live-project)
- [Running the backend tests](#running-the-backend-tests)
- [Frontend checks](#frontend-checks)
- [End-to-end script](#end-to-end-script)
- [Recorded results](#recorded-results)
- [Known gaps](#known-gaps)
- [What the tests do not cover](#what-the-tests-do-not-cover)
- [Recommendations](#recommendations)

## What exists

The backend suite is in `tests/`: 18 files, 272 test functions and 5,423 lines. Several files use `@pytest.mark.parametrize`, so the number of collected test cases is higher than the number of functions.

| File | Test functions | Covers |
| --- | --- | --- |
| `test_leon.py` | 86 | Leon: authentication, configuration, data access and bounds, consent, safety screens, limits, conversations, the provider adapter, Groq response handling, Groq integration, Ollama, and that existing routes still answer |
| `test_supabase_client.py` | 32 | The PostgREST client: request shapes, ordering, filters, error mapping, redirects, empty responses, missing configuration |
| `test_token_verification.py` | 25 | ES256 tokens: signature, issuer, audience, expiry, subject, algorithm confusion, unsigned tokens, key caching and rotation, signing-key outage, and that the auth dependency and the data client judge a token identically |
| `test_reports.py` | 20 | CSV and PDF downloads, ownership, filename sanitisation, formula neutralisation, generic error handling |
| `test_jobs.py` | 19 | Job routes, ordering, ownership with and without row level security, stale-job rules, deletion, authentication |
| `test_projects.py` | 17 | Project CRUD, validation, ownership, and that database details stay out of error responses |
| `test_scan_limits.py` | 17 | Rate limit, active-scan limits, duplicate refusal, process-wide slots, slot release |
| `test_scans.py` | 14 | Demo and real scan flows, job transitions, loopback enforcement in the route and in the worker, project association, ownership, authentication |
| `test_scanner.py` | 9 | Target validation, XML parsing of open ports, timeout, missing Nmap, the Windows fallback path |
| `test_findings.py` | 8 | Findings list and single finding, ownership, malformed data |
| `test_main.py` | 6 | Root and health responses, and that each route is registered once |
| `test_jwt_verification.py` | 6 | Valid, expired, wrong audience, wrong issuer, forged and missing tokens |
| `test_explanations.py` | 5 | Explanation, remediation and priority text, and that original fields are preserved |
| `test_riskk_engine.py` | 4 | The scoring rules and the invalid-port case |
| `test_supabase_rls.py` | 2 | Intended to check two-user isolation on a live project; not runnable as written (see [Known gaps](#known-gaps)) |
| `test_database.py` | 2 | The legacy SQLite module, which the application does not use |

Support files:

| File | Purpose |
| --- | --- |
| `tests/conftest.py` | Sets default Supabase environment values and a test JWK set, resets the key cache and the scan limits before every test, and provides the `supabase` and `supabase_without_rls` fixtures |
| `tests/postgrest_double.py` | An in-memory stand-in for the Supabase REST API, with row level security on or off |
| `backend/app/conftest.py` | A hook that marks the two tests in `test_supabase_rls.py` as expected failures |

Two files in the repository are not tests: `test_routes.py` in the root is a script that prints the registered routes, and `tests/test_riskk_engine.py` has a misspelled name. pytest's default `test_*.py` pattern matches both.

## How the backend tests run without a live project

| Dependency | Replacement |
| --- | --- |
| Supabase REST API | `FakePostgrest` is installed in place of `httpx.Client`. It stores rows in memory, applies `owner_id = <token subject>` when row level security is on, and returns PostgREST-shaped errors |
| Supabase signing keys | `SUPABASE_JWKS` holds a test key. `test_token_verification.py` generates its own ES256 key and also checks the loader against a copy of the project's public JWK set |
| Nmap | `subprocess.run` is replaced; the tests feed XML to the parser |
| AI provider | A fake provider object, and `httpx.MockTransport` for the adapter tests |
| Time | Scan-limit and stale-job tests pass explicit timestamps |

The application has no local fallback store. The double exists only in the test package.

## Running the backend tests

From the repository root:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

On Windows use `.venv\Scripts\python.exe`.

Notes:

- **Run from the repository root with `python -m pytest`.** The tests import `backend.app...` and `tests.postgrest_double`. Neither `backend/` nor `tests/` has an `__init__.py` file, and there is no pytest configuration file, so the import path depends on the current directory being on `sys.path`. `python -m` adds it; a bare `pytest` may not.
- **`pytest` is pinned in `requirements.txt`** alongside the runtime dependencies, so the same file installs the test tools.
- **A default run imports `test_routes.py`** from the root. It prints the route table and contains no tests.
- **Do not export `SUPABASE_URL` in the shell when running the suite.** `tests/conftest.py` sets a default of `https://example.supabase.co` only if the variable is unset, and the `.env` file is loaded afterwards without overriding it. If a real project URL is exported, the isolation test in `test_supabase_rls.py` sends sign-up requests to that project.

To run one file or one test:

```bash
.venv/bin/python -m pytest tests/test_scans.py -q
.venv/bin/python -m pytest tests/test_leon.py -k consent -q
```

## Frontend checks

There is no frontend test runner and no test file. The available checks are lint, type-check and build:

```bash
cd frontend
npm ci
npm run lint            # ESLint over the project
npm run build           # tsc -b, then the Vite production build
npm run check:app-info  # appInfo.ts matches VERSION and the Git remote
```

`package.json` requires Node 22.13 or 24. `npm run build` fails on a TypeScript error, so it is also the type check.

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

The script is the only automated check of two-user isolation that can pass. It has not been run against the live project.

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

The record states that the skipped test was the admin test in `tests/test_supabase_rls.py` and the xfailed test was the isolation test in the same file. The warning was a Starlette deprecation notice about `httpx` in the test client.

The browser checks and the two scripts are not in the repository, so their results cannot be reproduced from it.

### What changed after that record

- Six commits after that record are Leon-related: three (`8e2a031`, `c98b36b`, `4c30b0b`) changed `backend/app/leon` or `tests/test_leon.py`, and the other three (`8efe492`, `edf22a8`, `67500b2`) changed only the frontend. The suite grew from 186 to 272 test functions.
- The audit of 2026-12-05 did not run the suite either; it recorded the same limitation.

### Current result

Not run. This document does not state a pass or fail count for the current tree.

## Known gaps

| Gap | Detail |
| --- | --- |
| Live isolation test is not runnable | `tests/test_supabase_rls.py` calls a live project. It uses `create_client` and `supabase_client`, which it never imports, and calls `_create_user` with an argument the function does not accept. `test_user_isolation` signs up two random accounts and does not delete them. `test_admin_can_access_all` needs the service-role key. The xfail marker for both is applied by a hook in `backend/app/conftest.py`. The current outcome of a default run was not observed for this document |
| No frontend tests | No test runner, no test file and no `test` script in `frontend/package.json` |
| No coverage measurement | No coverage tool, configuration or report |
| No continuous integration | No workflow runs the backend tests or the frontend checks on push |
| Verification scripts are missing | `oauth-check.mjs`, `functional-check.mjs`, `redesign-shots.mjs`, `limits_check.py` and `real_scan_check.py` are cited with results but are not tracked |
| End-to-end script not run | `scripts/supabase_e2e_test.py` has not been run against the live project |
| Live services not exercised | Sign-in, Google sign-in, email delivery, the hosted API and the AI provider have not been exercised by any test in this repository |

## What the tests do not cover

- **The real database.** The stand-in models row level security; it does not prove that PostgreSQL enforces the policies. The policies were read from the live database (see [DATABASE.md](DATABASE.md)).
- **Real Nmap.** The parser is tested with fixed XML. The scanner has not been run against the hosted container.
- **A real AI provider.** No request has been sent to Groq or Ollama. Provider behaviour is tested only through a mocked transport.
- **The browser.** Navigation, forms, the consent switches and the download flow have no automated test.
- **Supabase Auth.** Sign-up, sign-in, OAuth, password reset and email delivery are outside the suite.
- **Several instances.** The limits are tested in one process. Behaviour with more than one API process is not tested.
- **Load and concurrency.** One test uses threads: concurrent requests during a signing-key promotion. The scan limits are tested in a single thread, and there is no load test.

## Recommendations

None of the following is implemented.

| Priority | Recommendation |
| --- | --- |
| High | Rewrite `tests/test_supabase_rls.py` against two pre-created accounts, make it opt-in, and delete what it creates |
| High | Run the suite, lint and build, and record the results with their date |
| High | Add a GitHub Actions workflow for the backend tests and the frontend lint, type-check and build |
| Medium | Add frontend tests, starting with the API client, the derived dashboard figures and the consent switches |
| Medium | Add the verification scripts to `scripts/`, or remove their results from the documentation |
| Medium | Run `scripts/supabase_e2e_test.py` against the live project with two test accounts |
| Low | Add coverage measurement and a `pytest` configuration file that sets the test paths |
| Low | Move `pytest` to a separate development requirements file |
