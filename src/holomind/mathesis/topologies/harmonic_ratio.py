"""Ratios as integer pairs strictly greater than zero, with reduction, composition, interval and
ranking by cross-multiplication."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cmp_to_key
from math import gcd
from typing import ClassVar

from pydantic import Field

from .base import (
    BoundedInt,
    NonNegativeInt,
    Topology,
    TopologyInvariantError,
    TopologyParameters,
    deep_tuple,
    run_declared_checks,
)


def _refuse_non_positive(ratio: tuple[int, int]) -> None:
    numerator, denominator = ratio
    if numerator <= 0 or denominator <= 0:
        raise TopologyInvariantError("harmonic_ratio terms must be strictly positive")


@dataclass(frozen=True)
class HarmonicRatio(Topology):
    kind: ClassVar[str] = "harmonic_ratio"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "positive_terms": "Every ratio term is strictly positive.",
        "reduced": "Every ratio is already reduced to lowest terms.",
        "term_count": "The topology carries exactly the declared number of ratios.",
    }

    class Parameters(TopologyParameters):
        ratios: tuple[tuple[NonNegativeInt, NonNegativeInt], ...] = Field(min_length=1)
        term_count: BoundedInt | None = None

    ratios: tuple[tuple[int, int], ...] = field(default=())
    term_count: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "ratios", deep_tuple(self.ratios))

    @classmethod
    def check_invariants(cls, instance: HarmonicRatio, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[HarmonicRatio], None]]:
        return {
            "positive_terms": cls._check_positive_terms,
            "reduced": cls._check_reduced,
            "term_count": cls._check_term_count,
        }

    @staticmethod
    def _check_positive_terms(instance: HarmonicRatio) -> None:
        for numerator, denominator in instance.ratios:
            if numerator <= 0 or denominator <= 0:
                raise TopologyInvariantError(
                    "harmonic_ratio.positive_terms: every ratio term must be strictly positive"
                )

    @staticmethod
    def _check_reduced(instance: HarmonicRatio) -> None:
        for numerator, denominator in instance.ratios:
            if gcd(numerator, denominator) != 1:
                raise TopologyInvariantError(
                    "harmonic_ratio.reduced: every ratio must already be reduced to lowest terms"
                )

    @staticmethod
    def _check_term_count(instance: HarmonicRatio) -> None:
        if instance.term_count is None or len(instance.ratios) != instance.term_count:
            raise TopologyInvariantError(
                f"harmonic_ratio.term_count: expected {instance.term_count} ratio(s), "
                f"found {len(instance.ratios)}"
            )

    @staticmethod
    def reduce(ratio: tuple[int, int]) -> tuple[int, int]:
        _refuse_non_positive(ratio)
        numerator, denominator = ratio
        divisor = gcd(numerator, denominator)
        return (numerator // divisor, denominator // divisor)

    @staticmethod
    def compose(first: tuple[int, int], second: tuple[int, int]) -> tuple[int, int]:
        _refuse_non_positive(first)
        _refuse_non_positive(second)
        return HarmonicRatio.reduce((first[0] * second[0], first[1] * second[1]))

    @staticmethod
    def interval_between(first: tuple[int, int], second: tuple[int, int]) -> tuple[int, int]:
        """The ratio ``first`` exceeds ``second`` by: ``reduce(first / second)``."""
        _refuse_non_positive(first)
        _refuse_non_positive(second)
        return HarmonicRatio.reduce((first[0] * second[1], first[1] * second[0]))

    @staticmethod
    def rank_by_ratio(ratios: Iterable[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
        """``ratios`` in ascending magnitude: ``a:b`` sorts before ``c:d`` exactly when ``a*d < c*b``.

        Integer cross-multiplication only, never a float quotient; ratios of equal magnitude keep
        their given order; every term must be strictly positive."""
        ordered = tuple(ratios)
        for ratio in ordered:
            _refuse_non_positive(ratio)

        def compare(first: tuple[int, int], second: tuple[int, int]) -> int:
            left = first[0] * second[1]
            right = second[0] * first[1]
            return (left > right) - (left < right)

        return tuple(sorted(ordered, key=cmp_to_key(compare)))
