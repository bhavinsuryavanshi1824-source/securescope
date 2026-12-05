"""A throwaway PostgreSQL database with the Supabase parts the migrations need.

The database is created for one test and dropped afterwards. Nothing here
connects to the production project.
"""

from __future__ import annotations

import json
import pathlib
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "supabase" / "migrations"
FIXTURES = pathlib.Path(__file__).parent / "fixtures"

# The database roles PostgREST switches to for a request.
API_ROLES = ("anon", "authenticated", "service_role")

TABLES = ("scans", "jobs", "projects")


def migration_files() -> list[pathlib.Path]:
    """The repository's migrations, in the order ``supabase db push`` applies them."""
    return sorted(MIGRATIONS.glob("*.sql"))


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class PostgresDatabase:
    """One isolated database, reachable as the owner or as an API role."""

    def __init__(self, maintenance_dsn: str, name: str) -> None:
        self.name = name
        parameters = conninfo_to_dict(maintenance_dsn)
        parameters["dbname"] = name
        self.dsn = make_conninfo(**parameters)

    # -- owner (the role that runs migrations) -----------------------------

    def execute_script(self, sql: str) -> None:
        """Run a SQL script, statements and ``do $$ ... $$`` blocks included."""
        with psycopg.connect(self.dsn, autocommit=True) as conn:
            conn.execute(sql)

    def apply_migrations(self) -> list[str]:
        """Apply every file in ``supabase/migrations`` in version order."""
        applied = []
        for path in migration_files():
            self.execute_script(path.read_text(encoding="utf-8"))
            applied.append(path.name)
        return applied

    def apply_legacy_baseline(self) -> None:
        """Create the tables and policies the live project was built from."""
        self.execute_script(read_fixture("legacy_baseline.sql"))

    @contextmanager
    def as_owner(self) -> Iterator[psycopg.Cursor]:
        """A cursor with the table owner's rights, outside row level security."""
        conn = psycopg.connect(self.dsn, autocommit=True)
        try:
            with conn.cursor() as cur:
                yield cur
        finally:
            conn.close()

    # -- API roles ----------------------------------------------------------

    @contextmanager
    def as_role(self, role: str, claims: dict[str, Any] | None = None) -> Iterator[psycopg.Cursor]:
        """A cursor that acts as ``role`` with the given JWT claims.

        This is what PostgREST does for a request: it switches to the role of
        the token and sets ``request.jwt.claims`` for the transaction. Both
        settings belong to the transaction, so a test that wants to run several
        statements has to keep it open: commit only at the end, and use
        :func:`assert_denied` for a statement that is expected to be refused.
        The transaction is rolled back when the block ends, so a test never
        leaves a row behind unless it calls ``cursor.connection.commit()``.
        """
        if role not in API_ROLES:
            raise ValueError(f"{role!r} is not one of the API roles {API_ROLES}")
        conn = psycopg.connect(self.dsn)
        try:
            with conn.cursor() as cur:
                cur.execute(f"set local role {role}")
                cur.execute(
                    "select set_config('request.jwt.claims', %s, true)",
                    (json.dumps(claims or {}),),
                )
                yield cur
        finally:
            conn.rollback()
            conn.close()


def assert_denied(
    cur: psycopg.Cursor,
    statement: str,
    parameters: Sequence[Any] = (),
    error: type[Exception] = psycopg.errors.InsufficientPrivilege,
) -> None:
    """Assert that ``statement`` is refused, and keep the transaction usable.

    The statement runs inside a savepoint. Rolling the whole transaction back
    instead would also undo ``set local role`` and the JWT claims, and the
    next statement would run as the table owner, outside row level security.
    """
    with pytest.raises(error):
        with cur.connection.transaction():
            cur.execute(statement, parameters)


def schema_snapshot(cur: psycopg.Cursor) -> dict[str, list[tuple]]:
    """Everything about the three application tables that a migration can change."""
    return {
        "columns": cur.execute(
            """
            select table_name, ordinal_position, column_name, data_type, is_nullable,
                   coalesce(column_default, '')
              from information_schema.columns
             where table_schema = 'public' and table_name = any(%s)
             order by table_name, ordinal_position
            """,
            (list(TABLES),),
        ).fetchall(),
        "constraints": cur.execute(
            """
            select conrelid::regclass::text, conname, pg_get_constraintdef(oid)
              from pg_constraint
             where conrelid in ('public.scans'::regclass, 'public.jobs'::regclass,
                                'public.projects'::regclass)
             order by 1, 2
            """,
        ).fetchall(),
        "indexes": cur.execute(
            """
            select tablename, indexname, indexdef
              from pg_indexes
             where schemaname = 'public' and tablename = any(%s)
             order by 1, 2
            """,
            (list(TABLES),),
        ).fetchall(),
        "row_level_security": cur.execute(
            """
            select relname, relrowsecurity, relforcerowsecurity
              from pg_class
             where oid in ('public.scans'::regclass, 'public.jobs'::regclass,
                           'public.projects'::regclass)
             order by 1
            """,
        ).fetchall(),
        "policies": cur.execute(
            """
            select tablename, policyname, cmd, roles::text,
                   coalesce(qual, ''), coalesce(with_check, '')
              from pg_policies
             where schemaname = 'public'
             order by 1, 2
            """,
        ).fetchall(),
        "grants": cur.execute(
            """
            select table_name, grantee, privilege_type
              from information_schema.role_table_grants
             where table_schema = 'public' and table_name = any(%s)
               and grantee = any(%s)
             order by 1, 2, 3
            """,
            (list(TABLES), list(API_ROLES)),
        ).fetchall(),
    }


def normalize_expression(expression: str) -> str:
    """Compare policy expressions without PostgreSQL's own formatting.

    ``pg_policies`` renders ``auth.role() = 'admin'`` as
    ``(auth.role() = 'admin'::text)``. The outer parentheses and the cast say
    nothing about the policy, so they are removed before comparing.
    """
    text = " ".join(expression.replace("::text", "").split())
    while text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    return text


def normalized_policies(snapshot: dict[str, list[tuple]]) -> list[tuple]:
    return [
        (table, name, command, roles, normalize_expression(using), normalize_expression(check))
        for table, name, command, roles, using, check in snapshot["policies"]
    ]
