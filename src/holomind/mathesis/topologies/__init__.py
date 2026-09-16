"""The topology library: ten operational topologies and one deferred one, each checkable in isolation.

A topology class is a structure, not a database or a layout: ``TOPOLOGY_CLASSES`` maps a registry
entry's ``topology_kind`` to the class that can be built from its ``parameters`` and checked with
``check_invariants``.
"""

from __future__ import annotations

from .base import DEFERRED_STATEMENT, Topology, TopologyInvariantError
from .correspondence_network import CorrespondenceNetwork
from .generative_alphabet import GenerativeAlphabet
from .harmonic_ratio import HarmonicRatio
from .hierarchical_tree import HierarchicalTree
from .holographic_network import HolographicNetwork
from .musical_table import MusicalTable
from .relational_wheel import RelationalWheel
from .rotating_wheel import RotatingWheel
from .state_transition_matrix import StateTransitionMatrix
from .symbolic_compression import SymbolicCompression
from .symbolic_memory import SymbolicMemory

TOPOLOGY_CLASSES: dict[str, type[Topology]] = {
    "rotating_wheel": RotatingWheel,
    "relational_wheel": RelationalWheel,
    "hierarchical_tree": HierarchicalTree,
    "state_transition_matrix": StateTransitionMatrix,
    "generative_alphabet": GenerativeAlphabet,
    "harmonic_ratio": HarmonicRatio,
    "symbolic_memory": SymbolicMemory,
    "correspondence_network": CorrespondenceNetwork,
    "musical_table": MusicalTable,
    "holographic_network": HolographicNetwork,
    "symbolic_compression": SymbolicCompression,
}

__all__ = (
    "DEFERRED_STATEMENT",
    "TOPOLOGY_CLASSES",
    "CorrespondenceNetwork",
    "GenerativeAlphabet",
    "HarmonicRatio",
    "HierarchicalTree",
    "HolographicNetwork",
    "MusicalTable",
    "RelationalWheel",
    "RotatingWheel",
    "StateTransitionMatrix",
    "SymbolicCompression",
    "SymbolicMemory",
    "Topology",
    "TopologyInvariantError",
)
