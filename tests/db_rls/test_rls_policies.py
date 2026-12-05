"""Row level security on a real PostgreSQL server.

Each test acts as one of the roles PostgREST switches to for a request, with
the claims of the request's token. Nothing is mocked: the policies are the
ones the migrations created, and the checks are the ones the application
sends.

What "admin" means here
    The six ``*_admin`` policies test ``auth.role() = 'admin'``. PostgREST
    switches to the database role named in the token's ``role`` claim, so a
    Supabase project has no request that arrives as ``authenticated`` while
    ``auth.role()`` returns ``admin``. The admin tests therefore set the
    database role to ``authenticated`` and the claim to ``admin``: they show
    what the policies permit if such a claim ever reaches the database, and
    they show that it is not what an ordinary token gets.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

psycopg = pytest.importorskip(
    "psycopg",
    reason="psycopg is not installed (pip install -r requirements-dev.txt)",
)

from tests.db_rls.support import PostgresDatabase, assert_denied  # noqa: E402



def claims(user_id: str, role: str = "authenticated") -> dict[str, str]:
    return {"sub": user_id, "role": role, "aud": "authenticated"}


@pytest.fixture
def users(db: PostgresDatabase) -> SimpleNamespace:
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    with db.as_owner() as cur:
        cur.execute(
            "insert into auth.users (id, email) values (%s, %s), (%s, %s)",
            (a, f"a-{a}@example.test", b, f"b-{b}@example.test"),
        )
    return SimpleNamespace(a=a, b=b)


@pytest.fixture
def rows(db: PostgresDatabase, users: SimpleNamespace) -> SimpleNamespace:
    """One project, scan and job for each user, created by that user."""
    db.apply_migrations()
    created = {}
    for who in ("a", "b"):
        user_id = getattr(users, who)
        with db.as_role("authenticated", claims(user_id)) as cur:
            cur.execute(
                "insert into public.projects (owner_id, name) values (%s, %s) returning id",
                (user_id, f"{who.upper()} project"),
            )
            created[f"project_{who}"] = cur.fetchone()[0]
            cur.execute(
                "insert into public.scans (owner_id, target, findings, project_id) values (%s, %s, '[]'::jsonb, %s) returning id",
                (user_id, "127.0.0.1", created[f"project_{who}"]),
            )
            created[f"scan_{who}"] = cur.fetchone()[0]
            cur.execute(
                "insert into public.jobs (owner_id, status, scan_type, target, project_id) values (%s, 'queued', 'demo', 'demo-target', %s) returning id",
                (user_id, created[f"project_{who}"]),
            )
            created[f"job_{who}"] = cur.fetchone()[0]
            cur.connection.commit()
    return SimpleNamespace(**created)


def _ids(cur: psycopg.Cursor, table: str) -> list:
    return [row[0] for row in cur.execute(f"select id from public.{table} order by id").fetchall()]


# -- a signed-in user and their own rows ------------------------------------


def test_the_owner_can_read_their_own_rows(db, users, rows):
    with db.as_role("authenticated", claims(users.a)) as cur:
        assert _ids(cur, "projects") == [rows.project_a]
        assert _ids(cur, "scans") == [rows.scan_a]
        assert _ids(cur, "jobs") == [rows.job_a]
        assert cur.execute("select target from public.scans where id = %s", (rows.scan_a,)).fetchone() == ("127.0.0.1",)


def test_the_owner_can_change_and_delete_their_own_rows(db, users, rows):
    with db.as_role("authenticated", claims(users.a)) as cur:
        cur.execute("update public.projects set name = 'Renamed' where id = %s", (rows.project_a,))
        assert cur.rowcount == 1
        cur.execute("update public.scans set target = '::1' where id = %s", (rows.scan_a,))
        assert cur.rowcount == 1
        cur.execute("update public.jobs set status = 'failed' where id = %s", (rows.job_a,))
        assert cur.rowcount == 1
        cur.execute("delete from public.jobs where id = %s", (rows.job_a,))
        assert cur.rowcount == 1
        cur.connection.commit()

    with db.as_owner() as cur:
        assert cur.execute("select name from public.projects where id = %s", (rows.project_a,)).fetchone() == ("Renamed",)
        assert cur.execute("select target from public.scans where id = %s", (rows.scan_a,)).fetchone() == ("::1",)
        assert cur.execute("select count(*) from public.jobs where id = %s", (rows.job_a,)).fetchone() == (0,)


def test_the_active_job_query_only_returns_the_callers_jobs(db, users, rows):
    # backend/app/supabase_client.py asks for status in (queued, running).
    with db.as_role("authenticated", claims(users.b)) as cur:
        found = cur.execute(
            "select id from public.jobs where status in ('queued', 'running') order by id"
        ).fetchall()

    assert [row[0] for row in found] == [rows.job_b]


# -- another signed-in user --------------------------------------------------


def test_another_user_cannot_read_the_rows(db, users, rows):
    with db.as_role("authenticated", claims(users.b)) as cur:
        for table, row_id in (
            ("projects", rows.project_a),
            ("scans", rows.scan_a),
            ("jobs", rows.job_a),
        ):
            assert cur.execute(f"select * from public.{table} where id = %s", (row_id,)).fetchall() == []
        assert _ids(cur, "projects") == [rows.project_b]
        assert _ids(cur, "scans") == [rows.scan_b]
        assert _ids(cur, "jobs") == [rows.job_b]


def test_another_user_cannot_update_or_delete_the_rows(db, users, rows):
    with db.as_role("authenticated", claims(users.b)) as cur:
        cur.execute("update public.projects set name = 'Taken' where id = %s", (rows.project_a,))
        assert cur.rowcount == 0
        cur.execute("update public.scans set target = '10.0.0.1' where id = %s", (rows.scan_a,))
        assert cur.rowcount == 0
        cur.execute("update public.jobs set status = 'failed' where id = %s", (rows.job_a,))
        assert cur.rowcount == 0
        cur.execute("delete from public.scans where id = %s", (rows.scan_a,))
        assert cur.rowcount == 0
        cur.execute("delete from public.jobs where id = %s", (rows.job_a,))
        assert cur.rowcount == 0
        cur.connection.commit()

    with db.as_owner() as cur:
        assert cur.execute("select name from public.projects where id = %s", (rows.project_a,)).fetchone() == ("A project",)
        assert cur.execute("select target from public.scans where id = %s", (rows.scan_a,)).fetchone() == ("127.0.0.1",)
        assert cur.execute("select status from public.jobs where id = %s", (rows.job_a,)).fetchone() == ("queued",)


def test_a_user_cannot_create_a_row_owned_by_someone_else(db, users, rows):
    with db.as_role("authenticated", claims(users.b)) as cur:
        assert_denied(cur, "insert into public.projects (owner_id, name) values (%s, 'Forged')", (users.a,))
        assert_denied(
            cur,
            "insert into public.scans (owner_id, target, findings) values (%s, '127.0.0.1', '[]'::jsonb)",
            (users.a,),
        )
        assert_denied(
            cur,
            "insert into public.jobs (owner_id, status, scan_type, target) values (%s, 'queued', 'demo', 'demo-target')",
            (users.a,),
        )

    with db.as_owner() as cur:
        assert cur.execute("select count(*) from public.projects").fetchone() == (2,)
        assert cur.execute("select count(*) from public.scans").fetchone() == (2,)
        assert cur.execute("select count(*) from public.jobs").fetchone() == (2,)


def test_a_user_cannot_give_their_row_to_someone_else(db, users, rows):
    with db.as_role("authenticated", claims(users.a)) as cur:
        assert_denied(cur, "update public.scans set owner_id = %s where id = %s", (users.b, rows.scan_a))

    with db.as_owner() as cur:
        assert cur.execute("select owner_id from public.scans where id = %s", (rows.scan_a,)).fetchone() == (uuid.UUID(users.a),)


def test_a_token_without_a_subject_reads_nothing(db, users, rows):
    with db.as_role("authenticated", {"role": "authenticated"}) as cur:
        assert _ids(cur, "projects") == []
        assert _ids(cur, "scans") == []
        assert _ids(cur, "jobs") == []


# -- the anonymous role ------------------------------------------------------


def test_the_anonymous_role_reads_nothing(db, users, rows):
    with db.as_role("anon", {"role": "anon"}) as cur:
        assert cur.execute("select count(*) from public.projects").fetchone() == (0,)
        assert cur.execute("select count(*) from public.scans").fetchone() == (0,)
        assert cur.execute("select count(*) from public.jobs").fetchone() == (0,)


def test_the_anonymous_role_cannot_write(db, users, rows):
    with db.as_role("anon", {"role": "anon"}) as cur:
        assert_denied(cur, "insert into public.projects (owner_id, name) values (%s, 'Anonymous')", (users.a,))
        assert_denied(
            cur,
            "insert into public.scans (owner_id, target, findings) values (%s, '127.0.0.1', '[]'::jsonb)",
            (users.a,),
        )
        assert_denied(
            cur,
            "insert into public.jobs (owner_id, status, scan_type, target) values (%s, 'queued', 'demo', 'demo-target')",
            (users.a,),
        )
        # An update or delete of a row the role cannot see is not an error:
        # it simply matches nothing.
        cur.execute("update public.scans set target = '10.0.0.1' where id = %s", (rows.scan_a,))
        assert cur.rowcount == 0
        cur.execute("delete from public.scans where id = %s", (rows.scan_a,))
        assert cur.rowcount == 0

    with db.as_owner() as cur:
        assert cur.execute("select count(*) from public.projects").fetchone() == (2,)
        assert cur.execute("select target from public.scans where id = %s", (rows.scan_a,)).fetchone() == ("127.0.0.1",)


# -- the admin policies ------------------------------------------------------


def test_an_admin_claim_reaches_every_project(db, users, rows):
    with db.as_role("authenticated", claims(users.b, role="admin")) as cur:
        assert sorted(_ids(cur, "projects")) == sorted([rows.project_a, rows.project_b])

        cur.execute("update public.projects set name = 'Renamed by admin' where id = %s", (rows.project_a,))
        assert cur.rowcount == 1
        cur.execute("delete from public.projects where id = %s", (rows.project_a,))
        assert cur.rowcount == 1
        cur.execute("insert into public.projects (owner_id, name) values (%s, 'Created by admin')", (users.a,))
        assert cur.rowcount == 1
        cur.connection.commit()

    with db.as_owner() as cur:
        names = [row[0] for row in cur.execute("select name from public.projects order by name").fetchall()]
        assert names == ["B project", "Created by admin"]


def test_an_admin_claim_does_not_reach_another_users_scans_or_jobs(db, users, rows):
    # There is no admin SELECT policy on scans or jobs, so the admin UPDATE and
    # DELETE policies on scans never see another user's row.
    with db.as_role("authenticated", claims(users.b, role="admin")) as cur:
        assert _ids(cur, "scans") == [rows.scan_b]
        assert _ids(cur, "jobs") == [rows.job_b]

        cur.execute("update public.scans set target = '10.0.0.1' where id = %s", (rows.scan_a,))
        assert cur.rowcount == 0
        cur.execute("delete from public.scans where id = %s", (rows.scan_a,))
        assert cur.rowcount == 0
        cur.execute("update public.jobs set status = 'failed' where id = %s", (rows.job_a,))
        assert cur.rowcount == 0
        cur.execute("delete from public.jobs where id = %s", (rows.job_a,))
        assert cur.rowcount == 0
        cur.connection.commit()

    with db.as_owner() as cur:
        assert cur.execute("select target from public.scans where id = %s", (rows.scan_a,)).fetchone() == ("127.0.0.1",)
        assert cur.execute("select status from public.jobs where id = %s", (rows.job_a,)).fetchone() == ("queued",)


def test_an_admin_claim_cannot_create_a_scan_for_another_owner(db, users, rows):
    # scans_owner_insert is an owner policy, so an insert for another owner is
    # refused even with the admin claim; scans_update_admin and
    # scans_delete_admin are the only admin policies on scans.
    with db.as_role("authenticated", claims(users.b, role="admin")) as cur:
        assert_denied(
            cur,
            "insert into public.scans (owner_id, target, findings) values (%s, '127.0.0.1', '[]'::jsonb)",
            (users.a,),
        )


# -- roles that bypass row level security ------------------------------------


def test_service_role_bypasses_row_level_security(db, users, rows):
    with db.as_role("service_role", {"role": "service_role"}) as cur:
        assert sorted(_ids(cur, "projects")) == sorted([rows.project_a, rows.project_b])
        assert sorted(_ids(cur, "scans")) == sorted([rows.scan_a, rows.scan_b])
        assert sorted(_ids(cur, "jobs")) == sorted([rows.job_a, rows.job_b])
        cur.execute("delete from public.scans where id = %s", (rows.scan_a,))
        assert cur.rowcount == 1
        cur.connection.commit()


def test_row_level_security_is_not_forced_for_the_table_owner(db, users, rows):
    with db.as_owner() as cur:
        assert sorted(_ids(cur, "projects")) == sorted([rows.project_a, rows.project_b])
        assert sorted(_ids(cur, "scans")) == sorted([rows.scan_a, rows.scan_b])
        assert sorted(_ids(cur, "jobs")) == sorted([rows.job_a, rows.job_b])


# -- foreign keys ------------------------------------------------------------


def test_deleting_a_project_keeps_its_scans_and_jobs(db, users, rows):
    with db.as_role("authenticated", claims(users.a)) as cur:
        cur.execute("delete from public.projects where id = %s", (rows.project_a,))
        assert cur.rowcount == 1
        cur.connection.commit()

    with db.as_owner() as cur:
        assert cur.execute("select project_id from public.scans where id = %s", (rows.scan_a,)).fetchone() == (None,)
        assert cur.execute("select project_id from public.jobs where id = %s", (rows.job_a,)).fetchone() == (None,)


def test_deleting_a_scan_keeps_its_job(db, users, rows):
    with db.as_role("authenticated", claims(users.a)) as cur:
        cur.execute("update public.jobs set scan_id = %s, status = 'completed' where id = %s", (rows.scan_a, rows.job_a))
        cur.execute("delete from public.scans where id = %s", (rows.scan_a,))
        assert cur.rowcount == 1
        cur.connection.commit()

    with db.as_owner() as cur:
        assert cur.execute("select scan_id, status from public.jobs where id = %s", (rows.job_a,)).fetchone() == (None, "completed")


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Documented limitation: the database does not check that a scan or job "
        "references a project owned by the same user (docs/DATABASE.md, "
        "'Cross-owner references are possible'). The API prevents it by "
        "resolving the project first. Remove the marker when a policy or "
        "trigger enforces it."
    ),
)
def test_a_scan_cannot_reference_another_users_project(db, users, rows):
    with db.as_role("authenticated", claims(users.b)) as cur:
        assert_denied(
            cur,
            "insert into public.scans (owner_id, target, findings, project_id) values (%s, '127.0.0.1', '[]'::jsonb, %s)",
            (users.b, rows.project_a),
        )


# -- isolation between tests --------------------------------------------------


def test_two_test_databases_do_not_share_rows(database_factory):
    first = database_factory()
    first.apply_migrations()
    second = database_factory()
    second.apply_migrations()
    user_id = str(uuid.uuid4())

    with first.as_owner() as cur:
        cur.execute("insert into auth.users (id, email) values (%s, %s)", (user_id, "first@example.test"))
        cur.execute("insert into public.projects (owner_id, name) values (%s, 'Only in the first database')", (user_id,))

    with second.as_owner() as cur:
        assert cur.execute("select count(*) from public.projects").fetchone() == (0,)
        assert cur.execute("select count(*) from auth.users").fetchone() == (0,)
    with first.as_owner() as cur:
        assert cur.execute("select count(*) from public.projects").fetchone() == (1,)
