from __future__ import annotations

import json
from copy import deepcopy

import pytest
from pydantic import ValidationError

from holomind.domain import Assertion


def payload() -> dict:
    return {
        "id": "hm.assertion.validation-01",
        "statement": "Synthetic assertion.",
        "predicate": {"relation_family": "corresponds_to", "normalized_operator": "relates"},
        "participants": [{"entity_id": "hm.term.one", "role": "subject"}],
        "claim_type": "historical",
        "reading_layer": "literal_textual",
        "grounding_mode": "primary_text",
        "axes": {
            key: "MEDIUM"
            for key in (
                "historical_evidence",
                "noetic_authority",
                "perennial_resonance",
                "symbolic_resonance",
                "lens_relevance",
                "creative_potential",
            )
        },
        "noetic_facet": "NOT_APPLICABLE",
        "evidence": [],
        "provenance": {},
        "temporal": {"temporal_answer": "undetermined"},
        "recorded_at": "2026-01-01T00:00:00Z",
        "status": "candidate",
        "interpretation_boundary": "Synthetic assertion only.",
        "visibility": "private",
        "rights_class": "ORIGINAL",
        "public_export_allowed": False,
    }


def evidence_entry(entry_id: str) -> dict:
    return {
        "id": entry_id,
        "manifestation_id": "hm.manifestation.one",
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 1,
        "quoted_text": "x",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }


def validate(document: dict) -> Assertion:
    return Assertion.model_validate_json(json.dumps(document))


@pytest.mark.parametrize(
    ("field", "value"),
    [("claim_type", "not_a_claim"), ("grounding_mode", "not_a_mode")],
)
def test_closed_vocabulary_refusals(field: str, value: str):
    document = payload()
    document[field] = value
    with pytest.raises(ValidationError):
        validate(document)


def test_axis_float_and_confidence_are_refused_then_corrected():
    document = payload()
    document["axes"]["historical_evidence"] = 0.7
    with pytest.raises(ValidationError):
        validate(document)
    document = payload()
    document["confidence"] = 0.7
    with pytest.raises(ValidationError):
        validate(document)
    assert validate(payload()).claim_type == "historical"


def test_mathematical_requires_formal_computation_and_evidence():
    document = payload()
    document["claim_type"] = "mathematical"
    with pytest.raises(ValidationError):
        validate(document)
    document["grounding_mode"] = "formal_computation"
    with pytest.raises(ValidationError):
        validate(document)
    document["evidence"] = [evidence_entry("hm.citation.mathematical-01")]
    assert validate(document).claim_type == "mathematical"


def test_approved_requires_evidence():
    document = deepcopy(payload())
    document["status"] = "approved"
    with pytest.raises(ValidationError):
        validate(document)
    document["evidence"] = [evidence_entry("hm.citation.approved-01")]
    assert validate(document).status == "approved"
