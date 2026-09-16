"""The abstract topology base, its invariant-violation error, and the declared-checks dispatch every
concrete topology class shares.

A topology class is a plain, frozen value object, not a validated ``CanonicalRecord``: it can be
constructed directly from a registry entry's ``parameters`` and then checked, so a violation names the
specific invariant it breaks rather than failing opaquely during construction. Baseline shape sanity
(non-empty collections, unique identifiers, well-typed pairs) is enforced by each class's nested
``Parameters`` model at construction time: every collection of identifiers a topology treats as a set
refuses a repeated member there, naming the field and the member, and a check whose statement speaks
of a set enforces the same distinctness itself. ``check_invariants`` runs exactly the checks a
registry entry declares, nothing more, nothing hardcoded.

``SUPPORTED_CHECKS`` is an ordered mapping from check id to the one canonical statement of that check,
in the class's own wording: a registry entry's ``invariants`` must repeat those statements byte for
byte, so the prose an entry carries is exactly the set of checks that run against it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ...domain.identity import SAFE_INTEGER_MAX, CanonicalId, NonNegativeSafeInt
from ..interfaces import first_repeated, refuse_nul_characters
from ..vocabularies import TopologyKind

# An identifier a topology class carries as a bare string (a ring position, a node name, a member):
# the pinned identifier pattern, closed the same way every other mathesis identifier-shaped field is.
Identifier = CanonicalId

# A declared count a check compares an instance's structure against (``ring_count``, ``term_count``,
# ``member_count``, ``level_count``, a table dimension): bounded the same way every other mathesis
# integer is.
BoundedInt = Annotated[int, Field(ge=1, le=SAFE_INTEGER_MAX)]

# A term or cell inside a topology's own structure (a ratio term, a matrix cell, a target row sum):
# zero is admitted at the type level and refused, where a check refuses it, by that check.
NonNegativeInt = NonNegativeSafeInt

# The one statement a deferred topology entry carries in place of its checks.
DEFERRED_STATEMENT = "declared but not yet operational"


class TopologyInvariantError(ValueError):
    """Raised by ``check_invariants`` naming the one check id an instance violates."""


def require_distinct(kind: str, field_name: str, members: Iterable[str]) -> None:
    """Refuse a repeated member of a collection a topology treats as a set, naming the field and the
    member; raised inside a ``Parameters`` validator, so pydantic reports it as a validation error."""
    repeated = first_repeated(members)
    if repeated is not None:
        raise ValueError(f"{kind} {field_name} repeats {repeated!r}")


class TopologyParameters(BaseModel):
    """Strict, closed typed parameters for a topology class's constructor.

    ``strict=True`` refuses a ``bool`` where an ``int`` is declared (pydantic treats ``bool`` as
    distinct from ``int`` in strict mode); ``extra="forbid"`` closes the key set the same way every
    other mathesis interface does. Every concrete topology class nests its own ``Parameters``
    subclass naming its own typed, closed field set. ``regex_engine="python-re"`` matches the shared
    ``CanonicalRecord`` configuration, so the pinned identifier pattern is applied unchanged. That
    pattern forbids whitespace only, so a NUL character is refused here, by field name.
    """

    model_config = ConfigDict(strict=True, extra="forbid", regex_engine="python-re")

    @model_validator(mode="after")
    def refuses_nul_characters(self) -> TopologyParameters:
        for field_name in type(self).model_fields:
            refuse_nul_characters(getattr(self, field_name), field_name)
        return self


class Topology(ABC):
    kind: ClassVar[TopologyKind]
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {}

    @classmethod
    @abstractmethod
    def _check_table(cls) -> dict[str, Callable[[Topology], None]]:
        """Map every id in ``SUPPORTED_CHECKS``, in the same order, to the method that performs it."""

    @classmethod
    @abstractmethod
    def check_invariants(cls, instance: Topology, checks: tuple[str, ...] | None = None) -> None:
        """Raise ``TopologyInvariantError`` naming the first declared check ``instance`` violates.

        ``checks`` defaults to every id in ``SUPPORTED_CHECKS``; a registry entry instead passes
        exactly the check ids it declares, so only those run.
        """


def run_declared_checks(
    topology_cls: type[Topology], instance: Topology, checks: tuple[str, ...] | None
) -> None:
    """Shared dispatch every concrete ``check_invariants`` delegates to."""
    selected = tuple(topology_cls.SUPPORTED_CHECKS) if checks is None else checks
    table = topology_cls._check_table()
    unknown = [check_id for check_id in selected if check_id not in table]
    if unknown:
        raise TopologyInvariantError(f"{topology_cls.kind}: unknown check id(s) {unknown}")
    for check_id in selected:
        table[check_id](instance)


def deep_tuple(value: object) -> object:
    """Recursively convert every list nested in ``value`` to a tuple, leaving other values untouched.

    A registry entry's ``parameters`` are already tuple-shaped once validated through a class's
    ``Parameters`` model, but a topology class can also be built directly (as the tests do) from
    JSON-shaped list literals; this lets both callers hand a class the same field values.
    """
    if isinstance(value, (list, tuple)):
        return tuple(deep_tuple(item) for item in value)
    return value
