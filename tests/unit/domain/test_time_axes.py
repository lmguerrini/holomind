from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from holomind.domain import Assertion, Citation, ReviewDecision, Temporal

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "domain"


def assertion_document() -> dict:
    return json.loads((FIXTURES / "assertion_high_noetic_low_historical.json").read_text())


def citation_document() -> dict:
    return json.loads((FIXTURES / "citation_byte_range.json").read_text())


def review_decision_document(**overrides: object) -> dict:
    document = {
        "id": "hm.review.synthetic-01",
        "candidate_id": "hm.assertion.synthetic-noetic-01",
        "decision": "proposed",
        "reviewer_id": "hm.reviewer.synthetic",
        "recorded_at": "2026-01-02T00:00:00Z",
        "temporal": {
            "valid_from": "2026-01-01T00:00:00Z",
            "valid_to": "2026-12-31T00:00:00Z",
            "temporal_answer": "established",
        },
        "rationale": "Synthetic review.",
    }
    document.update(overrides)
    return document


def test_assertion_recorded_and_validity_vary_independently():
    document = assertion_document()
    document["temporal"] = {
        "valid_from": "2026-02-01T00:00:00Z",
        "valid_to": "2026-03-01T00:00:00Z",
        "temporal_answer": "established",
    }
    document["recorded_at"] = "2026-06-01T00:00:00Z"
    record = Assertion.model_validate_json(json.dumps(document))
    assert record.recorded_at not in (record.temporal.valid_from, record.temporal.valid_to)


def test_assertion_missing_temporal_answer_is_refused():
    document = assertion_document()
    document["temporal"] = {"valid_from": "2026-01-01T00:00:00Z"}
    with pytest.raises(ValidationError):
        Assertion.model_validate_json(json.dumps(document))


def test_assertion_supersession_leaves_old_record_byte_identical():
    path = FIXTURES / "assertion_high_noetic_low_historical.json"
    before = path.read_bytes()
    old = Assertion.model_validate_json(before)
    new_document = dict(assertion_document(), id="hm.assertion.synthetic-noetic-02", supersedes=old.id)
    new = Assertion.model_validate_json(json.dumps(new_document))
    assert old.supersedes is None
    assert new.supersedes == old.id
    assert path.read_bytes() == before
    assert Assertion.model_validate_json(before).model_dump() == old.model_dump()


def test_citation_recorded_and_validity_vary_independently():
    document = citation_document()
    document["recorded_at"] = "2026-05-01T00:00:00Z"
    citation = Citation.model_validate_json(json.dumps(document))
    assert citation.recorded_at not in (citation.valid_from, citation.valid_to)


def test_citation_missing_temporal_answer_is_refused():
    document = citation_document()
    del document["temporal_answer"]
    with pytest.raises(ValidationError):
        Citation.model_validate_json(json.dumps(document))


def test_review_decision_recorded_and_validity_vary_independently():
    review = ReviewDecision.model_validate(review_decision_document())
    assert review.recorded_at not in (review.temporal.valid_from, review.temporal.valid_to)


def test_review_decision_missing_temporal_answer_is_refused():
    document = review_decision_document()
    document["temporal"] = {"valid_from": "2026-01-01T00:00:00Z", "valid_to": "2026-12-31T00:00:00Z"}
    with pytest.raises(ValidationError):
        ReviewDecision.model_validate(document)


def test_temporal_refuses_a_valid_to_before_valid_from_of_the_same_shape():
    with pytest.raises(ValidationError):
        Temporal(
            valid_from="2026-06-01T00:00:00Z", valid_to="2026-01-01T00:00:00Z", temporal_answer="established"
        )


def test_assertion_refuses_a_valid_to_before_valid_from_of_the_same_shape():
    document = assertion_document()
    document["temporal"] = {
        "valid_from": "2026-06-01T00:00:00Z",
        "valid_to": "2026-01-01T00:00:00Z",
        "temporal_answer": "established",
    }
    with pytest.raises(ValidationError):
        Assertion.model_validate_json(json.dumps(document))


def test_review_decision_refuses_a_valid_to_before_valid_from_of_the_same_shape():
    document = review_decision_document(
        temporal={
            "valid_from": "2026-06-01T00:00:00Z",
            "valid_to": "2026-01-01T00:00:00Z",
            "temporal_answer": "established",
        }
    )
    with pytest.raises(ValidationError):
        ReviewDecision.model_validate(document)


def test_recorded_at_refuses_a_calendar_invalid_single_value_with_a_domain_message():
    document = assertion_document()
    document["recorded_at"] = "2027-02-29T00:00:00Z"
    with pytest.raises(ValidationError, match="calendar-valid") as excinfo:
        Assertion.model_validate_json(json.dumps(document))
    assert "out of range" not in str(excinfo.value)


def test_temporal_refuses_a_calendar_invalid_value_inside_a_pair_with_a_domain_message():
    with pytest.raises(ValidationError, match="calendar-valid") as excinfo:
        Temporal(valid_from="2027-02-29", valid_to="2027-03-01", temporal_answer="established")
    assert "out of range" not in str(excinfo.value)


def test_year_0000_is_refused_as_a_calendar_invalid_value():
    with pytest.raises(ValidationError, match="calendar-valid"):
        Temporal(valid_from="0000-01-01", valid_to="2027-01-01", temporal_answer="established")


def test_bce_pair_is_admitted_uncompared():
    document = citation_document()
    document["valid_from"] = "-0300-01-01"
    document["valid_to"] = "-0200-01-01"
    citation = Citation.model_validate_json(json.dumps(document))
    assert citation.valid_from == "-0300-01-01"
    assert citation.valid_to == "-0200-01-01"
