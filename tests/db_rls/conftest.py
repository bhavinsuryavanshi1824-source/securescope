"""Fixtures for the PostgreSQL integration tests.

The server is chosen in this order:

1. ``SECURESCOPE_TEST_DATABASE_URL`` - a DSN for a PostgreSQL instance on which
   the tests may create and drop their own database. CI uses a service
   container; the database named in the DSN is never modified or dropped.
2. ``pgserver`` - a temporary PostgreSQL instance in a temporary directory,
   started and stopped by the tests. This is the local default.

When neither is available, every test that needs a server is skipped and the
reason is printed by ``pytest -rs``. When ``psycopg`` is not installed, the
test modules skip themselves.

Nothing in this directory imports ``psycopg`` at module level, so that a
missing driver is a skip and not a collection error. The tests never connect
to the production Supabase project.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import tempfile
import uuid
from typing import TYPE_CHECKING, Callable, Iterator

import pytest

if TYPE_CHECKING:  # the module imports the PostgreSQL driver
    from tests.db_rls.support import PostgresDatabase


@pytest.fixture(scope="session")
def maintenance_dsn() -> Iterator[str]:
    """A DSN for a database on which a test database can be created."""
    dsn = os.getenv("SECURESCOPE_TEST_DATABASE_URL")
    if dsn:
        yield dsn
        return

    pgserver = pytest.importorskip(
        "pgserver",
        reason=(
            "no PostgreSQL for the integration tests: set "
            "SECURESCOPE_TEST_DATABASE_URL or install pgserver "
            "(pip install -r requirements-dev.txt)"
        ),
    )
    directory = pathlib.Path(tempfile.mkdtemp(prefix="securescope-pg-"))
    server = pgserver.get_server(directory / "data")
    try:
        yield server.get_uri("postgres")
    finally:
        server.cleanup()
        shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture
def database_factory(maintenance_dsn: str) -> Iterator[Callable[[], PostgresDatabase]]:
    """Create empty databases with the Supabase roles and ``auth`` helpers in place.

    Every database made through the factory is dropped when the test ends.
    """
    import psycopg

    from tests.db_rls.support import PostgresDatabase, read_fixture

    created: list[str] = []

    def make() -> PostgresDatabase:
        name = "securescope_rls_" + uuid.uuid4().hex[:12]
        with psycopg.connect(maintenance_dsn, autocommit=True) as conn:
            conn.execute(f'create database "{name}"')
        created.append(name)
        database = PostgresDatabase(maintenance_dsn, name)
        database.execute_script(read_fixture("supabase_stub.sql"))
        return database

    try:
        yield make
    finally:
        with psycopg.connect(maintenance_dsn, autocommit=True) as conn:
            for name in created:
                conn.execute(f'drop database if exists "{name}" with (force)')


@pytest.fixture
def db(database_factory: Callable[[], PostgresDatabase]) -> PostgresDatabase:
    """One empty database for a test."""
    return database_factory()
