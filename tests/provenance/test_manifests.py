"""Reflective coverage over Locator and QuoteLintResult, the two ``ProvenanceValue`` records this layer
exposes. An explicit manifest pins which fields each requires, and which carry a pattern-typed alias, a
safe-integer bound, or a closed Literal; each manifest is checked against reflection in both directions,
so a field silently added, removed, or widened away from its constraint fails a test here rather than
dropping out of coverage. Every manifested field is also refused with one negative value of its own kind
(a zero-width no-break space for an identifier, an uppercase digest, one past the safe-integer maximum,
an out-of-vocabulary or case-flipped status)."""

from __future__ import annotations

import json
import typing

import pytest
from pydantic import StringConstraints, TypeAdapter, ValidationError

from holomind.domain._base import CanonicalRecord
from holomind.domain.documentary import Citation, HumanAnchor
from holomind.domain.identity import SAFE_INTEGER_MAX
from holomind.domain.vocabularies import IDENTIFIER_PATTERN, SHA256_PATTERN
from holomind.provenance.locator import Locator
from holomind.provenance.quote_lint import QuoteLintResult

RECORDS: dict[str, type] = {"Locator": Locator, "QuoteLintResult": QuoteLintResult}

INSTANCES: dict[str, object] = {
    "Locator": Locator(
        manifestation_id="hm.manifestation.synthetic-01",
        content_digest="0" * 64,
        start_byte=0,
        end_byte=10,
    ),
    "QuoteLintResult": QuoteLintResult(status="GREEN", detail="digest and quoted text match the cited bytes"),
}

ALIAS_PATTERNS: dict[str, str] = {"CanonicalId": IDENTIFIER_PATTERN, "Sha256": SHA256_PATTERN}

# (record class name, field name) -> the field names model_fields[name].is_required() reports for it.
# Completeness in both directions is enforced by test_reflected_required_fields_match_the_manifest.
EXPECTED_REQUIRED_FIELDS: dict[str, frozenset[str]] = {
    "Locator": frozenset({"manifestation_id", "content_digest", "start_byte", "end_byte"}),
    "QuoteLintResult": frozenset({"status", "detail"}),
}

# (record class name, field name) -> pattern-typed alias name. Completeness in both directions is
# enforced by test_reflected_pattern_fields_match_the_manifest.
EXPECTED_PATTERN_FIELDS: dict[tuple[str, str], str] = {
    ("Locator", "manifestation_id"): "CanonicalId",
    ("Locator", "content_digest"): "Sha256",
}

# (record class name, field name) -> the field's own int bound. Completeness in both directions is
# enforced by test_reflected_integer_fields_match_the_manifest.
EXPECTED_INTEGER_FIELDS: frozenset[tuple[str, str]] = frozenset(
    {("Locator", "start_byte"), ("Locator", "end_byte")}
)

# (record class name, field name) -> the closed Literal member tuple. Completeness in both directions is
# enforced by test_reflected_literal_fields_match_the_manifest.
EXPECTED_LITERAL_FIELDS: dict[tuple[str, str], tuple[str, ...]] = {
    ("QuoteLintResult", "status"): ("GREEN", "RED", "SOURCE_BLOB_OFFLINE"),
}


def _pattern_of(annotation: object) -> str | None:
    for metadatum in getattr(annotation, "__metadata__", ()):
        if isinstance(metadatum, StringConstraints) and metadatum.pattern:
            return metadatum.pattern
    return None


def _pattern_fields(cls: type) -> dict[str, str]:
    hints = typing.get_type_hints(cls, include_extras=True)
    fields = {}
    for field_name in cls.model_fields:
        pattern = _pattern_of(hints.get(field_name))
        if pattern is not None:
            fields[field_name] = pattern
    return fields


def _integer_fields(cls: type) -> dict[str, object]:
    hints = typing.get_type_hints(cls, include_extras=False)
    fields = {}
    for field_name, field_info in cls.model_fields.items():
        if hints.get(field_name) is int:
            fields[field_name] = field_info
    return fields


def _literal_fields(cls: type) -> dict[str, tuple[object, ...]]:
    hints = typing.get_type_hints(cls, include_extras=False)
    fields = {}
    for field_name in cls.model_fields:
        annotation = hints.get(field_name)
        if typing.get_origin(annotation) is typing.Literal:
            fields[field_name] = typing.get_args(annotation)
    return fields


def test_reflected_required_fields_match_the_manifest() -> None:
    reflected = {
        name: frozenset(field for field, info in cls.model_fields.items() if info.is_required())
        for name, cls in RECORDS.items()
    }
    assert reflected == EXPECTED_REQUIRED_FIELDS


def test_expected_required_fields_are_refused_when_absent() -> None:
    exercised: list[tuple[str, str]] = []
    for cls_name, field_names in EXPECTED_REQUIRED_FIELDS.items():
        cls = RECORDS[cls_name]
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        for field_name in field_names:
            mutated = dict(base)
            del mutated[field_name]
            with pytest.raises(ValidationError):
                cls.model_validate_json(json.dumps(mutated))
            exercised.append((cls_name, field_name))
    expected = {(name, field) for name, fields in EXPECTED_REQUIRED_FIELDS.items() for field in fields}
    assert set(exercised) == expected


def test_reflected_pattern_fields_match_the_manifest() -> None:
    reflected = {(name, field_name) for name, cls in RECORDS.items() for field_name in _pattern_fields(cls)}
    assert reflected == set(EXPECTED_PATTERN_FIELDS)


def test_expected_pattern_fields_have_exact_pattern() -> None:
    for (cls_name, field_name), alias in EXPECTED_PATTERN_FIELDS.items():
        hints = typing.get_type_hints(RECORDS[cls_name], include_extras=True)
        assert _pattern_of(hints.get(field_name)) == ALIAS_PATTERNS[alias], (cls_name, field_name)


def test_expected_pattern_fields_refuse_their_negative_value() -> None:
    exercised: list[tuple[str, str]] = []
    for (cls_name, field_name), alias in EXPECTED_PATTERN_FIELDS.items():
        cls = RECORDS[cls_name]
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        mutated = dict(base)
        if alias == "CanonicalId":
            mutated[field_name] = base[field_name] + chr(0xFEFF)
        elif alias == "Sha256":
            mutated[field_name] = "F" * 64
        else:  # pragma: no cover - guard against an un-mapped alias appearing in the manifest
            raise AssertionError(f"no negative value defined for alias {alias!r}")
        with pytest.raises(ValidationError):
            cls.model_validate_json(json.dumps(mutated))
        exercised.append((cls_name, field_name))
    assert exercised == list(EXPECTED_PATTERN_FIELDS)


def test_reflected_integer_fields_match_the_manifest() -> None:
    reflected = {(name, field_name) for name, cls in RECORDS.items() for field_name in _integer_fields(cls)}
    assert reflected == set(EXPECTED_INTEGER_FIELDS)


def test_expected_integer_fields_admit_the_safe_integer_maximum_and_refuse_one_past_it() -> None:
    exercised: list[tuple[str, str]] = []
    for cls_name, field_name in EXPECTED_INTEGER_FIELDS:
        field_info = _integer_fields(RECORDS[cls_name])[field_name]
        adapter = TypeAdapter(field_info.rebuild_annotation())
        assert adapter.validate_python(SAFE_INTEGER_MAX, strict=True) == SAFE_INTEGER_MAX
        with pytest.raises(ValidationError):
            adapter.validate_python(SAFE_INTEGER_MAX + 1, strict=True)
        exercised.append((cls_name, field_name))
    assert set(exercised) == set(EXPECTED_INTEGER_FIELDS)


def test_reflected_literal_fields_match_the_manifest() -> None:
    reflected = {
        (name, field_name): members
        for name, cls in RECORDS.items()
        for field_name, members in _literal_fields(cls).items()
    }
    assert reflected == EXPECTED_LITERAL_FIELDS


def test_expected_literal_fields_refuse_an_out_of_vocabulary_a_case_flipped_and_an_empty_status() -> None:
    """``QuoteLintResult.status`` is a Literal, not a vocabulary constant, so it is probed with
    ``NOT_A_MEMBER``, a case-flipped real member, and the empty string, rather than the shared
    out-of-vocabulary/case/padding sweep the domain layer's closed vocabularies use."""
    exercised: list[tuple[str, str]] = []
    for (cls_name, field_name), members in EXPECTED_LITERAL_FIELDS.items():
        cls = RECORDS[cls_name]
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        for value in ("NOT_A_MEMBER", members[0].lower(), ""):
            mutated = dict(base)
            mutated[field_name] = value
            with pytest.raises(ValidationError):
                cls.model_validate_json(json.dumps(mutated))
        exercised.append((cls_name, field_name))
    assert exercised == list(EXPECTED_LITERAL_FIELDS)


@pytest.mark.parametrize("name", sorted(RECORDS))
def test_a_provenance_value_is_not_a_canonical_record(name: str) -> None:
    """``holomind.domain`` reflects over every ``CanonicalRecord`` subclass to check its own manifests;
    a provenance value must never register there."""
    assert not issubclass(RECORDS[name], CanonicalRecord)


def test_locator_from_citation_carries_the_address_and_the_human_anchor() -> None:
    citation = Citation(
        id="hm.citation.synthetic-locator",
        manifestation_id="hm.manifestation.synthetic-locator",
        content_digest="a" * 64,
        start_byte=3,
        end_byte=9,
        human_anchor=HumanAnchor(page="4", section="ii"),
        quoted_text="Synthetic locator witness.",
        language="en",
        temporal_answer="undetermined",
        recorded_at="2026-01-01T00:00:00Z",
        work="Synthetic work",
        edition="Synthetic edition",
    )
    locator = Locator.from_citation(citation)
    assert locator == Locator(
        manifestation_id="hm.manifestation.synthetic-locator",
        content_digest="a" * 64,
        start_byte=3,
        end_byte=9,
        human_anchor=HumanAnchor(page="4", section="ii"),
    )
