"""Mathesis-only closed vocabularies.

These are internal to the mathesis layer and distinct from the shared, generated vocabularies in
``holomind.domain.vocabularies``: a topology kind here is a lowercase registry-facing slug (the tag a
JSON population entry carries), not the PascalCase graph-node label the domain layer's semantic
``Topology`` record uses for its own ``topology_kind`` field.
"""

from __future__ import annotations

from typing import Literal

TOPOLOGY_KIND: tuple[str, ...] = (
    "rotating_wheel",
    "relational_wheel",
    "hierarchical_tree",
    "state_transition_matrix",
    "generative_alphabet",
    "harmonic_ratio",
    "symbolic_memory",
    "correspondence_network",
    "musical_table",
    "holographic_network",
    "symbolic_compression",
)
TopologyKind = Literal[
    "rotating_wheel",
    "relational_wheel",
    "hierarchical_tree",
    "state_transition_matrix",
    "generative_alphabet",
    "harmonic_ratio",
    "symbolic_memory",
    "correspondence_network",
    "musical_table",
    "holographic_network",
    "symbolic_compression",
]

# No third answer: a registry entry either declares its state or it does not exist yet.
VALIDATION_STATUS: tuple[str, ...] = ("declared", "validated", "deprecated")
ValidationStatus = Literal["declared", "validated", "deprecated"]

OPERATIONAL_USE: tuple[str, ...] = ("active", "deferred")
OperationalUse = Literal["active", "deferred"]

# The row rule a state transition matrix is checked against: closed, never a free identifier.
ROW_RULE: tuple[str, ...] = ("boolean", "rows_sum_to")
RowRule = Literal["boolean", "rows_sum_to"]

# The role of a holographic node: it projects a strict part of the source set, or the whole of it.
NODE_ROLE: tuple[str, ...] = ("part", "whole")
NodeRole = Literal["part", "whole"]
