"""Every append-only table, from one explicit list: ``APPEND_ONLY_TABLES`` names every table the
migrations keep append-only and is checked against ``pg_tables`` of the migrated schema in both
directions (together with the single mutable table and the bookkeeping table, it is the whole schema),
and every one of them is proven to refuse UPDATE, DELETE and TRUNCATE and to replace a forged server
stamp with its own instant, on a real row. A trigger removed from any one table turns its own case red.

``projection_event`` and ``job`` are each referenced by a foreign key from their own consumption/event
table, so PostgreSQL refuses a lone ``TRUNCATE`` of either outright (``FeatureNotSupported``) before any
trigger runs; both tables of such a pair are truncated together instead, which is what actually reaches
``refuse_truncate`` on the referenced table. Because that statement can only prove that one of the pair
refuses, a reflection case over ``pg_trigger`` pins the three guard triggers on every table separately.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from holomind.domain.identity import mint_id
from holomind.persistence.database import Database


def _server_now(database: Database) -> datetime:
    """The server's own clock: the bounds around a server-stamped instant must come from the clock that
    stamps it, not from the client's, which may drift on a cluster hosted elsewhere."""
    with database.transaction() as cursor:
        cursor.execute("select clock_timestamp()")
        return cursor.fetchone()[0]


APPEND_ONLY_TABLES: tuple[str, ...] = (
    "work",
    "author",
    "tradition",
    "edition",
    "digital_manifestation",
    "passage_revision",
    "translation_segment_revision",
    "citation",
    "assertion",
    "configuration",
    "review_decision",
    "specification_record",
    "corpus_revision",
    "distillation_run",
    "derived_artifact",
    "projection_event",
    "projection_event_consumption",
    "job",
    "job_event",
    "source_record",
    "manifestation_record",
    "distillation_event",
    "workflow_checkpoint",
    "assertion_candidate",
    "candidate_event",
    "passage_index",
    "index_build",
    "projection_record",
)
MUTABLE_TABLES: tuple[str, ...] = ("operational_pointer",)
BOOKKEEPING_TABLES: tuple[str, ...] = ("schema_migrations",)
# LangGraph owns these checkpoint implementation tables. They are neither
# canonical HoloMind records nor an alternative source of domain truth.
_LANGGRAPH_CHECKPOINTER_TABLES = frozenset(
    ("checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations")
)

# The append-only tables that carry a supersedes column: every canonical record table and the outbox.
SUPERSEDES_TABLES: tuple[str, ...] = tuple(
    table
    for table in APPEND_ONLY_TABLES
    if table
    not in (
        "projection_event_consumption",
        "job",
        "job_event",
        "distillation_event",
        "workflow_checkpoint",
        "candidate_event",
        "assertion_candidate",
        "passage_index",
        "index_build",
        "projection_record",
    )
)

# The column stamp_recorded_at / stamp_consumed_at overwrites on insert.
_STAMPED_COLUMN: dict[str, str] = {"projection_event_consumption": "consumed_at"}
_STAMP_FUNCTION: dict[str, str] = {"projection_event_consumption": "stamp_consumed_at"}
# The referenced table of a foreign-key pair can only be truncated together with its referencing table.
_TRUNCATE_STATEMENT: dict[str, str] = {
    "projection_event": "truncate projection_event, projection_event_consumption",
    "job": "truncate job, job_event",
    "source_record": "truncate source_record, manifestation_record, distillation_event, workflow_checkpoint, passage_index",
    "manifestation_record": "truncate manifestation_record, distillation_event, workflow_checkpoint, passage_index",
    "distillation_run": "truncate distillation_run, distillation_event, workflow_checkpoint, projection_record",
    "distillation_event": "truncate distillation_event, workflow_checkpoint",
    "assertion_candidate": "truncate assertion_candidate, candidate_event",
}

# tgtype bits (pg_trigger): row-level, before, and the events the trigger fires on.
_ROW, _BEFORE, _INSERT, _DELETE, _UPDATE, _TRUNCATE = 1, 2, 4, 8, 16, 32

_FORGED_STAMP = datetime(2000, 1, 1, tzinfo=UTC)
# A consumer kind / job kind of this file's own, so a seeded outbox row or job never shows up as pending
# or claimable to a test elsewhere in the session that drains a kind it believes it owns.
_PROBE_KIND = "append_only_probe_kind"


def _minimal_columns(database: Database, table: str) -> dict[str, object]:
    """Every not-null column of ``table`` without a default, plus the id; a referencing table gets a
    freshly seeded row of the table it references."""
    if table == "digital_manifestation":
        return {
            "id": mint_id(),
            "edition_id": mint_id(),
            "sha256": "0" * 64,
            "storage_uri": "holomind://manifestation/" + "0" * 64,
            "availability": "AVAILABLE",
            "rights_statement": "synthetic",
            "rights_evidence": "synthetic",
            "public_export_allowed": False,
            "rights_class": "RIGHTS_REVIEW_REQUIRED",
            "format": "text",
        }
    if table == "citation":
        return {
            "id": mint_id(),
            "manifestation_id": mint_id(),
            "content_digest": "0" * 64,
            "start_byte": 0,
            "end_byte": 1,
            "quoted_text": "s",
            "language": "en",
            "work": "synthetic",
            "edition": "synthetic",
            "rights_class": "RIGHTS_REVIEW_REQUIRED",
        }
    if table == "assertion":
        return {
            "id": mint_id(),
            "statement": "synthetic",
            "predicate": Jsonb({}),
            "participants": Jsonb([]),
            "claim_type": "interpretive",
            "reading_layer": "UNKNOWN",
            "grounding_mode": "UNKNOWN",
            "axes": Jsonb({}),
            "provenance": Jsonb({}),
            "status": "candidate",
            "interpretation_boundary": "synthetic",
            "visibility": "private",
            "rights_class": "RIGHTS_REVIEW_REQUIRED",
            "public_export_allowed": False,
        }
    if table == "projection_event":
        return {
            "id": mint_id(),
            "kind": _PROBE_KIND,
            "source_id": mint_id(),
            "projection_kind": "graph_snapshot",
            "derivation_key": "0" * 64,
        }
    if table == "projection_event_consumption":
        return {"id": mint_id(), "projection_event_id": _seed(database, "projection_event")}
    if table == "job":
        return {"id": mint_id(), "kind": _PROBE_KIND, "payload": Jsonb({})}
    if table == "job_event":
        return {"id": mint_id(), "job_id": _seed(database, "job"), "event_type": "completed"}
    if table == "distillation_event":
        source_id = _seed(database, "source_record")
        manifestation_id = mint_id()
        event_digest = hashlib.sha256(mint_id().encode("ascii")).hexdigest()
        _insert(
            database,
            "manifestation_record",
            {"id": manifestation_id, "source_id": source_id, "record": Jsonb({})},
        )
        return {
            "id": mint_id(),
            "run_id": _seed(database, "distillation_run"),
            "sequence": 0,
            "kind": "RUN_STARTED",
            "state": "RUNNING",
            "derivation_key": event_digest,
            "source_id": source_id,
            "manifestation_id": manifestation_id,
            "rights_class": "ORIGINAL",
            "record": Jsonb({}),
        }
    if table == "workflow_checkpoint":
        event_id = _seed(database, "distillation_event")
        with database.transaction() as cursor:
            cursor.execute("select run_id from distillation_event where id = %s", (event_id,))
            (run_id,) = cursor.fetchone()
        return {
            "id": mint_id(),
            "run_id": run_id,
            "event_id": event_id,
            "node_name": "nigredo_acquire",
            "state": "RUNNING",
            "last_sequence": 0,
            "derivation_key": "0" * 64,
            "record": Jsonb({}),
        }
    if table == "assertion_candidate":
        return {"id": mint_id(), "disposition": "proposed", "record": Jsonb({})}
    if table == "candidate_event":
        return {
            "id": mint_id(),
            "candidate_id": _seed(database, "assertion_candidate"),
            "kind": "PROPOSED",
            "record": Jsonb({}),
        }
    if table == "passage_index":
        source_id = _seed(database, "source_record")
        manifestation_id = mint_id()
        _insert(
            database,
            "manifestation_record",
            {"id": manifestation_id, "source_id": source_id, "record": Jsonb({})},
        )
        return {
            "id": mint_id(),
            "passage_id": mint_id(),
            "derivation_key": hashlib.sha256(mint_id().encode()).hexdigest(),
            "manifestation_id": manifestation_id,
            "source_id": source_id,
            "content_digest": hashlib.sha256(mint_id().encode()).hexdigest(),
            "start_byte": 0,
            "end_byte": 1,
            "language": "en",
            "tier": "TIER_0",
            "rights_class": "ORIGINAL",
            "public_export_allowed": False,
            "tsv": "'synthetic':1",
            "embedding": "[" + ",".join("0" for _ in range(384)) + "]",
            "index_fingerprint": hashlib.sha256(mint_id().encode()).hexdigest(),
            "record": Jsonb({}),
        }
    if table == "projection_record":
        return {
            "id": mint_id(),
            "run_id": _seed(database, "distillation_run"),
            "node_id": mint_id(),
            "mode": "SOURCE_LITERAL",
            "plan_derivation_key": hashlib.sha256(mint_id().encode()).hexdigest(),
            "bundle_status": "unavailable: facet computation not integrated at this base",
        }
    if table == "index_build":
        return {
            "id": mint_id(),
            "index_fingerprint": hashlib.sha256(mint_id().encode()).hexdigest(),
            "corpus_revision_digest": hashlib.sha256(mint_id().encode()).hexdigest(),
            "row_count": 0,
            "parameters": Jsonb({}),
            "record": Jsonb({}),
        }
    return {"id": mint_id(), "record": Jsonb({})}


def _insert(database: Database, table: str, columns: dict[str, object], returning: str | None = None):
    statement = sql.SQL("insert into {} ({}) values ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(name) for name in columns),
        sql.SQL(", ").join(sql.Placeholder(name) for name in columns),
    )
    if returning is not None:
        statement = statement + sql.SQL(" returning {}").format(sql.Identifier(returning))
    with database.transaction() as cursor:
        cursor.execute(statement, columns)
        return cursor.fetchone() if returning is not None else None


def _seed(database: Database, table: str) -> str:
    columns = _minimal_columns(database, table)
    _insert(database, table, columns)
    return str(columns["id"])


def _tables(database: Database) -> set[str]:
    with database.transaction() as cursor:
        cursor.execute("select tablename from pg_tables where schemaname = current_schema()")
        return {row[0] for row in cursor.fetchall()} - _LANGGRAPH_CHECKPOINTER_TABLES


def test_the_append_only_manifest_and_pg_tables_agree_in_both_directions(database: Database) -> None:
    assert len(APPEND_ONLY_TABLES) == 28
    assert _tables(database) == set(APPEND_ONLY_TABLES) | set(MUTABLE_TABLES) | set(BOOKKEEPING_TABLES)


def test_the_supersedes_manifest_and_information_schema_agree_in_both_directions(
    database: Database,
) -> None:
    with database.transaction() as cursor:
        cursor.execute(
            """
            select table_name from information_schema.columns
            where table_schema = current_schema() and column_name = 'supersedes'
            """
        )
        reflected = {row[0] for row in cursor.fetchall()}
    assert len(SUPERSEDES_TABLES) == 18
    assert reflected == set(SUPERSEDES_TABLES)


@pytest.mark.parametrize("table", APPEND_ONLY_TABLES)
def test_update_is_refused(database: Database, table: str) -> None:
    row_id = _seed(database, table)
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute(
            sql.SQL("update {} set id = id where id = %s").format(sql.Identifier(table)), (row_id,)
        )


@pytest.mark.parametrize("table", APPEND_ONLY_TABLES)
def test_delete_is_refused(database: Database, table: str) -> None:
    row_id = _seed(database, table)
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute(sql.SQL("delete from {} where id = %s").format(sql.Identifier(table)), (row_id,))


@pytest.mark.parametrize("table", APPEND_ONLY_TABLES)
def test_truncate_is_refused(database: Database, table: str) -> None:
    statement = _TRUNCATE_STATEMENT.get(table, f"truncate {table}")
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute(statement)


@pytest.mark.parametrize("table", APPEND_ONLY_TABLES)
def test_a_forged_stamp_is_replaced_by_the_server_instant(database: Database, table: str) -> None:
    stamped = _STAMPED_COLUMN.get(table, "recorded_at")
    columns = {**_minimal_columns(database, table), stamped: _FORGED_STAMP}
    before = _server_now(database)
    (returned,) = _insert(database, table, columns, returning=stamped)
    after = _server_now(database)
    assert returned != _FORGED_STAMP
    assert before <= returned <= after


@pytest.mark.parametrize("table", APPEND_ONLY_TABLES)
def test_every_append_only_table_carries_its_three_guard_triggers(database: Database, table: str) -> None:
    """refuse_mutation (before update or delete, per row), refuse_truncate (before truncate, per
    statement) and the stamping trigger (before insert, per row), each bound to its own function --
    pinned by reflection so a trigger dropped from a table a pair statement masks is still caught.

    ``assertion`` carries a fourth guard, ``refuse_unreviewed_approval`` (before insert or update, per
    row): an approved row is a store invariant at the table itself, not only through the repository that
    usually writes it."""
    with database.transaction() as cursor:
        cursor.execute(
            """
            select t.tgname, t.tgtype, t.tgfoid::regproc::text
            from pg_trigger t
            join pg_class c on c.oid = t.tgrelid
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = current_schema() and c.relname = %s and not t.tgisinternal
            """,
            (table,),
        )
        triggers = {name: (tgtype, function) for name, tgtype, function in cursor.fetchall()}
    stamp_function = _STAMP_FUNCTION.get(table, "stamp_recorded_at")
    expected = {"refuse_mutation", "refuse_truncate", stamp_function}
    if table == "assertion":
        expected.add("refuse_unreviewed_approval")
    assert set(triggers) == expected
    mutation_type, mutation_function = triggers["refuse_mutation"]
    assert mutation_type & (_ROW | _BEFORE | _UPDATE | _DELETE) == _ROW | _BEFORE | _UPDATE | _DELETE
    assert mutation_function == "refuse_canonical_mutation"
    truncate_type, truncate_function = triggers["refuse_truncate"]
    assert truncate_type & (_BEFORE | _TRUNCATE) == _BEFORE | _TRUNCATE
    assert truncate_type & _ROW == 0
    assert truncate_function == "refuse_canonical_mutation"
    stamp_type, stamp_bound_function = triggers[stamp_function]
    assert stamp_type & (_ROW | _BEFORE | _INSERT) == _ROW | _BEFORE | _INSERT
    assert stamp_bound_function == stamp_function
    if table == "assertion":
        approval_type, approval_function = triggers["refuse_unreviewed_approval"]
        assert approval_type & (_ROW | _BEFORE | _INSERT | _UPDATE) == _ROW | _BEFORE | _INSERT | _UPDATE
        assert approval_function == "refuse_unreviewed_approval"


def test_operational_pointer_is_the_single_mutable_table(database: Database) -> None:
    name = f"synthetic_pointer_{mint_id()}"
    with database.transaction() as cursor:
        cursor.execute("insert into operational_pointer (name, value) values (%s, %s)", (name, mint_id()))
        cursor.execute("update operational_pointer set value = %s where name = %s", (mint_id(), name))
        assert cursor.rowcount == 1
        cursor.execute("delete from operational_pointer where name = %s", (name,))
        assert cursor.rowcount == 1
        cursor.execute(
            """
            select count(*) from pg_trigger t
            join pg_class c on c.oid = t.tgrelid
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = current_schema() and c.relname = 'operational_pointer' and not t.tgisinternal
            """
        )
        assert cursor.fetchone() == (0,)


@pytest.mark.parametrize("table", SUPERSEDES_TABLES)
def test_a_row_that_supersedes_itself_is_refused_by_sql(database: Database, table: str) -> None:
    columns = _minimal_columns(database, table)
    columns["supersedes"] = columns["id"]
    with pytest.raises(psycopg.errors.CheckViolation) as excinfo:
        _insert(database, table, columns)
    assert excinfo.value.diag.constraint_name == f"{table}_supersedes_not_self_check"
