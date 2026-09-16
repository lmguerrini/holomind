"""TRUNCATE bypasses row-level triggers outright, so refuse_canonical_mutation (which only fires on
``update`` or ``delete``) never sees it; refuse_truncate, a statement-level ``before truncate`` trigger
(0004), closes that gap the same way on every append-only table class: a canonical record table, the
projection outbox, and the job queue.

``projection_event``/``job`` are each referenced by a foreign key from their own consumption/event table,
so PostgreSQL itself refuses a lone ``TRUNCATE`` of either one outright (``FeatureNotSupported``) before
any trigger gets a chance to run; both tables of that pair are truncated together instead, which is what
actually exercises ``refuse_truncate`` on the referenced table rather than only PostgreSQL's own
referential-integrity guard."""

from __future__ import annotations

import psycopg
import pytest

from holomind.persistence.database import Database

_APPEND_ONLY_TABLES = ("work", "assertion", "projection_event_consumption", "job_event")
_APPEND_ONLY_TABLE_PAIRS = (
    "projection_event, projection_event_consumption",
    "job, job_event",
)


@pytest.mark.parametrize("table", _APPEND_ONLY_TABLES)
def test_truncate_is_refused(database: Database, table: str) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute(f"truncate {table}")


@pytest.mark.parametrize("tables", _APPEND_ONLY_TABLE_PAIRS)
def test_truncate_is_refused_for_a_table_and_its_own_referencing_table_together(
    database: Database, tables: str
) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute(f"truncate {tables}")
