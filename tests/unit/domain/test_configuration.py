from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from holomind.domain import Configuration, Participant

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "domain" / "llull_ternary_chamber.json"


def test_llull_witness_round_trips_losslessly():
    document = json.loads(FIXTURE.read_text())
    record = Configuration.model_validate_json(FIXTURE.read_bytes())
    assert json.dumps(record.model_dump(), sort_keys=True) == json.dumps(document, sort_keys=True)
    assert [position.role for position in record.positions] == ["subject", "object", "term"]


def test_configuration_default_axes_are_all_unknown_and_default_status_is_candidate():
    record = Configuration(
        id="hm.configuration.synthetic-defaults-01",
        statement="Synthetic configuration with unstated axes and status.",
        configuration_kind="binary_chamber",
        positions=(
            Participant(entity_id="hm.term.one", position=0, role="subject"),
            Participant(entity_id="hm.term.two", position=1, role="object"),
        ),
        provenance={},
        temporal={"temporal_answer": "undetermined"},
        recorded_at="2026-01-01T00:00:00Z",
        visibility="private",
        rights_class="RIGHTS_REVIEW_REQUIRED",
        public_export_allowed=False,
    )
    assert record.status == "candidate"
    assert record.axes.model_dump() == {
        "historical_evidence": "UNKNOWN",
        "noetic_authority": "UNKNOWN",
        "perennial_resonance": "UNKNOWN",
        "symbolic_resonance": "UNKNOWN",
        "lens_relevance": "UNKNOWN",
        "creative_potential": "UNKNOWN",
    }
    assert record.reading_layer == "UNKNOWN"
    assert record.claim_type == "UNKNOWN"
    assert record.grounding_mode == "UNKNOWN"


def test_position_gap_is_refused():
    document = json.loads(FIXTURE.read_text())
    document["positions"][1]["position"] = 2
    with pytest.raises(ValidationError):
        Configuration.model_validate_json(json.dumps(document))


def test_configuration_refuses_mathematical_without_formal_computation_or_evidence():
    document = json.loads(FIXTURE.read_text())
    document["claim_type"] = "mathematical"
    with pytest.raises(ValidationError):
        Configuration.model_validate_json(json.dumps(document))


def test_configuration_refuses_approved_without_evidence():
    document = json.loads(FIXTURE.read_text())
    document["status"] = "approved"
    with pytest.raises(ValidationError):
        Configuration.model_validate_json(json.dumps(document))


def test_configuration_refuses_duplicate_evidence_ids():
    document = json.loads(FIXTURE.read_text())
    citation = {
        "id": "hm.citation.configuration-shared-invariant-01",
        "manifestation_id": "hm.manifestation.synthetic-01",
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 1,
        "quoted_text": "Synthetic evidence.",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }
    document["evidence"] = [citation, citation]
    with pytest.raises(ValidationError):
        Configuration.model_validate_json(json.dumps(document))
