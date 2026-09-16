"""Defined but not yet operational: symbolic compression is declared, never executed, here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from .base import Topology, TopologyParameters


@dataclass(frozen=True)
class SymbolicCompression(Topology):
    kind: ClassVar[str] = "symbolic_compression"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {}

    class Parameters(TopologyParameters):
        pass

    @classmethod
    def check_invariants(cls, instance: SymbolicCompression, checks: tuple[str, ...] | None = None) -> None:
        raise NotImplementedError("deferred")

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[SymbolicCompression], None]]:
        return {}
