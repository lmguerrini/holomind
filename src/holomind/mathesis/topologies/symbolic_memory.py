"""An ordered, finite set of loci, each with a unique address."""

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
class SymbolicMemory(Topology):
    kind: ClassVar[str] = "symbolic_memory"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "non_empty_loci": "The memory carries at least one locus.",
        "unique_addresses": "Every locus address is unique.",
    }

    class Parameters(TopologyParameters):
        # Each locus is (address, label); order in the tuple is the memorised order.
        loci: tuple[tuple[Identifier, Identifier], ...] = ()

        @model_validator(mode="after")
        def _refuse_repeated_addresses(self) -> SymbolicMemory.Parameters:
            require_distinct("symbolic_memory", "loci", (address for address, _label in self.loci))
            return self

    loci: tuple[tuple[str, str], ...] = field(default=())

    def __post_init__(self) -> None:
        object.__setattr__(self, "loci", deep_tuple(self.loci))

    @classmethod
    def check_invariants(cls, instance: SymbolicMemory, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[SymbolicMemory], None]]:
        return {
            "non_empty_loci": cls._check_non_empty_loci,
            "unique_addresses": cls._check_unique_addresses,
        }

    @staticmethod
    def _check_non_empty_loci(instance: SymbolicMemory) -> None:
        if not instance.loci:
            raise TopologyInvariantError("symbolic_memory.non_empty_loci: requires at least one locus")

    @staticmethod
    def _check_unique_addresses(instance: SymbolicMemory) -> None:
        addresses = [address for address, _label in instance.loci]
        if len(set(addresses)) != len(addresses):
            raise TopologyInvariantError("symbolic_memory.unique_addresses: addresses must be unique")
