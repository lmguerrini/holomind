"""Every node is a declared projection of the same source set, marked either part or whole."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

from pydantic import model_validator

from ..vocabularies import NodeRole
from .base import (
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
class HolographicNetwork(Topology):
    kind: ClassVar[str] = "holographic_network"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "non_empty_source_set": "The source set carries at least one member.",
        "unique_source_set": "Every member of the source set is unique.",
        "non_empty_nodes": "The network carries at least one node.",
        "valid_projections": (
            "Every node projects a non-empty subset of the source set: the whole set when marked "
            "whole, a strict subset when marked part."
        ),
    }

    class Parameters(TopologyParameters):
        source_set: tuple[Identifier, ...] = ()
        # Each node is (name, projected_subset, role); role is the closed "part" | "whole" vocabulary.
        nodes: tuple[tuple[Identifier, tuple[Identifier, ...], NodeRole], ...] = ()

        @model_validator(mode="after")
        def _refuse_repeated_members(self) -> HolographicNetwork.Parameters:
            require_distinct("holographic_network", "source_set", self.source_set)
            require_distinct(
                "holographic_network", "nodes", (name for name, _projection, _role in self.nodes)
            )
            for index, (_name, projection, _role) in enumerate(self.nodes):
                require_distinct("holographic_network", f"nodes[{index}] projection", projection)
            return self

    source_set: tuple[str, ...] = field(default=())
    nodes: tuple[tuple[str, tuple[str, ...], str], ...] = field(default=())

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_set", deep_tuple(self.source_set))
        object.__setattr__(self, "nodes", deep_tuple(self.nodes))

    @classmethod
    def check_invariants(cls, instance: HolographicNetwork, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[HolographicNetwork], None]]:
        return {
            "non_empty_source_set": cls._check_non_empty_source_set,
            "unique_source_set": cls._check_unique_source_set,
            "non_empty_nodes": cls._check_non_empty_nodes,
            "valid_projections": cls._check_valid_projections,
        }

    @staticmethod
    def _check_non_empty_source_set(instance: HolographicNetwork) -> None:
        if not instance.source_set:
            raise TopologyInvariantError(
                "holographic_network.non_empty_source_set: requires a non-empty source set"
            )

    @staticmethod
    def _check_unique_source_set(instance: HolographicNetwork) -> None:
        if len(set(instance.source_set)) != len(instance.source_set):
            raise TopologyInvariantError(
                "holographic_network.unique_source_set: source set members must be unique"
            )

    @staticmethod
    def _check_non_empty_nodes(instance: HolographicNetwork) -> None:
        if not instance.nodes:
            raise TopologyInvariantError("holographic_network.non_empty_nodes: requires at least one node")

    @staticmethod
    def _check_valid_projections(instance: HolographicNetwork) -> None:
        source = set(instance.source_set)
        for _name, projection, role in instance.nodes:
            if not projection:
                raise TopologyInvariantError(
                    "holographic_network.valid_projections: node projection must be non-empty"
                )
            repeated = first_repeated(projection)
            if repeated is not None:
                raise TopologyInvariantError(
                    f"holographic_network.valid_projections: node projection repeats {repeated!r}"
                )
            if not set(projection) <= source:
                raise TopologyInvariantError(
                    "holographic_network.valid_projections: node must project the shared source set"
                )
            if role == "whole":
                if set(projection) != source:
                    raise TopologyInvariantError(
                        "holographic_network.valid_projections: whole node must project the entire source set"
                    )
            elif role == "part":
                if set(projection) == source:
                    raise TopologyInvariantError(
                        "holographic_network.valid_projections: part node must project a strict subset"
                    )
            else:
                raise TopologyInvariantError(
                    "holographic_network.valid_projections: node role must be 'part' or 'whole'"
                )
