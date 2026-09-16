"""Bipartite correspondences between two disjoint sets; every endpoint must be declared."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

from pydantic import model_validator

from .base import (
    Identifier,
    Topology,
    TopologyInvariantError,
    TopologyParameters,
    deep_tuple,
    require_distinct,
    run_declared_checks,
)


@dataclass(frozen=True)
class CorrespondenceNetwork(Topology):
    kind: ClassVar[str] = "correspondence_network"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "non_empty_sides": "Both the left side and the right side carry at least one member.",
        "unique_within_side": "Every member is unique within its side.",
        "disjoint_sides": "No member belongs to both sides.",
        "declared_endpoints": (
            "Every correspondence joins a declared left member to a declared right member."
        ),
    }

    class Parameters(TopologyParameters):
        left: tuple[Identifier, ...] = ()
        right: tuple[Identifier, ...] = ()
        correspondences: tuple[tuple[Identifier, Identifier], ...] = ()

        @model_validator(mode="after")
        def _refuse_repeated_members(self) -> CorrespondenceNetwork.Parameters:
            require_distinct("correspondence_network", "left", self.left)
            require_distinct("correspondence_network", "right", self.right)
            return self

    left: tuple[str, ...] = field(default=())
    right: tuple[str, ...] = field(default=())
    correspondences: tuple[tuple[str, str], ...] = field(default=())

    def __post_init__(self) -> None:
        object.__setattr__(self, "left", deep_tuple(self.left))
        object.__setattr__(self, "right", deep_tuple(self.right))
        object.__setattr__(self, "correspondences", deep_tuple(self.correspondences))

    @classmethod
    def check_invariants(cls, instance: CorrespondenceNetwork, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[CorrespondenceNetwork], None]]:
        return {
            "non_empty_sides": cls._check_non_empty_sides,
            "unique_within_side": cls._check_unique_within_side,
            "disjoint_sides": cls._check_disjoint_sides,
            "declared_endpoints": cls._check_declared_endpoints,
        }

    @staticmethod
    def _check_non_empty_sides(instance: CorrespondenceNetwork) -> None:
        if not instance.left or not instance.right:
            raise TopologyInvariantError(
                "correspondence_network.non_empty_sides: requires non-empty left and right sets"
            )

    @staticmethod
    def _check_unique_within_side(instance: CorrespondenceNetwork) -> None:
        if len(set(instance.left)) != len(instance.left) or len(set(instance.right)) != len(instance.right):
            raise TopologyInvariantError(
                "correspondence_network.unique_within_side: members must be unique within their side"
            )

    @staticmethod
    def _check_disjoint_sides(instance: CorrespondenceNetwork) -> None:
        if set(instance.left) & set(instance.right):
            raise TopologyInvariantError(
                "correspondence_network.disjoint_sides: left and right sets must be disjoint"
            )

    @staticmethod
    def _check_declared_endpoints(instance: CorrespondenceNetwork) -> None:
        left = set(instance.left)
        right = set(instance.right)
        for left_member, right_member in instance.correspondences:
            if left_member not in left:
                raise TopologyInvariantError(
                    "correspondence_network.declared_endpoints: endpoint must be declared on the left"
                )
            if right_member not in right:
                raise TopologyInvariantError(
                    "correspondence_network.declared_endpoints: endpoint must be declared on the right"
                )
