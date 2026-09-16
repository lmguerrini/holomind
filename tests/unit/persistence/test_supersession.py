"""Insert, supersede, and read the lineage back in breadth-first order from the root; canonical rows
refuse update and delete outright; a record never supersedes itself (refused in Python before any SQL,
and separately by the database's own check), and a lineage that cycles terminates ``history()`` with a
named error instead of looping."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg.types.json import Jsonb

from holomind.domain._base import CanonicalRecord
from holomind.domain.derived import ProjectionEvent
from holomind.domain.documentary import Citation, DigitalManifestation, HumanAnchor
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.domain.identity import mint_id
from holomind.persistence.database import Database
from holomind.persistence.repositories import (
    AssertionRepository,
    CitationRepository,
    ManifestationRepository,
    ProjectionEventRepository,
    _AppendOnlyRepository,
)


def _server_now(database: Database) -> datetime:
    """The server's own clock: the bounds around a server-stamped instant must come from the clock that
    stamps it, not from the client's, which may drift on a cluster hosted elsewhere."""
    with database.transaction() as cursor:
        cursor.execute("select clock_timestamp()")
        return cursor.fetchone()[0]


# The 8-4-4-4-12 hex shape mint_id() produces, with the version-7 nibble and the RFC 9562 variant bits
# it sets fixed in place.
_UUID_V7_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")

_AXES = EpistemicAxes(
    historical_evidence="UNKNOWN",
    noetic_authority="UNKNOWN",
    perennial_resonance="UNKNOWN",
    symbolic_resonance="UNKNOWN",
    lens_relevance="UNKNOWN",
    creative_potential="UNKNOWN",
)


def _assertion_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "statement": "A synthetic claim, for testing only.",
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


def test_insert_supersede_and_history_are_oldest_first(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    original = assertions.insert(**_assertion_fields())
    corrected = assertions.supersede(original.id, **_assertion_fields(statement="A corrected claim."))

    assert original.id != corrected.id
    assert corrected.supersedes == original.id

    chain = assertions.history(original.id)
    assert [record.id for record in chain] == [original.id, corrected.id]
    assert chain[0].statement == "A synthetic claim, for testing only."
    assert chain[1].statement == "A corrected claim."
    # history() found via either end of the chain names the same lineage.
    assert [record.id for record in assertions.history(corrected.id)] == [original.id, corrected.id]


def test_superseded_rows_own_recorded_at_never_changes(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    original = assertions.insert(**_assertion_fields())

    def _stored_recorded_at() -> object:
        with database.transaction() as cursor:
            cursor.execute("select recorded_at from assertion where id = %s", (original.id,))
            return cursor.fetchone()[0]

    before = _stored_recorded_at()
    assertions.supersede(original.id, **_assertion_fields(statement="First correction."))
    assertions.supersede(original.id, **_assertion_fields(statement="Second correction, same parent."))
    after = _stored_recorded_at()
    assert before == after


def test_the_returned_record_carries_the_stored_recorded_at_not_the_callers(database: Database) -> None:
    """``insert`` and ``supersede`` hand back the record stamped with the instant the store produced --
    the same value the row holds -- in place of the ``recorded_at`` the caller supplied."""
    assertions = AssertionRepository(database, CitationRepository(database))
    placeholder = "2000-01-01T00:00:00Z"
    original = assertions.insert(**_assertion_fields(recorded_at=placeholder))
    corrected = assertions.supersede(original.id, **_assertion_fields(recorded_at=placeholder))
    for record in (original, corrected):
        assert record.recorded_at != placeholder
        with database.transaction() as cursor:
            cursor.execute("select recorded_at from assertion where id = %s", (record.id,))
            stored = cursor.fetchone()[0]
        assert record.recorded_at == stored.astimezone(UTC).isoformat().replace("+00:00", "Z")


def test_a_citation_with_a_human_anchor_and_aliases_round_trips_through_jsonb(
    database: Database, stored_manifestation_id: str
) -> None:
    """The JSON-shaped columns are validated back in JSON mode: a jsonb object becomes the anchor
    submodel and a jsonb array the aliases tuple, at every nesting level, with nothing rebuilt by hand."""
    citations = CitationRepository(database)
    inserted = citations.insert(
        _citation_record(mint_id(), stored_manifestation_id).model_copy(
            update={"human_anchor": HumanAnchor(page="12", line="3"), "aliases": ("first", "second")}
        )
    )
    fetched = citations.get(inserted.id)
    assert fetched is not None
    assert fetched.human_anchor == HumanAnchor(page="12", line="3")
    assert fetched.aliases == ("first", "second")


def test_recorded_at_is_stamped_by_the_server_even_through_raw_sql(database: Database) -> None:
    """A ``before insert`` trigger replaces whatever ``recorded_at`` a caller supplies -- including a
    raw SQL insert that never goes through the repository at all -- with the server's own
    ``clock_timestamp()``."""
    assertion_id = mint_id()
    placeholder = "2000-01-01T00:00:00+00:00"
    before = _server_now(database)
    with database.transaction() as cursor:
        cursor.execute(
            """
            insert into assertion (
              id, recorded_at, temporal_answer, statement, predicate, participants, claim_type,
              reading_layer, grounding_mode, axes, provenance, status, interpretation_boundary,
              visibility, rights_class, public_export_allowed
            ) values (
              %(id)s, %(recorded_at)s, 'undetermined', %(statement)s, %(predicate)s, %(participants)s,
              %(claim_type)s, %(reading_layer)s, %(grounding_mode)s, %(axes)s, %(provenance)s,
              %(status)s, %(interpretation_boundary)s, %(visibility)s, %(rights_class)s,
              %(public_export_allowed)s
            )
            returning recorded_at
            """,
            {
                "id": assertion_id,
                "recorded_at": placeholder,
                "statement": "A synthetic claim whose recorded_at a caller tried to forge.",
                "predicate": Jsonb({"relation_family": "UNKNOWN", "normalized_operator": "asserts"}),
                "participants": Jsonb(
                    [{"entity_id": "hm.term.synthetic-subject", "role": "subject", "position": 0}]
                ),
                "claim_type": "interpretive",
                "reading_layer": "UNKNOWN",
                "grounding_mode": "UNKNOWN",
                "axes": Jsonb(
                    {
                        "historical_evidence": "UNKNOWN",
                        "noetic_authority": "UNKNOWN",
                        "perennial_resonance": "UNKNOWN",
                        "symbolic_resonance": "UNKNOWN",
                        "lens_relevance": "UNKNOWN",
                        "creative_potential": "UNKNOWN",
                    }
                ),
                "provenance": Jsonb({}),
                "status": "candidate",
                "interpretation_boundary": "Synthetic test-only assertion.",
                "visibility": "private",
                "rights_class": "RIGHTS_REVIEW_REQUIRED",
                "public_export_allowed": False,
            },
        )
        returned = cursor.fetchone()[0]
    after = _server_now(database)

    with database.transaction() as cursor:
        cursor.execute("select recorded_at from assertion where id = %s", (assertion_id,))
        stored = cursor.fetchone()[0]

    assert before <= returned <= after
    assert stored == returned


def test_history_from_every_entry_point_of_a_branched_lineage_returns_every_branch(
    database: Database,
) -> None:
    """The root is superseded twice, once into a child (itself further superseded into a grandchild)
    and once, separately, into a sibling of that child: history() from any of the four must answer with
    the same four rows -- not only the ones descending from whichever entry point was asked -- in
    breadth-first order from the root: root, child, sibling (the root's two direct successors, by
    recorded_at), then the grandchild."""
    assertions = AssertionRepository(database, CitationRepository(database))
    root = assertions.insert(**_assertion_fields(statement="root"))
    child = assertions.supersede(root.id, **_assertion_fields(statement="child"))
    grandchild = assertions.supersede(child.id, **_assertion_fields(statement="grandchild"))
    sibling = assertions.supersede(root.id, **_assertion_fields(statement="sibling"))

    expected = (root.id, child.id, sibling.id, grandchild.id)
    for entry_point in (root.id, child.id, grandchild.id, sibling.id):
        chain = assertions.history(entry_point)
        assert tuple(record.id for record in chain) == expected, entry_point


def test_history_is_empty_for_an_id_no_row_carries(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    assert assertions.history(mint_id()) == ()


def test_assertion_refuses_update(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    record = assertions.insert(**_assertion_fields())
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute("update assertion set statement = 'mutated' where id = %s", (record.id,))


def test_assertion_refuses_delete(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    record = assertions.insert(**_assertion_fields())
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), database.transaction() as cursor:
        cursor.execute("delete from assertion where id = %s", (record.id,))


def test_insert_refuses_a_record_whose_supersedes_field_is_already_set(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    original = assertions.insert(**_assertion_fields())
    with pytest.raises(ValueError, match="use supersede"):
        assertions.insert(**_assertion_fields(supersedes=original.id))


def test_supersede_refuses_a_record_whose_own_supersedes_differs_from_old_id(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    original = assertions.insert(**_assertion_fields())
    other_lineage = assertions.insert(**_assertion_fields(statement="An unrelated lineage."))
    mismatched = Assertion(
        **_assertion_fields(id=mint_id(), supersedes=other_lineage.id, statement="Mismatched parent.")
    )
    with pytest.raises(ValueError, match="record.supersedes does not match old_id"):
        assertions.supersede(original.id, record=mismatched)


def test_build_mints_a_uuidv7_id_only_when_built_from_fields_without_one(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    built = assertions._build(None, _assertion_fields())
    assert _UUID_V7_PATTERN.match(built.id)


def test_build_keeps_a_records_own_id_and_never_mints_one_for_it(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    record = Assertion(**_assertion_fields(id="hm.assertion.synthetic-fixed-id"))
    built = assertions._build(record, {})
    assert built.id == "hm.assertion.synthetic-fixed-id"


def test_build_refuses_a_record_given_together_with_fields(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    record = Assertion(**_assertion_fields(id="hm.assertion.synthetic-fixed-id"))
    with pytest.raises(TypeError, match="pass either a record or fields, not both"):
        assertions._build(record, {"statement": "a second, conflicting statement"})


def test_get_returns_none_for_a_missing_id(database: Database) -> None:
    assertions = AssertionRepository(database, CitationRepository(database))
    assert assertions.get(mint_id()) is None


def test_assertion_from_row_refuses_an_evidence_id_with_no_stored_citation_row(database: Database) -> None:
    # Inserted directly with raw SQL rather than through AssertionRepository.insert(), which refuses an
    # evidence id with no stored citation row before writing: this is the only way to get a row whose
    # evidence array names a citation id with no stored row behind it, the shape the read side guards.
    assertions = AssertionRepository(database, CitationRepository(database))
    missing_citation_id = mint_id()
    assertion_id = mint_id()
    with database.transaction() as cursor:
        cursor.execute(
            """
            insert into assertion (
              id, temporal_answer, statement, predicate, participants, claim_type, reading_layer,
              grounding_mode, axes, evidence, provenance, status, interpretation_boundary, visibility,
              rights_class, public_export_allowed
            ) values (
              %(id)s, 'undetermined', %(statement)s, %(predicate)s, %(participants)s, %(claim_type)s,
              %(reading_layer)s, %(grounding_mode)s, %(axes)s, %(evidence)s, %(provenance)s, %(status)s,
              %(interpretation_boundary)s, %(visibility)s, %(rights_class)s, %(public_export_allowed)s
            )
            """,
            {
                "id": assertion_id,
                "statement": "A synthetic claim referencing a missing citation.",
                "predicate": Jsonb({"relation_family": "UNKNOWN", "normalized_operator": "asserts"}),
                "participants": Jsonb(
                    [{"entity_id": "hm.term.synthetic-subject", "role": "subject", "position": 0}]
                ),
                "claim_type": "interpretive",
                "reading_layer": "UNKNOWN",
                "grounding_mode": "UNKNOWN",
                "axes": Jsonb(
                    {
                        "historical_evidence": "UNKNOWN",
                        "noetic_authority": "UNKNOWN",
                        "perennial_resonance": "UNKNOWN",
                        "symbolic_resonance": "UNKNOWN",
                        "lens_relevance": "UNKNOWN",
                        "creative_potential": "UNKNOWN",
                    }
                ),
                "evidence": Jsonb([missing_citation_id]),
                "provenance": Jsonb({}),
                "status": "candidate",
                "interpretation_boundary": "Synthetic test-only assertion.",
                "visibility": "private",
                "rights_class": "RIGHTS_REVIEW_REQUIRED",
                "public_export_allowed": False,
            },
        )

    with pytest.raises(ValueError, match="assertion references a citation id with no stored row"):
        assertions.get(assertion_id)


def _citation_record(id: str, reference_id: str) -> Citation:
    return Citation(
        id=id,
        manifestation_id=reference_id,
        content_digest="0" * 64,
        start_byte=0,
        end_byte=10,
        quoted_text="Synthetic self-supersession witness.",
        language="en",
        temporal_answer="undetermined",
        recorded_at="2026-01-01T00:00:00Z",
        work="Synthetic work",
        edition="Synthetic edition",
    )


def _manifestation_record(id: str, reference_id: str) -> DigitalManifestation:
    return DigitalManifestation(
        id=id,
        edition_id=reference_id,
        sha256="0" * 64,
        storage_uri="holomind://manifestation/" + "0" * 64,
        availability="AVAILABLE",
        rights_statement="Synthetic witness.",
        rights_evidence="https://example.invalid/rights",
        public_export_allowed=False,
        rights_class="RIGHTS_REVIEW_REQUIRED",
        format="text",
    )


def _projection_event_record(id: str, reference_id: str) -> ProjectionEvent:
    return ProjectionEvent(
        id=id,
        source_id=reference_id,
        projection_kind="graph_snapshot",
        derivation_key="0" * 64,
        recorded_at="2026-01-01T00:00:00Z",
    )


def _assertion_record(id: str, reference_id: str) -> Assertion:
    # An assertion without evidence names no stored row; the reference is unused.
    return Assertion(**_assertion_fields(id=id))


# Repository factory, record factory and the fixture holding the stored row the record must name, per
# record type: the three types with no domain guard against self-supersession, and Assertion, whose
# domain guard only sees its own supersedes field, never old_id.
_SELF_SUPERSESSION_CASES: dict[
    str,
    tuple[Callable[[Database], _AppendOnlyRepository], Callable[[str, str], CanonicalRecord], str],
] = {
    "Citation": (CitationRepository, _citation_record, "stored_manifestation_id"),
    "DigitalManifestation": (ManifestationRepository, _manifestation_record, "stored_edition_id"),
    "ProjectionEvent": (ProjectionEventRepository, _projection_event_record, "stored_edition_id"),
    "Assertion": (
        lambda db: AssertionRepository(db, CitationRepository(db)),
        _assertion_record,
        "stored_edition_id",
    ),
}


@pytest.mark.parametrize("record_type", sorted(_SELF_SUPERSESSION_CASES))
def test_supersede_refuses_a_record_whose_id_is_old_id_before_any_sql(
    database: Database, record_type: str, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    make_repository, make_record, reference_fixture = _SELF_SUPERSESSION_CASES[record_type]
    reference_id = request.getfixturevalue(reference_fixture)
    repository = make_repository(database)
    original = repository.insert(make_record(mint_id(), reference_id))

    def _refuse_any_write(record: object, supersedes: str | None) -> None:
        raise AssertionError("a row was written although the record had to be refused first")

    monkeypatch.setattr(repository, "_write", _refuse_any_write)
    with pytest.raises(ValueError, match=f"a record cannot supersede itself: {re.escape(original.id)}"):
        repository.supersede(original.id, make_record(original.id, reference_id))


def test_history_terminates_on_a_two_row_cycle_with_the_named_error(database: Database) -> None:
    """Two rows naming each other, written by one multi-row insert -- the only way past the foreign key
    and the not-self check -- must not send history() into an endless walk from either row."""
    first, second = mint_id(), mint_id()
    with database.transaction() as cursor:
        cursor.execute(
            """
            insert into projection_event (id, supersedes, kind, source_id, projection_kind, derivation_key)
            values (%(first)s, %(second)s, 'graph_snapshot', %(source)s, 'graph_snapshot', %(key)s),
                   (%(second)s, %(first)s, 'graph_snapshot', %(source)s, 'graph_snapshot', %(key)s)
            """,
            {"first": first, "second": second, "source": mint_id(), "key": "0" * 64},
        )
    events = ProjectionEventRepository(database)
    for entry_point in (first, second):
        with pytest.raises(ValueError, match="supersession lineage contains a cycle: projection_event"):
            events.history(entry_point)
        # The error names the upward walk that closed the loop: from the entry point through the row it
        # supersedes and back -- both rows, the entry point first.
        with pytest.raises(ValueError) as caught:
            events.history(entry_point)
        assert str(caught.value).endswith(
            f"rows {entry_point} -> {first if entry_point == second else second} -> {entry_point}"
        )
