"""``n`` concentric rings of ``k`` positions; a rotation is an index permutation of one ring."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

from pydantic import Field, model_validator

from .base import (
    BoundedInt,
    Identifier,
    Topology,
    TopologyInvariantError,
    TopologyParameters,
    deep_tuple,
    first_repeated,
    require_distinct,
    run_declared_checks,
)


@dataclass(frozen=True)
class RotatingWheel(Topology):
    kind: ClassVar[str] = "rotating_wheel"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "equal_ring_lengths": "Every ring carries the same number of positions.",
        "same_members": "Every ring carries exactly the declared member set.",
        "unique_positions": "Every ring lists each of its members exactly once.",
        "min_positions": "Every ring carries at least two positions.",
        "ring_count": "The wheel carries exactly the declared number of rings.",
    }

    class Parameters(TopologyParameters):
        rings: tuple[tuple[Identifier, ...], ...] = Field(min_length=1)
        ring_count: BoundedInt | None = None
        same_members: tuple[Identifier, ...] | None = None

        @model_validator(mode="after")
        def _refuse_repeated_members(self) -> RotatingWheel.Parameters:
            for index, ring in enumerate(self.rings):
                require_distinct("rotating_wheel", f"rings[{index}]", ring)
            if self.same_members is not None:
                require_distinct("rotating_wheel", "same_members", self.same_members)
            return self

    rings: tuple[tuple[str, ...], ...] = field(default=())
    ring_count: int | None = None
    same_members: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "rings", deep_tuple(self.rings))
        object.__setattr__(self, "same_members", deep_tuple(self.same_members))

    @classmethod
    def check_invariants(cls, instance: RotatingWheel, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[RotatingWheel], None]]:
        return {
            "equal_ring_lengths": cls._check_equal_ring_lengths,
            "same_members": cls._check_same_members,
            "unique_positions": cls._check_unique_positions,
            "min_positions": cls._check_min_positions,
            "ring_count": cls._check_ring_count,
        }

    @staticmethod
    def _check_equal_ring_lengths(instance: RotatingWheel) -> None:
        lengths = {len(ring) for ring in instance.rings}
        if len(lengths) != 1:
            raise TopologyInvariantError(
                "rotating_wheel.equal_ring_lengths: rings must all share the same length"
            )

    @staticmethod
    def _check_same_members(instance: RotatingWheel) -> None:
        if instance.same_members is None:
            raise TopologyInvariantError("rotating_wheel.same_members: no declared member set")
        repeated = first_repeated(instance.same_members)
        if repeated is not None:
            raise TopologyInvariantError(
                f"rotating_wheel.same_members: the declared member set repeats {repeated!r}"
            )
        expected = set(instance.same_members)
        for ring in instance.rings:
            if set(ring) != expected:
                raise TopologyInvariantError(
                    "rotating_wheel.same_members: every ring must carry the same declared members"
                )

    @staticmethod
    def _check_unique_positions(instance: RotatingWheel) -> None:
        for ring in instance.rings:
            if len(set(ring)) != len(ring):
                raise TopologyInvariantError(
                    "rotating_wheel.unique_positions: every ring must list each member exactly once"
                )

    @staticmethod
    def _check_min_positions(instance: RotatingWheel) -> None:
        for ring in instance.rings:
            if len(ring) < 2:
                raise TopologyInvariantError(
                    "rotating_wheel.min_positions: every ring must carry at least two positions"
                )

    @staticmethod
    def _check_ring_count(instance: RotatingWheel) -> None:
        if instance.ring_count is None or len(instance.rings) != instance.ring_count:
            raise TopologyInvariantError(
                f"rotating_wheel.ring_count: expected {instance.ring_count} ring(s), "
                f"found {len(instance.rings)}"
            )

    def rotate(self, ring: int, steps: int) -> tuple[int, ...]:
        """The index permutation ``rotate`` applies to ``rings[ring]``: position ``i`` moves to
        ``(i + steps) % k``."""
        if ring < 0 or ring >= len(self.rings):
            raise TopologyInvariantError(f"rotating_wheel.rotate: ring index {ring} is out of range")
        k = len(self.rings[ring])
        if k == 0:
            raise TopologyInvariantError("rotating_wheel.rotate: cannot rotate an empty ring")
        return tuple((i + steps) % k for i in range(k))
