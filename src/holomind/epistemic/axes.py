"""Typed epistemic-axis operations and non-canonical ranking material."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..domain._base import CanonicalRecord
from ..domain.vocabularies import EpistemicAxisValue

_ORDER: dict[str, int] = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def _value(value: EpistemicAxisValue | AxisValue) -> EpistemicAxisValue:
    return value.value if isinstance(value, AxisValue) else value


def compare(a: EpistemicAxisValue | AxisValue, b: EpistemicAxisValue | AxisValue) -> int:
    """Order HIGH, MEDIUM, and LOW while refusing to treat UNKNOWN as a value."""
    first, second = _value(a), _value(b)
    if "UNKNOWN" in {first, second}:
        raise ValueError("UNKNOWN is not comparable")
    return (_ORDER[first] > _ORDER[second]) - (_ORDER[first] < _ORDER[second])


class AxisValue:
    """A non-numeric wrapper for a pinned axis value; arithmetic is intentionally unavailable."""

    __slots__ = ("value",)

    def __init__(self, value: EpistemicAxisValue) -> None:
        self.value = value

    def compare(self, other: AxisValue) -> int:
        return compare(self.value, other.value)

    def __add__(self, other: object) -> None:
        raise TypeError("epistemic axis values do not support arithmetic")

    def __radd__(self, other: object) -> None:
        raise TypeError("epistemic axis values do not support arithmetic")


class RankingFeature(BaseModel):
    """A regenerable display feature, deliberately outside the canonical domain model."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    name: str
    basis: str
    value: str
    regenerable: Literal[True] = True


def is_canonical_record_type(record_type: object) -> bool:
    """Return whether a type is a canonical persistence record; rankings never are."""
    return isinstance(record_type, type) and issubclass(record_type, CanonicalRecord)
