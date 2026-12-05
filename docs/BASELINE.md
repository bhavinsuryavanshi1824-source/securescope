# Baseline before the Phase 2 changes

Recorded on 2026-12-05 at commit `c1ea3f1` on the branch `arena/e57bb86c-securescope`, before any Phase 2 change. It is the reference the later results are compared with; the current results are in [TESTING.md](TESTING.md).

Nothing in this record was run against the production database, and no Supabase, Vercel or Render setting was changed. The database work used an isolated PostgreSQL server on the workspace machine.

## Backend

| Item | Result |
| --- | --- |
| Python | 3.11.2 |
| Install | `python -m venv .venv` then `.venv/bin/pip install -r requirements.txt`: exit 0 |
| Tests | `.venv/bin/python -m pytest -q`: 455 passed, 1 skipped, 1 xfailed, 1 warning in 3.59 s |
| Direct dependencies | `fastapi` 0.165.1, `uvicorn` 0.55.0, `pytest` 9.2.0, `httpx` 0.28.1, `reportlab` 5.1.3, `passlib` 1.9.6, `python-jose` 3.5.0, `supabase` 2.34.1 |
| Test layout | 15 test modules directly under `tests/`, plus `tests/test_supabase_rls.py`; no `pytest.ini`, no markers, no shared token helper |

The warning was a Starlette deprecation notice about `httpx` in the test client. The skipped and the xfailed case were both in `tests/test_supabase_rls.py`.

## Frontend

| Item | Result |
| --- | --- |
| Node | 22.22.3 (`engines`: `^22.13.0 \|\| >=24.0.0`) |
| Install | `npm ci`: 185 packages |
| Lint | `npm run lint`: exit 0 |
| Build | `npm run build`: exit 0; Vite 8.3.4, 2,739 modules, `index` 250.71 kB, `Workspace` 291.97 kB |
| Application facts | `npm run check:app-info`: exit 0 |
| Lockfile | version 3, 209 entries |

## Database

The two tracked migrations could not build a database on their own: they add columns, indexes and policies to tables that must already exist. The statements that created the tables were recorded only in [RELEASE_READINESS.md, Appendix A](RELEASE_READINESS.md#appendix-a--baseline-migrations).

An isolated server was set up to check what the repository could build: `pgserver` 0.1.4 (PostgreSQL 16.2) with `psycopg` 3.3.9, in a virtual environment of its own. A baseline migration was then written from the live schema, and all three files were applied in order to an empty database without error. Two details came out of that run and were carried into the test suite:

- `owner_id` has no default. A row inserted without it is refused with `42501`.
- The stand-in for `auth.uid()` has to return a `uuid`, as Supabase's function does.

## What the baseline showed was wrong or missing

| Finding | Where |
| --- | --- |
| The live isolation test called Supabase Auth. Run on its own it failed with `httpx.ConnectError` (1 failed, 1 skipped); in a full run its failure was hidden by an xfail and a skip | `tests/test_supabase_rls.py` |
| The file that was meant to configure the backend tests was never loaded as a plugin | `backend/app/conftest.py` |
| Three function bodies followed a `return` and could never run; two of them decoded a token without verifying it | `backend/app/supabase_client.py` |
| `passlib[bcrypt]` and the `supabase` package were pinned but never imported; `pytest` was installed with the production dependencies | `requirements.txt` |
| The setup instructions sent a new project to Appendix A and said the sequence had not been executed | `README.md` |
| No continuous integration, no licence, no Python lockfile, transitive dependencies unpinned | Repository |

## Limits of this baseline

- No Docker or Podman was available, so the backend image was not built or run.
- No browser was available, so nothing in the user interface was rendered or captured.
- The Render service's runtime, logs and deployed commit could not be inspected. The Supabase and Vercel projects were read only.
- The hosted suite and the end-to-end script were not run: both need a disposable Supabase project with two accounts.

## Where the same subjects are described now

| Subject | Document |
| --- | --- |
| The four test suites and the recorded results | [TESTING.md](TESTING.md) |
| The schema, the policies and the migrations | [DATABASE.md](DATABASE.md) |
| The security controls and the open findings | [SECURITY.md](SECURITY.md) |
| The decisions taken since | [DECISIONS.md](DECISIONS.md) |
