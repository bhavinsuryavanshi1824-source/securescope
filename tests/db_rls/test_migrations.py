"""The migrations, applied to a real PostgreSQL server.

The expected schema below is transcribed from docs/DATABASE.md, which was read
from the live Supabase project with read-only queries on 2026-12-05. The tests
check that applying ``supabase/migrations`` to an empty database produces
exactly that schema, that applying them again changes nothing, and that the
baseline migration leaves an existing database and its rows untouched.
"""

from __future__ import annotations

import uuid

import pytest

# The helper module imports the PostgreSQL driver; without it the whole
# module is skipped, with the reason printed by `pytest -rs`.
pytest.importorskip(
    "psycopg",
    reason="psycopg is not installed (pip install -r requirements-dev.txt)",
)

from tests.db_rls.support import (  # noqa: E402
    MIGRATIONS,
    PostgresDatabase,
    migration_files,
    normalized_policies,
    schema_snapshot,
)


BASELINE = "20261201000000_securescope_baseline_schema.sql"
ALIGNMENT = "20261203000000_securescope_app_schema.sql"
POLICIES = "20261203000100_securescope_rls_policies.sql"

# table, position, column, type, nullable, default
EXPECTED_COLUMNS = [
    ("jobs", 1, "id", "uuid", "NO", "gen_random_uuid()"),
    ("jobs", 2, "owner_id", "uuid", "NO", ""),
    ("jobs", 3, "status", "text", "NO", ""),
    ("jobs", 4, "payload", "jsonb", "YES", ""),
    ("jobs", 5, "created_at", "timestamp with time zone", "YES", "now()"),
    ("jobs", 6, "project_id", "uuid", "YES", ""),
    ("jobs", 7, "scan_type", "text", "NO", "'demo'::text"),
    ("jobs", 8, "target", "text", "YES", ""),
    ("jobs", 9, "error", "text", "YES", ""),
    ("jobs", 10, "started_at", "timestamp with time zone", "YES", ""),
    ("jobs", 11, "finished_at", "timestamp with time zone", "YES", ""),
    ("jobs", 12, "scan_id", "uuid", "YES", ""),
    ("projects", 1, "id", "uuid", "NO", "gen_random_uuid()"),
    ("projects", 2, "owner_id", "uuid", "NO", ""),
    ("projects", 3, "name", "text", "NO", ""),
    ("projects", 4, "created_at", "timestamp with time zone", "YES", "now()"),
    ("scans", 1, "id", "uuid", "NO", "gen_random_uuid()"),
    ("scans", 2, "owner_id", "uuid", "NO", ""),
    ("scans", 3, "target", "text", "NO", ""),
    ("scans", 4, "findings", "jsonb", "NO", ""),
    ("scans", 5, "created_at", "timestamp with time zone", "YES", "now()"),
    ("scans", 6, "project_id", "uuid", "YES", ""),
    ("scans", 7, "summary", "jsonb", "YES", ""),
]

EXPECTED_CONSTRAINTS = [
    ("jobs", "jobs_owner_id_fkey", "FOREIGN KEY (owner_id) REFERENCES auth.users(id)"),
    ("jobs", "jobs_pkey", "PRIMARY KEY (id)"),
    ("jobs", "jobs_project_id_fkey", "FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL"),
    ("jobs", "jobs_scan_id_fkey", "FOREIGN KEY (scan_id) REFERENCES scans(id) ON DELETE SET NULL"),
    ("projects", "projects_owner_id_fkey", "FOREIGN KEY (owner_id) REFERENCES auth.users(id)"),
    ("projects", "projects_pkey", "PRIMARY KEY (id)"),
    ("scans", "scans_owner_id_fkey", "FOREIGN KEY (owner_id) REFERENCES auth.users(id)"),
    ("scans", "scans_pkey", "PRIMARY KEY (id)"),
    ("scans", "scans_project_id_fkey", "FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL"),
]

EXPECTED_INDEXES = [
    ("jobs", "jobs_owner_id_idx", "CREATE INDEX jobs_owner_id_idx ON public.jobs USING btree (owner_id)"),
    ("jobs", "jobs_pkey", "CREATE UNIQUE INDEX jobs_pkey ON public.jobs USING btree (id)"),
    ("jobs", "jobs_project_id_idx", "CREATE INDEX jobs_project_id_idx ON public.jobs USING btree (project_id)"),
    ("jobs", "jobs_scan_id_idx", "CREATE INDEX jobs_scan_id_idx ON public.jobs USING btree (scan_id)"),
    ("projects", "projects_owner_id_idx", "CREATE INDEX projects_owner_id_idx ON public.projects USING btree (owner_id)"),
    ("projects", "projects_pkey", "CREATE UNIQUE INDEX projects_pkey ON public.projects USING btree (id)"),
    ("scans", "scans_owner_id_idx", "CREATE INDEX scans_owner_id_idx ON public.scans USING btree (owner_id)"),
    ("scans", "scans_pkey", "CREATE UNIQUE INDEX scans_pkey ON public.scans USING btree (id)"),
    ("scans", "scans_project_id_idx", "CREATE INDEX scans_project_id_idx ON public.scans USING btree (project_id)"),
]

# Enabled, not forced: the table owner and service_role bypass the policies.
EXPECTED_RLS = [
    ("jobs", True, False),
    ("projects", True, False),
    ("scans", True, False),
]

OWNER = "owner_id = auth.uid()"
ADMIN = "auth.role() = 'admin'"

# table, policy, command, roles, USING, WITH CHECK
EXPECTED_POLICIES = [
    ("jobs", "jobs_owner_delete", "DELETE", "{authenticated}", OWNER, ""),
    ("jobs", "jobs_owner_insert", "INSERT", "{authenticated}", "", OWNER),
    ("jobs", "jobs_owner_select", "SELECT", "{authenticated}", OWNER, ""),
    ("jobs", "jobs_owner_update", "UPDATE", "{authenticated}", OWNER, OWNER),
    ("projects", "projects_delete_admin", "DELETE", "{public}", ADMIN, ""),
    ("projects", "projects_delete_user", "DELETE", "{public}", OWNER, ""),
    ("projects", "projects_insert_admin", "INSERT", "{public}", "", ADMIN),
    ("projects", "projects_insert_user", "INSERT", "{public}", "", OWNER),
    ("projects", "projects_select_admin", "SELECT", "{public}", ADMIN, ""),
    ("projects", "projects_select_user", "SELECT", "{public}", OWNER, ""),
    ("projects", "projects_update_admin", "UPDATE", "{public}", ADMIN, ADMIN),
    ("projects", "projects_update_user", "UPDATE", "{public}", OWNER, OWNER),
    ("scans", "owner_select", "SELECT", "{public}", OWNER, ""),
    ("scans", "scans_delete_admin", "DELETE", "{public}", ADMIN, ""),
    ("scans", "scans_delete_user", "DELETE", "{public}", OWNER, ""),
    ("scans", "scans_owner_insert", "INSERT", "{authenticated}", "", OWNER),
    ("scans", "scans_update_admin", "UPDATE", "{public}", ADMIN, ADMIN),
    ("scans", "scans_update_user", "UPDATE", "{public}", OWNER, OWNER),
]

TABLE_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "REFERENCES", "TRIGGER", "TRUNCATE")
EXPECTED_GRANTS = sorted(
    (table, role, privilege)
    for table in ("jobs", "projects", "scans")
    for role in ("anon", "authenticated", "service_role")
    for privilege in TABLE_PRIVILEGES
)


def _snapshot(database: PostgresDatabase) -> dict[str, list[tuple]]:
    with database.as_owner() as cur:
        return schema_snapshot(cur)


def _build_legacy_database(database: PostgresDatabase) -> None:
    """The database as it was before this repository's migrations existed.

    The six original statements, then the two migrations that were written
    against them. The baseline migration is deliberately left out.
    """
    database.apply_legacy_baseline()
    for name in (ALIGNMENT, POLICIES):
        database.execute_script((MIGRATIONS / name).read_text(encoding="utf-8"))


def test_migrations_are_applied_in_version_order():
    names = [path.name for path in migration_files()]

    assert names == [BASELINE, ALIGNMENT, POLICIES]
    # The baseline has to run before the alignment file, which raises when the
    # tables do not exist yet.
    assert names == sorted(names)


def test_empty_database_gets_the_documented_schema(db):
    applied = db.apply_migrations()

    assert applied == [BASELINE, ALIGNMENT, POLICIES]
    snapshot = _snapshot(db)
    assert snapshot["columns"] == EXPECTED_COLUMNS
    assert snapshot["constraints"] == EXPECTED_CONSTRAINTS
    assert snapshot["indexes"] == EXPECTED_INDEXES
    assert snapshot["row_level_security"] == EXPECTED_RLS
    assert normalized_policies(snapshot) == EXPECTED_POLICIES
    assert snapshot["grants"] == EXPECTED_GRANTS


def test_applying_the_migrations_twice_changes_nothing(db):
    db.apply_migrations()
    first = _snapshot(db)

    db.apply_migrations()

    assert _snapshot(db) == first


def test_a_fresh_install_matches_the_legacy_upgrade_path(database_factory):
    fresh = database_factory()
    fresh.apply_migrations()

    legacy = database_factory()
    legacy.apply_legacy_baseline()
    legacy.apply_migrations()

    assert _snapshot(legacy) == _snapshot(fresh)


def test_the_alignment_and_policy_files_add_nothing_after_the_baseline(db):
    db.execute_script((MIGRATIONS / BASELINE).read_text(encoding="utf-8"))
    after_baseline = _snapshot(db)

    db.execute_script((MIGRATIONS / ALIGNMENT).read_text(encoding="utf-8"))
    db.execute_script((MIGRATIONS / POLICIES).read_text(encoding="utf-8"))

    assert _snapshot(db) == after_baseline


def test_the_baseline_leaves_an_existing_database_and_its_rows_untouched(database_factory):
    legacy = database_factory()
    _build_legacy_database(legacy)
    owner = str(uuid.uuid4())
    with legacy.as_owner() as cur:
        cur.execute("insert into auth.users (id, email) values (%s, %s)", (owner, "owner@example.test"))
        cur.execute(
            "insert into public.projects (owner_id, name) values (%s, 'Existing project') returning id",
            (owner,),
        )
        project_id = cur.fetchone()[0]
        cur.execute(
            "insert into public.scans (owner_id, target, findings, project_id) values (%s, '127.0.0.1', '[]'::jsonb, %s) returning id",
            (owner, project_id),
        )
        scan_id = cur.fetchone()[0]
        cur.execute(
            "insert into public.jobs (owner_id, status, scan_type, target, project_id, scan_id) values (%s, 'completed', 'demo', 'demo-target', %s, %s) returning id",
            (owner, project_id, scan_id),
        )
        job_id = cur.fetchone()[0]
    before = _snapshot(legacy)

    legacy.execute_script((MIGRATIONS / BASELINE).read_text(encoding="utf-8"))

    assert _snapshot(legacy) == before
    with legacy.as_owner() as cur:
        assert cur.execute("select name from public.projects where id = %s", (project_id,)).fetchone() == ("Existing project",)
        assert cur.execute("select target from public.scans where id = %s", (scan_id,)).fetchone() == ("127.0.0.1",)
        assert cur.execute("select status, scan_id from public.jobs where id = %s", (job_id,)).fetchone() == ("completed", scan_id)
        assert cur.execute("select count(*) from public.projects").fetchone() == (1,)
        assert cur.execute("select count(*) from public.scans").fetchone() == (1,)
        assert cur.execute("select count(*) from public.jobs").fetchone() == (1,)
