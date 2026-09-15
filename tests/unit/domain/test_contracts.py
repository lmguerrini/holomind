from __future__ import annotations

import pytest
from pydantic import ValidationError

from holomind.domain.contracts import candidate_from_contract_assertion, to_contract_assertion
from holomind.domain.documentary import Citation
from holomind.domain.epistemic import Participant, Predicate, Provenance, Temporal

PREDICATE = Predicate(relation_family="corresponds_to", normalized_operator="asserts")
PARTICIPANTS = (Participant(entity_id="hm.term.synthetic-contract", role="subject"),)


def minimal_document(**overrides: object) -> dict:
    document = {
        "id": "hm.assertion.synthetic-contract-01",
        "statement": "A synthetic contract document.",
        "claim_type": "interpretive",
        "grounding_mode": "symbolic_analogical",
        "epistemic_axes": {
            "historical_evidence": "UNKNOWN",
            "noetic_authority": "UNKNOWN",
            "perennial_resonance": "UNKNOWN",
            "symbolic_resonance": "UNKNOWN",
            "lens_relevance": "UNKNOWN",
            "creative_potential": "UNKNOWN",
        },
        "evidence": [],
        "interpretation_boundary": "Synthetic contract document only.",
    }
    document.update(overrides)
    return document


def citation(entry_id: str) -> Citation:
    return Citation(
        id=entry_id,
        manifestation_id="hm.manifestation.synthetic-contract",
        content_digest="0" * 64,
        start_byte=0,
        end_byte=1,
        quoted_text="Synthetic contract evidence.",
        language="und",
        temporal_answer="undetermined",
        recorded_at="2026-01-01T00:00:00Z",
        work="Synthetic work",
        edition="Synthetic edition",
    )


RECORDING_TIME = "2026-05-06T00:00:00Z"


def build(
    document: dict, citations: dict[str, Citation] | None = None, recorded_at: str | None = RECORDING_TIME
):
    return candidate_from_contract_assertion(
        document,
        provenance=Provenance(),
        predicate=PREDICATE,
        participants=PARTICIPANTS,
        citations=citations or {},
        recorded_at=recorded_at,
    )


def test_unknown_document_keys_are_refused():
    document = minimal_document(confidence=0.9)
    with pytest.raises(ValueError):
        build(document)


def test_missing_required_key_is_refused_as_value_error_not_key_error():
    document = minimal_document()
    del document["claim_type"]
    with pytest.raises(ValueError):
        build(document)


def test_wrong_typed_evidence_is_refused_as_value_error_not_type_error():
    document = minimal_document(evidence="hm.source.not-a-list")
    with pytest.raises(ValueError):
        build(document)


def test_non_member_status_is_refused():
    document = minimal_document(status="not_a_status")
    with pytest.raises(ValueError):
        build(document)


def test_bad_recorded_at_is_refused():
    document = minimal_document(recorded_at="yesterday")
    with pytest.raises(ValueError):
        build(document)


def test_evidence_ids_resolve_through_the_caller_supplied_citation_mapping():
    document = minimal_document(evidence=["hm.source.resolved-01"])
    resolved = citation("hm.source.resolved-01")
    candidate = build(document, {"hm.source.resolved-01": resolved})
    assert candidate.evidence == (resolved,)


def test_unresolved_evidence_id_is_refused_rather_than_fabricated():
    document = minimal_document(evidence=["hm.source.unresolved-01"])
    with pytest.raises(ValueError):
        build(document)


def test_recorded_at_is_taken_from_the_document_when_it_carries_one():
    document = minimal_document(recorded_at="2026-03-04T00:00:00Z")
    candidate = build(document, recorded_at=None)
    assert candidate.recorded_at == "2026-03-04T00:00:00Z"


def test_a_different_caller_recording_time_cannot_replace_the_documents_own():
    document = minimal_document(recorded_at="2026-03-04T00:00:00Z")
    with pytest.raises(ValueError):
        build(document, recorded_at=RECORDING_TIME)
    assert build(document, recorded_at="2026-03-04T00:00:00Z").recorded_at == "2026-03-04T00:00:00Z"


def test_a_document_without_a_recording_time_is_recorded_at_the_stated_time_or_refused():
    document = minimal_document()
    assert "recorded_at" not in document
    assert build(document, recorded_at=RECORDING_TIME).recorded_at == RECORDING_TIME
    with pytest.raises(ValueError):
        build(document, recorded_at=None)


def test_callers_predicate_and_participants_land_unchanged():
    document = minimal_document()
    candidate = build(document)
    assert candidate.predicate == PREDICATE
    assert candidate.participants == PARTICIPANTS


def test_self_referential_participant_is_refused():
    document = minimal_document(id="hm.assertion.self-referential-01")
    self_referential = (Participant(entity_id="hm.assertion.self-referential-01", role="subject"),)
    with pytest.raises(ValueError, match="cannot reference"):
        candidate_from_contract_assertion(
            document,
            provenance=Provenance(),
            predicate=PREDICATE,
            participants=self_referential,
            citations={},
            recorded_at=RECORDING_TIME,
        )


def test_approved_document_without_evidence_is_refused():
    document = minimal_document(status="approved")
    with pytest.raises(ValueError):
        build(document)


def test_mathematical_document_without_formal_computation_or_evidence_is_refused():
    document = minimal_document(claim_type="mathematical")
    with pytest.raises(ValueError):
        build(document)


def test_import_posture_is_fixed_regardless_of_what_the_document_declares():
    document = minimal_document(status="approved", evidence=["hm.source.resolved-01"])
    resolved = citation("hm.source.resolved-01")
    candidate = build(document, {"hm.source.resolved-01": resolved})
    assert candidate.status == "candidate"
    assert candidate.visibility == "private"
    assert candidate.rights_class == "RIGHTS_REVIEW_REQUIRED"
    assert candidate.public_export_allowed is False


def test_defaulted_at_import_tracks_exactly_the_fields_the_import_filled():
    document = minimal_document()
    candidate = build(document)
    assert candidate.provenance.defaulted_at_import == ("reading_layer", "temporal")
    # The fill-in values are explicit third answers, not silent copies of a real value.
    assert candidate.reading_layer == "UNKNOWN"
    assert candidate.temporal == Temporal(temporal_answer="undetermined")
    assert candidate.noetic_facet is None
    projected = to_contract_assertion(candidate)
    assert "noetic_facet" not in projected


def test_defaulted_at_import_is_empty_when_the_document_states_all_three():
    document = minimal_document(
        reading_layer="literal_textual",
        temporal={"temporal_answer": "undetermined"},
        noetic_facet="mystical_experiential",
    )
    candidate = build(document)
    assert candidate.provenance.defaulted_at_import == ()
    assert candidate.noetic_facet == "mystical_experiential"


def test_defaulted_at_import_leaves_the_callers_other_provenance_fields_untouched():
    document = minimal_document()
    caller_provenance = Provenance(reviewer_id="hm.reviewer.synthetic-contract")
    candidate = candidate_from_contract_assertion(
        document,
        provenance=caller_provenance,
        predicate=PREDICATE,
        participants=PARTICIPANTS,
        citations={},
        recorded_at=RECORDING_TIME,
    )
    assert candidate.provenance.reviewer_id == "hm.reviewer.synthetic-contract"
    assert candidate.provenance.defaulted_at_import == ("reading_layer", "temporal")


def test_resolved_citation_with_a_different_id_is_refused():
    document = minimal_document(evidence=["hm.source.resolved-01"])
    mismatched = citation("hm.source.actually-different-01")
    with pytest.raises(ValueError):
        build(document, {"hm.source.resolved-01": mismatched})


def test_non_mapping_document_is_refused_as_value_error_not_type_error():
    with pytest.raises(ValueError):
        build(["not", "a", "mapping"])


def test_non_string_key_is_refused_as_value_error_not_type_error():
    document = minimal_document()
    document[7] = "a non-string key"
    with pytest.raises(ValueError):
        build(document)


def test_unserializable_value_is_refused_as_value_error_not_type_error():
    document = minimal_document(statement={"not", "serializable"})
    with pytest.raises(ValueError):
        build(document)


def test_bytes_value_is_refused_as_value_error_not_type_error():
    document = minimal_document(statement=b"not a json-native string")
    with pytest.raises(ValueError):
        build(document)


def test_tuple_valued_evidence_is_refused_as_value_error_not_silently_coerced():
    # json.dumps would otherwise turn this tuple into a JSON array without complaint; the domain must
    # refuse it before it ever reaches json.dumps, the same shape the pinned validator refuses too.
    document = minimal_document(evidence=())
    with pytest.raises(ValueError):
        build(document)


def test_defaulted_at_import_refuses_a_value_outside_its_closed_set():
    with pytest.raises(ValidationError):
        Provenance(defaulted_at_import=("not_a_defaultable_field",))


def test_citation_safe_defaults_when_rights_are_unstated():
    unstated = citation("hm.source.safe-defaults-01")
    assert unstated.public_export_allowed is False
    assert unstated.rights_class == "RIGHTS_REVIEW_REQUIRED"
