"""``valid_from``/``valid_to`` are persisted verbatim, as the domain's own string, in a ``_text`` column;
the ``timestamptz`` column beside it is only a derived value for range queries, and is ``NULL`` whenever
the domain value has no real calendar instant to widen to (a BCE year). A read-back reconstructs the
record from the ``_text`` column, so a year, a year-month, a date, a datetime and a BCE value all
round-trip unchanged, not merely as a widened approximation."""

from __future__ import annotations

import pytest

from holomind.domain.epistemic import EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.persistence.database import Database
from holomind.persistence.repositories import AssertionRepository, CitationRepository


def _citation_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 10,
        "quoted_text": "Synthetic validity witness.",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }
    fields.update(overrides)
    return fields


@pytest.mark.parametrize(
    "value",
    ["2026", "2026-05", "2026-05-01", "2026-05-01T12:30:00Z", "-0300-01-01"],
    ids=["year", "year-month", "date", "datetime", "bce"],
)
def test_valid_from_round_trips_verbatim_through_storage(
    database: Database, stored_manifestation_id: str, value: str
) -> None:
    citations = CitationRepository(database)
    inserted = citations.insert(
        **_citation_fields(manifestation_id=stored_manifestation_id, valid_from=value)
    )
    assert inserted.valid_from == value

    fetched = citations.get(inserted.id)
    assert fetched is not None
    assert fetched.valid_from == value

    (chained,) = citations.history(inserted.id)
    assert chained.valid_from == value


def test_derived_valid_from_column_is_null_for_a_bce_value(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    record = citations.insert(
        **_citation_fields(manifestation_id=stored_manifestation_id, valid_from="-0300-01-01")
    )

    with database.transaction() as cursor:
        cursor.execute("select valid_from, valid_from_text from citation where id = %s", (record.id,))
        derived, verbatim = cursor.fetchone()

    assert derived is None
    assert verbatim == "-0300-01-01"


def test_derived_valid_from_column_is_not_null_for_a_representable_value(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    record = citations.insert(
        **_citation_fields(manifestation_id=stored_manifestation_id, valid_from="2026-05")
    )

    with database.transaction() as cursor:
        cursor.execute("select valid_from from citation where id = %s", (record.id,))
        derived = cursor.fetchone()[0]

    assert derived is not None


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
        "statement": "A synthetic claim whose validity time is under test.",
        "predicate": Predicate(relation_family="UNKNOWN", normalized_operator="asserts"),
        "participants": (Participant(entity_id="hm.term.synthetic-subject", role="subject", position=0),),
        "claim_type": "interpretive",
        "reading_layer": "UNKNOWN",
        "grounding_mode": "UNKNOWN",
        "axes": _AXES,
        "provenance": Provenance(),
        "recorded_at": "2026-01-01T00:00:00Z",
        "status": "candidate",
        "interpretation_boundary": "Synthetic test-only assertion.",
        "visibility": "private",
        "rights_class": "RIGHTS_REVIEW_REQUIRED",
        "public_export_allowed": False,
    }
    fields.update(overrides)
    return fields


@pytest.mark.parametrize(
    ("valid_from", "valid_to"),
    [
        ("2026", None),
        ("2026-05", "2026-06"),
        ("2026-05-01", "2026-05-02"),
        ("2026-05-01T12:30:00+02:00", "2026-05-01T12:30:00Z"),
        ("-0300-01-01", "-0044"),
        ("0000", "0001"),
    ],
    ids=["year", "year-month", "date", "datetime", "bce", "year-zero"],
)
def test_assertion_validity_time_round_trips_verbatim_through_storage(
    database: Database, valid_from: str, valid_to: str | None
) -> None:
    """The same rule for the assertion table as for citations: validity time is persisted verbatim and
    read back unchanged from ``get`` and ``history``; the derived instant column stays a derivation."""
    assertions = AssertionRepository(database, CitationRepository(database))
    temporal = Temporal(temporal_answer="undetermined", valid_from=valid_from, valid_to=valid_to)
    inserted = assertions.insert(**_assertion_fields(temporal=temporal))
    assert (inserted.temporal.valid_from, inserted.temporal.valid_to) == (valid_from, valid_to)

    fetched = assertions.get(inserted.id)
    assert fetched is not None
    assert (fetched.temporal.valid_from, fetched.temporal.valid_to) == (valid_from, valid_to)

    (chained,) = assertions.history(inserted.id)
    assert (chained.temporal.valid_from, chained.temporal.valid_to) == (valid_from, valid_to)

    with database.transaction() as cursor:
        cursor.execute("select valid_from, valid_from_text from assertion where id = %s", (inserted.id,))
        derived, verbatim = cursor.fetchone()
    assert verbatim == valid_from
    assert (derived is None) == valid_from.startswith(("-", "0000"))
