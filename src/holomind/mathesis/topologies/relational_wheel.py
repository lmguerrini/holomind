"""A pairwise relation table over a finite set: exactly one operator per pair, unordered unless the
wheel declares itself directed."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import combinations, permutations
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


def _pair_key(directed: bool, member_a: str, member_b: str) -> object:
    return (member_a, member_b) if directed else frozenset((member_a, member_b))


@dataclass(frozen=True)
class RelationalWheel(Topology):
    kind: ClassVar[str] = "relational_wheel"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "one_operator_per_pair": "Every pair of members carries exactly one operator.",
        "declared_direction": (
            "Every declared pair appears in both orientations when the wheel is directed, and no "
            "declared pair does when it is not."
        ),
        "member_count": "The wheel carries exactly the declared number of members.",
    }

    class Parameters(TopologyParameters):
        members: tuple[Identifier, ...] = Field(min_length=2)
        # Each relation is (member_a, member_b, operator); the pair is unordered unless `directed`.
        relations: tuple[tuple[Identifier, Identifier, Identifier], ...] = ()
        directed: bool = False
        member_count: BoundedInt | None = None

        @model_validator(mode="after")
        def _refuse_malformed_relations(self) -> RelationalWheel.Parameters:
            require_distinct("relational_wheel", "members", self.members)
            members = set(self.members)
            for member_a, member_b, _operator in self.relations:
                if member_a not in members or member_b not in members:
                    raise ValueError("relational_wheel relation endpoints must be members")
                if member_a == member_b:
                    raise ValueError("relational_wheel relation endpoints must be distinct")
            return self

    members: tuple[str, ...] = field(default=())
    relations: tuple[tuple[str, str, str], ...] = field(default=())
    directed: bool = False
    member_count: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "members", deep_tuple(self.members))
        object.__setattr__(self, "relations", deep_tuple(self.relations))

    @classmethod
    def check_invariants(cls, instance: RelationalWheel, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[RelationalWheel], None]]:
        return {
            "one_operator_per_pair": cls._check_one_operator_per_pair,
            "declared_direction": cls._check_declared_direction,
            "member_count": cls._check_member_count,
        }

    @staticmethod
    def _refuse_repeated_member(instance: RelationalWheel, check: str) -> None:
        repeated = first_repeated(instance.members)
        if repeated is not None:
            raise TopologyInvariantError(f"relational_wheel.{check}: the member set repeats {repeated!r}")

    @staticmethod
    def _check_one_operator_per_pair(instance: RelationalWheel) -> None:
        RelationalWheel._refuse_repeated_member(instance, "one_operator_per_pair")
        members = instance.members
        directed = instance.directed
        pair_source = permutations(members, 2) if directed else combinations(members, 2)
        expected = {_pair_key(directed, a, b) for a, b in pair_source}
        seen: set[object] = set()
        for member_a, member_b, _operator in instance.relations:
            key = _pair_key(directed, member_a, member_b)
            if key in seen:
                raise TopologyInvariantError(
                    "relational_wheel.one_operator_per_pair: refuses more than one operator per pair"
                )
            seen.add(key)
        if seen != expected:
            raise TopologyInvariantError(
                "relational_wheel.one_operator_per_pair: requires exactly one operator per pair"
            )

    @staticmethod
    def _check_declared_direction(instance: RelationalWheel) -> None:
        ordered_pairs = {(member_a, member_b) for member_a, member_b, _operator in instance.relations}
        reciprocated = [(a, b) for a, b in ordered_pairs if (b, a) in ordered_pairs]
        if instance.directed and len(reciprocated) != len(ordered_pairs):
            raise TopologyInvariantError(
                "relational_wheel.declared_direction: a directed wheel requires every declared pair "
                "in both orientations"
            )
        if not instance.directed and reciprocated:
            raise TopologyInvariantError(
                "relational_wheel.declared_direction: an undirected wheel refuses a pair declared "
                "in both orientations"
            )

    @staticmethod
    def _check_member_count(instance: RelationalWheel) -> None:
        RelationalWheel._refuse_repeated_member(instance, "member_count")
        if instance.member_count is None or len(instance.members) != instance.member_count:
            raise TopologyInvariantError(
                f"relational_wheel.member_count: expected {instance.member_count} member(s), "
                f"found {len(instance.members)}"
            )
