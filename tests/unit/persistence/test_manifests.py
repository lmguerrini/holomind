"""Reflective coverage over JobRecord's required fields, pinned by an explicit manifest checked against
reflection in both directions, so a field silently given a default, or a new field the manifest never
learned about, fails a test here rather than dropping out of coverage.

JobRecord is a plain frozen dataclass, not a pydantic model, so it carries no pattern or bound-typed
field to probe; instantiation itself -- not field-level validation -- is what proves a field is
required, since ``dataclasses.fields()`` with no default makes it a constructor argument CPython refuses
to omit."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime

import pytest

from holomind.persistence.jobs import JobRecord

# The field names dataclasses.fields(JobRecord) reports with no default. Completeness in both directions
# is enforced by test_reflected_required_fields_match_the_expected_required_manifest.
EXPECTED_REQUIRED_FIELDS: frozenset[str] = frozenset({"id", "kind", "payload", "recorded_at"})

_VALID_FIELDS: dict[str, object] = {
    "id": "hm.job.synthetic-01",
    "kind": "synthetic_kind",
    "payload": {"work": "one"},
    "recorded_at": datetime(2026, 1, 1, tzinfo=UTC),
}


def test_reflected_required_fields_match_the_expected_required_manifest() -> None:
    """Completeness in both directions: a field silently given a default, or a new field the manifest
    never learned about, fails this test."""
    reflected = frozenset(
        field.name for field in dataclasses.fields(JobRecord) if field.default is dataclasses.MISSING
    )
    assert reflected == EXPECTED_REQUIRED_FIELDS


def test_expected_required_fields_are_refused_when_absent() -> None:
    exercised: list[str] = []
    for field_name in EXPECTED_REQUIRED_FIELDS:
        fields = dict(_VALID_FIELDS)
        del fields[field_name]
        with pytest.raises(TypeError, match="missing"):
            JobRecord(**fields)
        exercised.append(field_name)
    assert set(exercised) == set(EXPECTED_REQUIRED_FIELDS)


def test_job_record_is_frozen_and_refuses_attribute_assignment() -> None:
    record = JobRecord(**_VALID_FIELDS)
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.kind = "mutated"
