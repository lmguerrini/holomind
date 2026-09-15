from __future__ import annotations

import pytest

from holomind.domain.identity import (
    content_hash,
    derivation_key,
    iso_date_or_datetime_is_ordered,
    mint_id,
)


def _timestamp(identifier: str) -> int:
    return int(identifier.replace("-", "")[:12], 16)


def test_identity_is_independent_of_content_and_hashes_are_sensitive():
    first, second = mint_id(), mint_id()
    assert first != second
    original = {"id": first, "statement": "one"}
    corrected = {"id": first, "statement": "two"}
    assert original["id"] == corrected["id"]
    assert content_hash(original) != content_hash(corrected)


def test_derivation_key_is_deterministic_and_uses_every_input():
    baseline = derivation_key(["a"], "extraction", "1.0.0", {"x": 1}, "model", "prompt", 1)
    assert baseline == derivation_key(["a"], "extraction", "1.0.0", {"x": 1}, "model", "prompt", 1)
    assert baseline != derivation_key(["b"], "extraction", "1.0.0", {"x": 1}, "model", "prompt", 1)
    assert baseline != derivation_key(["a"], "translation", "1.0.0", {"x": 1}, "model", "prompt", 1)
    assert baseline != derivation_key(["a"], "extraction", "1.0.1", {"x": 1}, "model", "prompt", 1)
    assert baseline != derivation_key(["a"], "extraction", "1.0.0", {"x": 2}, "model", "prompt", 1)
    assert baseline != derivation_key(["a"], "extraction", "1.0.0", {"x": 1}, "other", "prompt", 1)
    assert baseline != derivation_key(["a"], "extraction", "1.0.0", {"x": 1}, "model", "other", 1)
    assert baseline != derivation_key(["a"], "extraction", "1.0.0", {"x": 1}, "model", "prompt", 2)


def test_mint_id_uses_v7_and_rfc_variant_with_nondecreasing_time():
    first, second = mint_id(), mint_id()
    compact = first.replace("-", "")
    assert compact[12] == "7"
    assert int(compact[16], 16) >> 2 == 2
    assert _timestamp(first) <= _timestamp(second)


def test_canonical_digest_refuses_a_non_json_native_value():
    with pytest.raises(TypeError):
        content_hash({"members": {"a", "b", "c"}})


def test_canonical_digest_is_independent_of_mapping_key_order():
    assert content_hash({"a": 1, "b": 2}) == content_hash({"b": 2, "a": 1})


def test_derivation_key_refuses_a_transform_kind_outside_the_closed_vocabulary():
    with pytest.raises(ValueError):
        derivation_key(["a"], "not_a_transform_kind", "1.0.0", {"x": 1})


@pytest.mark.parametrize("inputs", ["a-bare-string", b"bare-bytes"])
def test_derivation_key_refuses_a_bare_string_or_bytes_for_inputs(inputs: str | bytes):
    with pytest.raises(TypeError):
        derivation_key(inputs, "extraction", "1.0.0", {"x": 1})


def test_iso_date_or_datetime_is_ordered_compares_real_instants_across_offsets():
    # "2026-01-02T01:00:00+05:00" is the same instant as "2026-01-01T20:00:00Z"; "2026-01-01T23:00:00-05:00"
    # is the same instant as "2026-01-02T04:00:00Z". As raw strings the first pair looks *later* than the
    # second (day "02" follows day "01"), which is backwards from the real ordering: only comparing them
    # as instants gets this right.
    earlier = "2026-01-02T01:00:00+05:00"
    later = "2026-01-01T23:00:00-05:00"
    assert iso_date_or_datetime_is_ordered(earlier, later)
    assert not iso_date_or_datetime_is_ordered(later, earlier)


def test_iso_date_or_datetime_is_ordered_treats_z_and_plus_zero_offset_as_the_same_instant():
    assert iso_date_or_datetime_is_ordered("2026-01-01T00:00:00Z", "2026-01-01T00:00:00+00:00")
    assert iso_date_or_datetime_is_ordered("2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00Z")
    assert iso_date_or_datetime_is_ordered("2026-01-01T00:00:00Z", "2026-01-01T01:00:00+00:00")
    assert not iso_date_or_datetime_is_ordered("2026-01-01T01:00:00+00:00", "2026-01-01T00:00:00Z")
