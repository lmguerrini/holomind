"""Every reference a repository writes without a foreign key behind it must name a stored row before
the referring row is written: an assertion's evidence citations and its provenance's distillation run,
a citation's manifestation and translation segment, a manifestation's edition and an outbox event's
source record. A missing reference is refused by name -- through ``insert`` and ``supersede`` alike --
and leaves no row; a stored one round-trips. The tables a source record may live in are pinned against
the schema itself."""

from __future__ import annotations

import re

import pytest
from psycopg.types.json import Jsonb

from holomind.domain.documentary import Citation
from holomind.domain.epistemic import EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.domain.identity import mint_id
from holomind.persistence.database import Database
from holomind.persistence.repositories import (
    _CANONICAL_RECORD_TABLES,
    AssertionRepository,
    CitationRepository,
    ManifestationRepository,
    ProjectionEventRepository,
)


def test_passage_index_provenance_references_are_backed_by_foreign_keys(database: Database) -> None:
    """The retrieval projection cannot name source or manifestation rows that the store lacks."""
    with database.transaction() as cursor:
        cursor.execute(
            """
            select a.attname, target.relname
            from pg_constraint pc
            join pg_class local_table on local_table.oid = pc.conrelid
            join pg_class target on target.oid = pc.confrelid
            join unnest(pc.conkey) with ordinality as keys(attnum, position) on true
            join pg_attribute a on a.attrelid = local_table.oid and a.attnum = keys.attnum
            where local_table.relname = 'passage_index' and pc.contype = 'f'
            order by a.attname
            """
        )
        references = set(cursor.fetchall())
    assert references == {("manifestation_id", "manifestation_record"), ("source_id", "source_record")}

_AXES = EpistemicAxes(
    historical_evidence="UNKNOWN",
    noetic_authority="UNKNOWN",
    perennial_resonance="UNKNOWN",
    symbolic_resonance="UNKNOWN",
    lens_relevance="UNKNOWN",
    creative_potential="UNKNOWN",
)


def _citation(manifestation_id: str, **overrides: object) -> Citation:
    fields: dict[str, object] = {
        "id": mint_id(),
        "manifestation_id": manifestation_id,
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 10,
        "quoted_text": "Synthetic evidence witness.",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }
    fields.update(overrides)
    return Citation(**fields)


def _assertion_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "statement": "A synthetic claim whose references are under test.",
        "predicate": Predicate(relation_family="UNKNOWN", normalized_operator="asserts"),
        "participants": (Participant(entity_id="hm.term.synthetic-subject", role="subject", position=0),),
        "claim_type": "interpretive",
        "reading_layer": "UNKNOWN",
        "grounding_mode": "UNKNOWN",
        "axes": _AXES,
        "provenance": Provenance(),
        "temporal": Temporal(temporal_answer="undetermined"),
        "recorded_at": "2026-01-01T00:00:00Z",
        "status": "candidate",
        "interpretation_boundary": "Synthetic test-only assertion.",
        "visibility": "private",
        "rights_class": "RIGHTS_REVIEW_REQUIRED",
        "public_export_allowed": False,
    }
    fields.update(overrides)
    return fields


def _manifestation_fields(edition_id: str) -> dict[str, object]:
    return {
        "edition_id": edition_id,
        "sha256": "0" * 64,
        "storage_uri": "holomind://manifestation/" + "0" * 64,
        "availability": "AVAILABLE",
        "rights_statement": "Synthetic witness.",
        "rights_evidence": "https://example.invalid/rights",
        "public_export_allowed": False,
        "rights_class": "RIGHTS_REVIEW_REQUIRED",
        "format": "text",
    }


def _row_count(database: Database, table: str, row_id: str) -> int:
    with database.transaction() as cursor:
        cursor.execute(f"select count(*) from {table} where id = %s", (row_id,))
        return cursor.fetchone()[0]


def test_an_assertion_citing_a_citation_absent_from_the_store_is_refused_and_leaves_no_row(
    database: Database, stored_manifestation_id: str
) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    unstored = _citation(stored_manifestation_id)
    assertion_id = mint_id()
    with pytest.raises(
        ValueError,
        match=f"assertion {re.escape(assertion_id)} cites 1 citation\\(s\\) absent from the store: "
        f"{re.escape(unstored.id)}$",
    ):
        assertions.insert(**_assertion_fields(id=assertion_id, evidence=(unstored,)))
    assert _row_count(database, "assertion", assertion_id) == 0


def test_the_refusal_names_only_the_absent_citations(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    stored = citations.insert(_citation(stored_manifestation_id))
    unstored = _citation(stored_manifestation_id)
    assertions = AssertionRepository(database, citations)
    with pytest.raises(ValueError) as caught:
        assertions.insert(**_assertion_fields(evidence=(stored, unstored)))
    message = str(caught.value)
    assert message.endswith(f"cites 1 citation(s) absent from the store: {unstored.id}")
    assert stored.id not in message


def test_an_assertion_citing_a_stored_citation_round_trips(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    stored = citations.insert(_citation(stored_manifestation_id))
    assertions = AssertionRepository(database, citations)
    inserted = assertions.insert(**_assertion_fields(evidence=(stored,)))

    fetched = assertions.get(inserted.id)
    assert fetched is not None
    assert [citation.id for citation in fetched.evidence] == [stored.id]
    (chained,) = assertions.history(inserted.id)
    assert [citation.id for citation in chained.evidence] == [stored.id]


def test_supersede_checks_the_evidence_the_same_way(database: Database, stored_manifestation_id: str) -> None:
    citations = CitationRepository(database)
    assertions = AssertionRepository(database, citations)
    original = assertions.insert(**_assertion_fields())
    unstored = _citation(stored_manifestation_id)
    correction_id = mint_id()
    with pytest.raises(ValueError, match="cites 1 citation\\(s\\) absent from the store"):
        assertions.supersede(original.id, **_assertion_fields(id=correction_id, evidence=(unstored,)))
    assert _row_count(database, "assertion", correction_id) == 0
    assert [record.id for record in assertions.history(original.id)] == [original.id]


def test_an_assertion_naming_an_absent_distillation_run_is_refused(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    run_id = mint_id()
    assertion_id = mint_id()
    with pytest.raises(
        ValueError,
        match=f"assertion {re.escape(assertion_id)} names 1 distillation run\\(s\\) absent from the "
        f"store: {re.escape(run_id)}$",
    ):
        assertions.insert(
            **_assertion_fields(id=assertion_id, provenance=Provenance(distillation_run_id=run_id))
        )
    assert _row_count(database, "assertion", assertion_id) == 0


def test_an_assertion_naming_a_stored_distillation_run_round_trips(
    database: Database, stored_distillation_run_id: str
) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    inserted = assertions.insert(
        **_assertion_fields(provenance=Provenance(distillation_run_id=stored_distillation_run_id))
    )
    fetched = assertions.get(inserted.id)
    assert fetched is not None
    assert fetched.provenance.distillation_run_id == stored_distillation_run_id


def test_a_citation_naming_an_absent_manifestation_is_refused_and_leaves_no_row(database: Database) -> None:
    citations = CitationRepository(database)
    manifestation_id = mint_id()
    record = _citation(manifestation_id)
    with pytest.raises(
        ValueError,
        match=f"citation {re.escape(record.id)} names 1 manifestation\\(s\\) absent from the store: "
        f"{re.escape(manifestation_id)}$",
    ):
        citations.insert(record)
    assert _row_count(database, "citation", record.id) == 0


def test_a_citation_naming_a_stored_manifestation_round_trips(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    inserted = citations.insert(_citation(stored_manifestation_id))
    fetched = citations.get(inserted.id)
    assert fetched is not None
    assert fetched.manifestation_id == stored_manifestation_id


def test_a_citation_naming_an_admitted_registry_manifestation_round_trips(database: Database) -> None:
    source_id = mint_id()
    manifestation_id = mint_id()
    # The store binds a citation's rights facts to the named registry manifestation's own record and its
    # bibliographic facts to the owning source_record's own record: this fixture's rows carry the same
    # rights and work/edition shape ``_citation``'s defaults do, so the round trip below exercises
    # reference existence, not those (separately pinned) rights/attribution guards.
    with database.transaction() as cursor:
        cursor.execute(
            "insert into source_record (id, record) values (%s, %s)",
            (source_id, Jsonb({"work": "Synthetic work", "edition": "Synthetic edition"})),
        )
        cursor.execute(
            "insert into manifestation_record (id, source_id, record) values (%s, %s, %s)",
            (
                manifestation_id,
                source_id,
                Jsonb(
                    {
                        "rights_class": "RIGHTS_REVIEW_REQUIRED",
                        "public_export_allowed": False,
                        "licence_id": None,
                        "rights_statement": None,
                        "rights_evidence": None,
                    }
                ),
            ),
        )
    inserted = CitationRepository(database).insert(_citation(manifestation_id))
    assert CitationRepository(database).get(inserted.id) == inserted


def test_a_citation_inventing_public_rights_on_a_private_registry_manifestation_is_refused(
    database: Database,
) -> None:
    source_id = mint_id()
    manifestation_id = mint_id()
    with database.transaction() as cursor:
        cursor.execute("insert into source_record (id, record) values (%s, %s)", (source_id, Jsonb({})))
        cursor.execute(
            "insert into manifestation_record (id, source_id, record) values (%s, %s, %s)",
            (
                manifestation_id,
                source_id,
                Jsonb(
                    {
                        "rights_class": "PRIVATE_RESEARCH_ONLY",
                        "public_export_allowed": False,
                        "licence_id": None,
                        "rights_statement": None,
                        "rights_evidence": None,
                    }
                ),
            ),
        )
    invented = _citation(manifestation_id, rights_class="PUBLIC_DOMAIN", public_export_allowed=True)
    with pytest.raises(ValueError, match="citation rights_class differs from admitted manifestation"):
        CitationRepository(database).insert(invented)
    assert _row_count(database, "citation", invented.id) == 0


def test_a_citation_inventing_the_admitted_sources_work_is_refused(database: Database) -> None:
    """Genuine bytes and genuine rights are not proof of attribution: a citation naming an admitted
    registry manifestation but a false ``work`` must be refused at the store, not merely at approval."""
    source_id = mint_id()
    manifestation_id = mint_id()
    with database.transaction() as cursor:
        cursor.execute(
            "insert into source_record (id, record) values (%s, %s)",
            (source_id, Jsonb({"work": "Synthetic work", "edition": "Synthetic edition"})),
        )
        cursor.execute(
            "insert into manifestation_record (id, source_id, record) values (%s, %s, %s)",
            (
                manifestation_id,
                source_id,
                Jsonb(
                    {
                        "rights_class": "RIGHTS_REVIEW_REQUIRED",
                        "public_export_allowed": False,
                        "licence_id": None,
                        "rights_statement": None,
                        "rights_evidence": None,
                    }
                ),
            ),
        )
    false_work = _citation(manifestation_id, work="A falsely attributed work")
    with pytest.raises(ValueError, match="citation work differs from admitted source"):
        CitationRepository(database).insert(false_work)
    assert _row_count(database, "citation", false_work.id) == 0

    false_edition = _citation(manifestation_id, edition="A falsely attributed edition")
    with pytest.raises(ValueError, match="citation edition differs from admitted source"):
        CitationRepository(database).insert(false_edition)
    assert _row_count(database, "citation", false_edition.id) == 0

    genuine = _citation(manifestation_id)
    inserted = CitationRepository(database).insert(genuine)
    assert CitationRepository(database).get(inserted.id) == inserted


def test_a_citation_naming_a_retired_registry_manifestation_is_refused(database: Database) -> None:
    source_id = mint_id()
    retired_id = mint_id()
    active_id = mint_id()
    rights = {
        "rights_class": "RIGHTS_REVIEW_REQUIRED",
        "public_export_allowed": False,
        "licence_id": None,
        "rights_statement": None,
        "rights_evidence": None,
    }
    with database.transaction() as cursor:
        cursor.execute(
            "insert into source_record (id, record) values (%s, %s)",
            (source_id, Jsonb({"work": "Synthetic work", "edition": "Synthetic edition"})),
        )
        cursor.execute(
            "insert into manifestation_record (id, source_id, record) values (%s, %s, %s)",
            (retired_id, source_id, Jsonb(rights)),
        )
        cursor.execute(
            "insert into manifestation_record (id, supersedes, source_id, record) values (%s, %s, %s, %s)",
            (active_id, retired_id, source_id, Jsonb(rights)),
        )
    retired_citation = _citation(retired_id)
    with pytest.raises(ValueError, match="citation names a retired manifestation"):
        CitationRepository(database).insert(retired_citation)
    assert _row_count(database, "citation", retired_citation.id) == 0
    active_citation = _citation(active_id)
    inserted = CitationRepository(database).insert(active_citation)
    assert CitationRepository(database).get(inserted.id) == inserted


def test_a_citation_naming_an_absent_translation_segment_is_refused(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    segment_id = mint_id()
    record = _citation(stored_manifestation_id, translation_segment_id=segment_id)
    with pytest.raises(
        ValueError,
        match=f"citation {re.escape(record.id)} names 1 translation segment\\(s\\) absent from the "
        f"store: {re.escape(segment_id)}$",
    ):
        citations.insert(record)
    assert _row_count(database, "citation", record.id) == 0


def test_a_citation_naming_a_stored_translation_segment_round_trips(
    database: Database, stored_manifestation_id: str, stored_translation_segment_id: str
) -> None:
    citations = CitationRepository(database)
    inserted = citations.insert(
        _citation(stored_manifestation_id, translation_segment_id=stored_translation_segment_id)
    )
    fetched = citations.get(inserted.id)
    assert fetched is not None
    assert fetched.translation_segment_id == stored_translation_segment_id


def test_a_manifestation_naming_an_absent_edition_is_refused_and_leaves_no_row(database: Database) -> None:
    manifestations = ManifestationRepository(database)
    edition_id = mint_id()
    manifestation_id = mint_id()
    with pytest.raises(
        ValueError,
        match=f"manifestation {re.escape(manifestation_id)} names 1 edition\\(s\\) absent from the "
        f"store: {re.escape(edition_id)}$",
    ):
        manifestations.insert(id=manifestation_id, **_manifestation_fields(edition_id))
    assert _row_count(database, "digital_manifestation", manifestation_id) == 0


def test_a_manifestation_naming_a_stored_edition_round_trips(
    database: Database, stored_edition_id: str
) -> None:
    manifestations = ManifestationRepository(database)
    inserted = manifestations.insert(**_manifestation_fields(stored_edition_id))
    fetched = manifestations.get(inserted.id)
    assert fetched is not None
    assert fetched.edition_id == stored_edition_id


def test_a_projection_event_naming_an_absent_source_record_is_refused_and_leaves_no_row(
    database: Database,
) -> None:
    events = ProjectionEventRepository(database)
    source_id = mint_id()
    event_id = mint_id()
    with pytest.raises(
        ValueError,
        match=f"projection event {re.escape(event_id)} names 1 source record\\(s\\) absent from the "
        f"store: {re.escape(source_id)}$",
    ):
        events.insert(
            id=event_id,
            source_id=source_id,
            projection_kind="graph_snapshot",
            derivation_key="0" * 64,
            recorded_at="2026-01-01T00:00:00Z",
        )
    assert _row_count(database, "projection_event", event_id) == 0


def test_a_projection_event_may_name_a_source_record_in_any_canonical_table(
    database: Database, stored_manifestation_id: str, stored_edition_id: str
) -> None:
    """A citation and an edition live in different canonical tables; either is a source record."""
    citation = CitationRepository(database).insert(_citation(stored_manifestation_id))
    events = ProjectionEventRepository(database)
    for source_id in (citation.id, stored_edition_id):
        inserted = events.insert(
            source_id=source_id,
            projection_kind="graph_snapshot",
            derivation_key="0" * 64,
            recorded_at="2026-01-01T00:00:00Z",
        )
        fetched = events.get(inserted.id)
        assert fetched is not None
        assert fetched.source_id == source_id


def test_a_projection_event_may_name_an_earlier_projection_event_as_its_source(
    database: Database, stored_edition_id: str
) -> None:
    """The outbox is itself a table of the superseding record set: a projection derived from an earlier
    projection event names it, and the existence check finds it there."""
    events = ProjectionEventRepository(database)
    earlier = events.insert(
        source_id=stored_edition_id,
        projection_kind="graph_snapshot",
        derivation_key="1" * 64,
        recorded_at="2026-01-01T00:00:00Z",
    )
    later = events.insert(
        source_id=earlier.id,
        projection_kind="lens_state",
        derivation_key="2" * 64,
        recorded_at="2026-01-01T00:00:00Z",
    )
    stored = events.get(later.id)
    assert stored is not None
    assert stored.source_id == earlier.id


def test_the_canonical_record_tables_match_the_schema(database: Database) -> None:
    """The tables a source record may live in are exactly the tables that carry a ``supersedes``
    column, the outbox included: a table added to the schema without being listed here, or listed here
    without existing, fails."""
    with database.transaction() as cursor:
        cursor.execute(
            """
            select table_name from information_schema.columns
            where table_schema = current_schema() and column_name = 'supersedes'
            """
        )
        reflected = {row[0] for row in cursor.fetchall()}
    assert set(_CANONICAL_RECORD_TABLES) == reflected
    assert len(_CANONICAL_RECORD_TABLES) == len(set(_CANONICAL_RECORD_TABLES)) == 18
