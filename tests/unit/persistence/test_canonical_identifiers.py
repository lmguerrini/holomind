"""Canonical id columns are plain text identifiers (``holomind.domain.identity.CanonicalId``), not only
uuids: a contract fixture id such as ``hm.assertion.light-projection`` -- the shape every contract fixture
and every imported document actually carries -- persists, supersedes and reads back the same way a minted
UUIDv7 id does, and a whitespace id is refused both by the domain and, independently, by the database
itself. The SQL check on every identifier column mirrors the domain's ``IDENTIFIER_PATTERN`` exactly: an
explicit manifest of the columns is checked against reflection in both directions, every one of them
carries the class the domain pattern spells, and a fixed probe list is refused or admitted identically by
both layers -- a ``\\S`` class, which admits U+0085 and U+FEFF, fails here."""

from __future__ import annotations

import json
from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from holomind.domain.contracts import candidate_from_contract_assertion
from holomind.domain.documentary import Work
from holomind.domain.epistemic import Participant, Predicate, Provenance
from holomind.domain.vocabularies import IDENTIFIER_PATTERN
from holomind.persistence.database import Database
from holomind.persistence.repositories import (
    AssertionRepository,
    CitationRepository,
    ManifestationRepository,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_PATH = REPOSITORY_ROOT / "contracts/fixtures/assertion_v1/valid/light_projection.json"

# The domain pattern ends in a lookahead standing in for an end anchor; the SQL check spells the same
# class with a plain "$", so the expected SQL literal is derived from the domain pattern, never retyped.
_DOMAIN_END = "(?![\\s\\S])"
assert IDENTIFIER_PATTERN.endswith(_DOMAIN_END)
EXPECTED_SQL_IDENTIFIER_PATTERN = IDENTIFIER_PATTERN.removesuffix(_DOMAIN_END) + "$"

# (table, column) -> the columns whose check constraint carries the identifier class: every id and
# supersedes column, every *_id column, and the operational pointer's value. Completeness in both
# directions is enforced by test_identifier_column_manifest_matches_reflection.
_CANONICAL_TABLES = (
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
    "source_record",
    "manifestation_record",
)
IDENTIFIER_COLUMNS: frozenset[tuple[str, str]] = frozenset(
    {(table, column) for table in _CANONICAL_TABLES for column in ("id", "supersedes")}
    | {
        ("digital_manifestation", "edition_id"),
        ("citation", "manifestation_id"),
        ("citation", "translation_segment_id"),
        ("manifestation_record", "source_id"),
        ("projection_event", "id"),
        ("projection_event", "source_id"),
        ("projection_event", "supersedes"),
        ("projection_event_consumption", "id"),
        ("projection_event_consumption", "projection_event_id"),
        ("job", "id"),
        ("job_event", "id"),
        ("job_event", "job_id"),
        ("operational_pointer", "value"),
        ("distillation_event", "id"),
        ("distillation_event", "run_id"),
        ("distillation_event", "source_id"),
        ("distillation_event", "manifestation_id"),
        ("distillation_event", "decision_reference"),
        ("workflow_checkpoint", "id"),
        ("workflow_checkpoint", "run_id"),
        ("workflow_checkpoint", "event_id"),
        ("assertion_candidate", "id"),
        ("candidate_event", "id"),
        ("candidate_event", "candidate_id"),
        ("passage_index", "id"),
        ("passage_index", "passage_id"),
        ("passage_index", "manifestation_id"),
        ("passage_index", "source_id"),
        ("index_build", "id"),
        ("projection_record", "id"),
        ("projection_record", "run_id"),
        ("projection_record", "node_id"),
    }
)

# Assembled from code points so that no invisible character is ever written into this file.
_REFUSED_BY_BOTH_LAYERS: tuple[tuple[str, str], ...] = (
    ("empty", ""),
    ("space", " "),
    ("tab", "\t"),
    ("U+0085", chr(0x0085)),
    ("U+00A0", chr(0x00A0)),
    ("U+1680", chr(0x1680)),
    ("U+2000", chr(0x2000)),
    ("U+200A", chr(0x200A)),
    ("U+2028", chr(0x2028)),
    ("U+2029", chr(0x2029)),
    ("U+202F", chr(0x202F)),
    ("U+205F", chr(0x205F)),
    ("U+3000", chr(0x3000)),
    ("U+FEFF", chr(0xFEFF)),
)
_ADMITTED_BY_BOTH_LAYERS: tuple[tuple[str, str], ...] = (
    ("U+200B", chr(0x200B)),
    ("U+2060", chr(0x2060)),
    ("letters", "hm.work.plain-letters"),
)

_PARTICIPANTS = (Participant(entity_id="hm.term.synthetic-subject", role="subject", position=0),)
_PREDICATE = Predicate(relation_family="UNKNOWN", normalized_operator="asserts")


def _citation_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "manifestation_id": "hm.manifestation.synthetic-light-note",
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 10,
        "quoted_text": "Synthetic evidence for a dotted-slug id.",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }
    fields.update(overrides)
    return fields


def test_contract_fixture_assertion_and_its_synthetic_citation_persist_supersede_and_read_back(
    database: Database, stored_edition_id: str
) -> None:
    document = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert document["id"] == "hm.assertion.light-projection"
    (evidence_id,) = document["evidence"]

    # The manifestation the citation names, stored first under its own dotted-slug id.
    manifestation = ManifestationRepository(database).insert(
        id="hm.manifestation.synthetic-light-note",
        edition_id=stored_edition_id,
        sha256="0" * 64,
        storage_uri="holomind://manifestation/" + "0" * 64,
        availability="AVAILABLE",
        rights_statement="Synthetic stored manifestation.",
        rights_evidence="https://example.invalid/rights",
        public_export_allowed=False,
        rights_class="RIGHTS_REVIEW_REQUIRED",
        format="text",
    )
    assert manifestation.id == "hm.manifestation.synthetic-light-note"

    citations = CitationRepository(database)
    citation = citations.insert(**_citation_fields(id=evidence_id))
    assert citation.id == evidence_id

    assertions = AssertionRepository(database, citations)
    candidate = candidate_from_contract_assertion(
        document,
        provenance=Provenance(),
        predicate=_PREDICATE,
        participants=_PARTICIPANTS,
        citations={evidence_id: citation},
        recorded_at="2026-01-01T00:00:00Z",
    )
    assert candidate.id == "hm.assertion.light-projection"

    original = assertions.insert(candidate)
    assert original.id == "hm.assertion.light-projection"

    fetched = assertions.get(original.id)
    assert fetched is not None
    assert fetched.id == original.id
    assert fetched.statement == document["statement"]

    corrected_id = "hm.assertion.light-projection-corrected"
    corrected_candidate = candidate_from_contract_assertion(
        {
            **document,
            "id": corrected_id,
            "statement": "A corrected synthetic reading.",
            "supersedes": original.id,
        },
        provenance=Provenance(),
        predicate=_PREDICATE,
        participants=_PARTICIPANTS,
        citations={evidence_id: citation},
        recorded_at="2026-01-02T00:00:00Z",
    )
    corrected = assertions.supersede(original.id, corrected_candidate)
    assert corrected.id == corrected_id
    assert corrected.id != original.id

    chain = assertions.history(original.id)
    assert [record.id for record in chain] == [original.id, corrected.id]
    assert chain[0].statement == document["statement"]
    assert chain[1].statement == "A corrected synthetic reading."


def test_a_nul_character_is_refused_by_name_before_any_sql(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The identifier pattern admits U+0000 (nothing in the pinned contracts excludes it), but a text
    column cannot hold it: without a named refusal the write would fail with a bare DataError. The
    repository refuses it before any SQL, wherever it sits in the record -- an id, a quoted text."""
    citations = CitationRepository(database)

    def _refuse_any_write(record: object, supersedes: str | None) -> None:
        raise AssertionError("a row was written although the record had to be refused first")

    monkeypatch.setattr(citations, "_write", _refuse_any_write)
    nul = chr(0)
    with pytest.raises(ValueError, match=r"Citation\.id carries a NUL character"):
        citations.insert(**_citation_fields(id="hm.citation.nul" + nul + "inside"))
    with pytest.raises(ValueError, match=r"Citation\.quoted_text carries a NUL character"):
        citations.insert(**_citation_fields(id="hm.citation.clean", quoted_text="text" + nul + "text"))
    with pytest.raises(ValueError, match=r"Citation\.id carries a NUL character"):
        citations.supersede("hm.citation.clean", **_citation_fields(id="hm.citation.nul" + nul))


def test_a_whitespace_id_is_refused_by_the_domain() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Work(id="hm.work bad-id-with-space", name="Synthetic work")


def test_a_whitespace_id_is_refused_by_sql(database: Database) -> None:
    with pytest.raises(psycopg.errors.CheckViolation), database.transaction() as cursor:
        cursor.execute(
            "insert into work (id, record) values (%s, %s)",
            ("hm.work bad-id-with-space", Jsonb({})),
        )


def test_an_operational_pointer_names_a_dotted_slug_identifier(database) -> None:
    from holomind.persistence.repositories import PointerRepository

    pointers = PointerRepository(database)
    pointers.set("current_corpus_revision_id", "hm.corpus.revision-01")
    assert pointers.get("current_corpus_revision_id") == "hm.corpus.revision-01"


def _domain_admits(probe: str) -> bool:
    """The domain layer, through a record whose ``id`` is a ``CanonicalId`` (the models run the pattern
    with the python-re engine the domain configures; a bare adapter would not)."""
    try:
        Work(id=probe, name="Synthetic work")
    except ValidationError:
        return False
    return True


def _sql_admits(database: Database, probe: str) -> bool:
    try:
        with database.transaction() as cursor:
            cursor.execute("insert into work (id, record) values (%s, %s)", (probe, Jsonb({})))
    except psycopg.errors.CheckViolation as error:
        assert error.diag.constraint_name == "work_id_identifier_check"
        return False
    return True


@pytest.mark.parametrize(
    ("label", "probe"), _REFUSED_BY_BOTH_LAYERS, ids=[l for l, _ in _REFUSED_BY_BOTH_LAYERS]
)
def test_the_identifier_class_refuses_the_probe_in_both_layers(
    database: Database, label: str, probe: str
) -> None:
    assert not _domain_admits(probe), label
    assert not _sql_admits(database, probe), label


@pytest.mark.parametrize(
    ("label", "probe"), _REFUSED_BY_BOTH_LAYERS[1:], ids=[l for l, _ in _REFUSED_BY_BOTH_LAYERS[1:]]
)
def test_the_identifier_class_refuses_the_probe_embedded_in_letters_in_both_layers(
    database: Database, label: str, probe: str
) -> None:
    embedded = "hm.work.a" + probe + "b"
    assert not _domain_admits(embedded), label
    assert not _sql_admits(database, embedded), label


@pytest.mark.parametrize(
    ("label", "probe"), _ADMITTED_BY_BOTH_LAYERS, ids=[l for l, _ in _ADMITTED_BY_BOTH_LAYERS]
)
def test_the_identifier_class_admits_the_probe_in_both_layers(
    database: Database, label: str, probe: str
) -> None:
    assert _domain_admits(probe), label
    assert _sql_admits(database, probe), label


def test_identifier_column_manifest_matches_reflection(database: Database) -> None:
    with database.transaction() as cursor:
        cursor.execute(
            """
            select table_name, column_name from information_schema.columns
            where table_schema = current_schema()
              and table_name <> 'schema_migrations'
              and column_name <> 'licence_id'
              and table_name not in ('checkpoints', 'checkpoint_blobs', 'checkpoint_writes', 'checkpoint_migrations')
              and (
                column_name in ('id', 'supersedes')
                or column_name like '%%\\_id'
                or (table_name = 'operational_pointer' and column_name = 'value')
                or (table_name = 'distillation_event' and column_name = 'decision_reference')
              )
            """
        )
        reflected = {(table, column) for table, column in cursor.fetchall()}
    assert len(IDENTIFIER_COLUMNS) == 66
    assert reflected == IDENTIFIER_COLUMNS


@pytest.mark.parametrize(
    ("table", "column"), sorted(IDENTIFIER_COLUMNS), ids=[f"{t}.{c}" for t, c in sorted(IDENTIFIER_COLUMNS)]
)
def test_every_identifier_column_check_spells_the_domain_class(
    database: Database, table: str, column: str
) -> None:
    with database.transaction() as cursor:
        cursor.execute(
            """
            select pg_get_constraintdef(c.oid)
            from pg_constraint c
            join pg_class r on r.oid = c.conrelid
            join pg_namespace n on n.oid = r.relnamespace
            where n.nspname = current_schema() and r.relname = %s and c.conname = %s and c.contype = 'c'
            """,
            (table, f"{table}_{column}_identifier_check"),
        )
        rows = cursor.fetchall()
    assert len(rows) == 1, (table, column)
    (definition,) = rows[0]
    assert f"({column} ~ '{EXPECTED_SQL_IDENTIFIER_PATTERN}'::text)" in definition
