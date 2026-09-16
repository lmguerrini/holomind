"""The schema lifetime behind the ``database`` fixture in ``tests/conftest.py`` (handed to a test as the
``schema_lifetime`` fixture): the per-session schema is dropped even when the setup between ``create
schema`` and the fixture's own ``yield`` fails partway through, and a schema of the same name that
already existed is never dropped, because the creation itself is what fails. Both cases run against the
test database on schemas of their own, without disturbing the shared session fixture every other test
in this tree depends on."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager

import psycopg
import pytest
from psycopg import sql

from holomind.persistence.database import Database, resolve_env

SchemaLifetime = Callable[[Database, str], AbstractContextManager[None]]


def _test_database() -> Database:
    dsn = resolve_env("HOLOMIND_TEST_DSN")
    if not dsn:
        pytest.fail("HOLOMIND_TEST_DSN is unset; configure the dedicated test database")
    return Database(dsn)


def _schema_exists(db: Database, schema: str) -> bool:
    with db.transaction() as cursor:
        cursor.execute("select 1 from pg_namespace where nspname = %s", (schema,))
        return cursor.fetchone() is not None


# Marked by hand: these cases open their own connection instead of requesting the ``database`` fixture,
# so the collection hook that marks fixture users would not see them.
@pytest.mark.database
def test_the_schema_is_dropped_even_when_setup_fails_before_yield(schema_lifetime: SchemaLifetime) -> None:
    schema = f"t_cleanup_{secrets.token_hex(8)}"
    with _test_database() as db:
        with pytest.raises(RuntimeError, match="synthetic setup failure"), schema_lifetime(db, schema):
            assert _schema_exists(db, schema)
            raise RuntimeError("synthetic setup failure standing in for a broken migration")
        assert not _schema_exists(db, schema)


@pytest.mark.database
def test_a_schema_that_already_existed_is_refused_and_left_standing(schema_lifetime: SchemaLifetime) -> None:
    """The creation is what fails, so the cleanup never runs: the pre-existing schema keeps the table it
    held. A lifetime whose drop ran for a schema it did not create would take that table with it."""
    schema = f"t_preexisting_{secrets.token_hex(8)}"
    with _test_database() as db:
        with db.transaction() as cursor:
            cursor.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))
            cursor.execute(
                sql.SQL("create table {}.marker (id text primary key)").format(sql.Identifier(schema))
            )
        try:
            with pytest.raises(psycopg.errors.DuplicateSchema), schema_lifetime(db, schema):
                raise AssertionError("the block ran although the schema could not be created")
            assert _schema_exists(db, schema)
            with db.transaction() as cursor:
                cursor.execute(
                    "select 1 from information_schema.tables where table_schema = %s and table_name = 'marker'",
                    (schema,),
                )
                assert cursor.fetchone() is not None
        finally:
            with db.transaction() as cursor:
                cursor.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(schema)))


def test_a_test_that_requests_the_database_fixture_is_marked_database(
    database: Database, request: pytest.FixtureRequest
) -> None:
    assert request.node.get_closest_marker("database") is not None
