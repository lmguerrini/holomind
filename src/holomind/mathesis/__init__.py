"""Mathesis: versioned registries of primitives, operators, topologies, lenses and metrics, and the
topology library those registries declare against. There is no lens runtime here and no execution
plan: a ``LensRecord`` names the primitive sets, operator sets, topologies and metrics a lens draws
on, it does not run anything."""

from __future__ import annotations

from .interfaces import (
    InvariantStatement,
    LensRecord,
    MathesisRecord,
    MetricRecord,
    OperatorRecord,
    ParameterName,
    PrimitiveRecord,
    SetSlug,
    SourcePassage,
    TestName,
    TopologyRecord,
    TypedConfidence,
)
from .lull import count_chambers
from .registry import (
    Registries,
    Registry,
    RegistryRefusal,
    RegistryReport,
    RegistryValidator,
    load_registries,
    report,
)
from .vocabularies import (
    NODE_ROLE,
    OPERATIONAL_USE,
    ROW_RULE,
    TOPOLOGY_KIND,
    VALIDATION_STATUS,
    NodeRole,
    OperationalUse,
    RowRule,
    TopologyKind,
    ValidationStatus,
)

__all__ = (
    "NODE_ROLE",
    "OPERATIONAL_USE",
    "ROW_RULE",
    "TOPOLOGY_KIND",
    "VALIDATION_STATUS",
    "InvariantStatement",
    "LensRecord",
    "MathesisRecord",
    "MetricRecord",
    "NodeRole",
    "OperationalUse",
    "OperatorRecord",
    "ParameterName",
    "PrimitiveRecord",
    "Registries",
    "Registry",
    "RegistryRefusal",
    "RegistryReport",
    "RegistryValidator",
    "RowRule",
    "SetSlug",
    "SourcePassage",
    "TestName",
    "TopologyKind",
    "TopologyRecord",
    "TypedConfidence",
    "ValidationStatus",
    "count_chambers",
    "load_registries",
    "report",
)
