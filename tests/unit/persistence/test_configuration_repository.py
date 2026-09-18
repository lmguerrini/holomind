"""Configurations use the same evidence-reference guarantee as assertions."""

from __future__ import annotations

import re

import pytest

from holomind.domain.documentary import Citation
from holomind.domain.epistemic import (
    Configuration,
    EpistemicAxes,
    Participant,
    Predicate,
    Provenance,
    Temporal,
)
from holomind.domain.identity import mint_id
from holomind.persistence.repositories import ConfigurationRepository


def _configuration(citation: Citation) -> Configuration:
    return Configuration(
        id=f"configuration.synthetic.{mint_id()}", statement="A synthetic ordered chamber.",
        predicate=Predicate(relation_family="encodes", normalized_operator="configures"),
        positions=(Participant(entity_id="entity.synthetic.one", role="position", position=0),),
        claim_type="textual", reading_layer="literal_textual", grounding_mode="primary_text",
        axes=EpistemicAxes(historical_evidence="LOW", noetic_authority="UNKNOWN", perennial_resonance="UNKNOWN", symbolic_resonance="UNKNOWN", lens_relevance="LOW", creative_potential="LOW"),
        evidence=(citation,), configuration_kind="ternary_chamber", provenance=Provenance(),
        temporal=Temporal(valid_from="2000-01-01", temporal_answer="undetermined"),
        recorded_at="1970-01-01T00:00:00Z", visibility="private", rights_class="ORIGINAL", public_export_allowed=False,
    )


def test_configuration_insert_round_trips_and_stamps_temporal_columns(database, stored_manifestation_id) -> None:
    citation = Citation(
        id=f"citation.synthetic.configuration.{mint_id()}", manifestation_id=stored_manifestation_id, content_digest="0" * 64,
        start_byte=0, end_byte=1, quoted_text="S", language="en", temporal_answer="undetermined",
        recorded_at="1970-01-01T00:00:00Z", work="Synthetic", edition="Synthetic",
    )
    from holomind.persistence.repositories import CitationRepository
    stored = CitationRepository(database).insert(citation)
    inserted = ConfigurationRepository(database).insert(_configuration(stored))
    assert ConfigurationRepository(database).get(inserted.id) == inserted
    with database.transaction() as cursor:
        cursor.execute("select valid_from_text, temporal_answer from configuration where id = %s", (inserted.id,))
        assert cursor.fetchone() == ("2000-01-01", "undetermined")


def test_configuration_citation_content_differing_from_its_stored_row_is_refused(
    database, stored_manifestation_id
) -> None:
    from holomind.persistence.repositories import CitationRepository

    stored = CitationRepository(database).insert(
        Citation(
            id=f"citation.synthetic.configuration.{mint_id()}", manifestation_id=stored_manifestation_id,
            content_digest="0" * 64, start_byte=0, end_byte=1, quoted_text="S", language="en",
            temporal_answer="undetermined", recorded_at="1970-01-01T00:00:00Z", work="Synthetic",
            edition="Synthetic",
        )
    )
    substituted = stored.model_copy(update={"quoted_text": "A different substituted quote."})
    record = _configuration(substituted)
    with pytest.raises(ValueError, match="configuration citation differs from its stored row"):
        ConfigurationRepository(database).insert(record)
    with database.transaction() as cursor:
        cursor.execute("select count(*) from configuration where id = %s", (record.id,))
        assert cursor.fetchone()[0] == 0


def test_configuration_absent_citation_is_refused_without_a_row(database, stored_manifestation_id) -> None:
    citation = Citation(
        id=f"citation.synthetic.absent.{mint_id()}", manifestation_id=stored_manifestation_id, content_digest="0" * 64,
        start_byte=0, end_byte=1, quoted_text="S", language="en", temporal_answer="undetermined",
        recorded_at="1970-01-01T00:00:00Z", work="Synthetic", edition="Synthetic",
    )
    record = _configuration(citation)
    with pytest.raises(ValueError, match=f"configuration {re.escape(record.id)} cites 1 citation\\(s\\) absent"):
        ConfigurationRepository(database).insert(record)
    with database.transaction() as cursor:
        cursor.execute("select count(*) from configuration where id = %s", (record.id,))
        assert cursor.fetchone()[0] == 0
