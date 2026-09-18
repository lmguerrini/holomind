"""Derived ranking material cannot become a canonical persistence record."""

from __future__ import annotations

import inspect
from typing import get_args

from holomind.domain._base import CanonicalRecord
from holomind.epistemic.axes import RankingFeature, is_canonical_record_type
from holomind.persistence import repositories


def _contains_ranking(annotation: object) -> bool:
    if annotation is RankingFeature:
        return True
    return any(_contains_ranking(argument) for argument in get_args(annotation))


def _canonical_record_types(base: type[CanonicalRecord]) -> set[type[CanonicalRecord]]:
    children = set(base.__subclasses__())
    return children.union(*( _canonical_record_types(child) for child in children)) if children else children


def test_ranking_feature_is_regenerable_and_not_a_canonical_record_type() -> None:
    feature = RankingFeature(name="synthetic", basis="rebuildable input", value="display only")
    assert feature.regenerable is True
    assert is_canonical_record_type(RankingFeature) is False
    assert not issubclass(RankingFeature, CanonicalRecord)


def test_no_repository_record_type_or_cdm_field_is_a_ranking_feature() -> None:
    repository_types = [
        value.record_type
        for _, value in inspect.getmembers(repositories, inspect.isclass)
        if hasattr(value, "record_type")
    ]
    assert RankingFeature not in repository_types
    for record_type in _canonical_record_types(CanonicalRecord):
        assert all(not _contains_ranking(field.annotation) for field in record_type.model_fields.values())
