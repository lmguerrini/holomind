from __future__ import annotations

from typing import get_args

from holomind.domain import internal_vocabularies, vocabularies


def test_generated_module_is_internally_self_consistent():
    assert isinstance(vocabularies.CONTRACTS_VOCABULARY_DIGEST, str)
    assert len(vocabularies.CONTRACTS_VOCABULARY_DIGEST) == 64
    for name, members in vocabularies.SHARED_VOCABULARIES.items():
        assert getattr(vocabularies, name.upper()) == members
        alias = getattr(vocabularies, "".join(piece.capitalize() for piece in name.split("_")))
        assert get_args(alias) == members


def test_generated_pattern_constants_are_present_non_empty_strings():
    for constant in (
        "RFC3339_DATETIME_PATTERN",
        "SHA256_PATTERN",
        "IDENTIFIER_PATTERN",
        "SAFE_URL_OR_ID_PATTERN",
        "ISO_DATE_OR_DATETIME_PATTERN",
        "SEMVER_PATTERN",
    ):
        pattern = getattr(vocabularies, constant)
        assert isinstance(pattern, str)
        assert pattern


def test_third_answer_vocabulary_sets_are_explicit_and_limited():
    shared_with_third = {
        "claim_type",
        "grounding_mode",
        "reading_layer",
        "epistemic_axis_value",
        "noetic_facet",
        "temporal_answer",
        "gate_outcome",
        "availability",
        "graph_node_kind",
        "graph_relation_family",
    }
    actual = {
        name
        for name, members in vocabularies.SHARED_VOCABULARIES.items()
        if {"UNKNOWN", "UNDETERMINED", "NOT_APPLICABLE", "undetermined"}.intersection(members)
    }
    assert actual == shared_with_third
    assert {"UNKNOWN", "UNDETERMINED", "NOT_APPLICABLE"}.intersection(internal_vocabularies.PARTICIPANT_ROLE)
    assert "UNDETERMINED" in internal_vocabularies.CANDIDATE_DISPOSITION
    assert "UNKNOWN" in internal_vocabularies.MANIFESTATION_FORMAT
