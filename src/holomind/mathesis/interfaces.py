"""Mathesis registry interfaces: primitives, operators, topologies, lenses and metrics.

Every record here is a closed, versioned registry entry, not a runtime value: a ``TopologyRecord``
declares invariants and parameters, it does not execute them (``holomind.mathesis.topologies`` does
that); a ``LensRecord`` names the primitive sets, operator sets, topologies and metrics a lens draws on,
it carries no execution plan. Nothing invents a citation: a passage without a resolvable citation id
carries ``pending_citation=True`` instead, never a fabricated id. A topology's ``invariants`` are its
checks: each statement names the check id it repeats, and the set of check ids is derived from the
statements, never declared beside them.

Every identifier-shaped field is typed by a pinned pattern, never as a bare ``str``: a set reference
is a ``SetSlug``, a record reference is a ``CanonicalId`` further shaped by the id rule of the kind it
names (``hm.topology.``, ``hm.metric.``) where the kind is fixed, a golden-test name is a
``TestName``, and the key of a dict field naming a parameter (a limit, a topology parameter) is a
``ParameterName``. A parameter's string value is an identifier of the topology's own structure or a
member of one of its closed vocabularies, so it carries the pinned identifier pattern too. The shape
is pinned here; whether a reference resolves to an entry in another registry is not checked here.
No string of any record carries a NUL character: ``MathesisRecord`` refuses one in every field, by
field name, whether the field is free text or an identifier; and a tuple of references on a record
(``golden_tests``, ``applies_to``, ``primitive_sets``, ``operator_sets``, ``topologies``, ``metrics``,
``inputs``) is a set, so a repeated member is refused by field name too.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

from ..domain._base import CanonicalRecord
from ..domain.identity import SAFE_INTEGER_MAX, CanonicalId
from ..domain.vocabularies import EpistemicAxisValue, EpistemicMode, GraphRelationFamily
from .vocabularies import OperationalUse, TopologyKind, ValidationStatus

# A "set" slug is dot-separated (``pythagorean.ratios``, ``lull.figure_a``): at least two lowercase,
# digit-and-underscore segments joined by dots. It is distinct from ``CanonicalId``, which only forbids
# whitespace: a set slug is a naming convention this layer owns and checks for itself.
_SET_SLUG_PATTERN = r"^[a-z0-9]+(?:_[a-z0-9]+)*(?:\.[a-z0-9]+(?:_[a-z0-9]+)*)+(?![\s\S])"
SetSlug = Annotated[str, StringConstraints(pattern=_SET_SLUG_PATTERN)]

# A golden-test name is a test identifier (``test_golden_…``), not a canonical id: lowercase, digits
# and underscores after the ``test_`` prefix, nothing else.
_TEST_NAME_PATTERN = r"^test_[a-z0-9_]+(?![\s\S])"
TestName = Annotated[str, StringConstraints(pattern=_TEST_NAME_PATTERN)]

# A parameter name is the key of a dict field that names a parameter (``limits``, ``parameters``): a
# lowercase letter followed by up to 63 lowercase letters, digits or underscores, nothing else.
_PARAMETER_NAME_PATTERN = r"^[a-z][a-z0-9_]{0,63}(?![\s\S])"
ParameterName = Annotated[str, StringConstraints(pattern=_PARAMETER_NAME_PATTERN)]

VersionInt = Annotated[int, Field(ge=1, le=SAFE_INTEGER_MAX)]
ArityInt = Annotated[int, Field(ge=1, le=SAFE_INTEGER_MAX)]
BoundedInt = Annotated[int, Field(ge=1, le=SAFE_INTEGER_MAX)]

# A topology parameter value: a string is an identifier of the topology's own structure or a member
# of one of its closed vocabularies, and carries the pinned identifier pattern either way.
type ParameterValue = int | CanonicalId | bool | tuple[ParameterValue, ...]


def first_repeated(members: Iterable[str]) -> str | None:
    """The first member of ``members`` that repeats an earlier one, or None when all are distinct."""
    seen: set[str] = set()
    for member in members:
        if member in seen:
            return member
        seen.add(member)
    return None


def refuse_nul_characters(value: object, field_name: str) -> None:
    """Refuse a NUL character in ``value`` or in any string nested in it (a tuple member, a dict key
    or value), naming ``field_name``; a nested model is not walked, it refuses its own."""
    if isinstance(value, str):
        if "\x00" in value:
            raise ValueError(f"{field_name}: a NUL character is refused")
    elif isinstance(value, dict):
        for key, sub in value.items():
            refuse_nul_characters(key, field_name)
            refuse_nul_characters(sub, field_name)
    elif isinstance(value, (list, tuple)):
        for item in value:
            refuse_nul_characters(item, field_name)


class MathesisRecord(CanonicalRecord):
    """The shared base of every mathesis interface record: no field carries a NUL character, and a
    tuple of strings (a tuple of references) repeats no member."""

    @model_validator(mode="after")
    def refuses_nul_characters(self) -> MathesisRecord:
        for field_name in type(self).model_fields:
            value = getattr(self, field_name)
            if not isinstance(value, BaseModel):
                refuse_nul_characters(value, field_name)
        return self

    @model_validator(mode="after")
    def refuses_repeated_references(self) -> MathesisRecord:
        for field_name in type(self).model_fields:
            value = getattr(self, field_name)
            if isinstance(value, tuple) and all(isinstance(member, str) for member in value):
                repeated = first_repeated(value)
                if repeated is not None:
                    raise ValueError(f"{field_name} repeats {repeated!r}")
        return self


def _require_id_shape(id_: str, kind: str, *, set_value: str | None = None) -> None:
    """Refuse an id that is not ``hm.<kind>.<slug>``, or, when ``set_value`` is given,
    ``hm.<kind>.<set_value>.<slug>``: the trailing slug itself carries no further dot."""
    prefix = f"hm.{kind}."
    if not id_.startswith(prefix):
        raise ValueError(f"id must start with {prefix!r}")
    remainder = id_[len(prefix) :]
    if set_value is not None:
        set_prefix = f"{set_value}."
        if not remainder.startswith(set_prefix):
            raise ValueError(f"id must continue with the set {set_value!r}")
        remainder = remainder[len(set_prefix) :]
    if not remainder or "." in remainder:
        raise ValueError(f"id must end in a single dot-free slug, got {remainder!r}")


def _require_reference_shapes(references: tuple[str, ...], field_name: str, kind: str) -> None:
    """Refuse a record reference in ``field_name`` that does not carry the id shape of ``kind``."""
    for reference in references:
        try:
            _require_id_shape(reference, kind)
        except ValueError as error:
            raise ValueError(f"{field_name} reference {reference!r}: {error}") from error


def _require_record_reference_shape(id_: str, field_name: str) -> None:
    """Refuse a reference that is not ``hm.<kind>.<slug…>``: the kind is not pinned (a metric may read
    a primitive, an operator or a topology), but the reference must be a registry id, never a path or
    a bare word."""
    parts = id_.split(".")
    if parts[0] != "hm" or len(parts) < 3 or not all(parts):
        raise ValueError(f"{field_name} reference {id_!r}: reference must be shaped hm.<kind>.<slug>")


class TypedConfidence(MathesisRecord):
    """Two independent typed axes; never a single confidence scalar."""

    historical: EpistemicAxisValue
    computational: EpistemicAxisValue


class SourcePassage(MathesisRecord):
    """A bibliographic reference, either already resolved to a HoloMind citation or explicitly pending
    one; never both, never neither."""

    work: str = Field(min_length=1)
    part: str = Field(min_length=1)
    edition_family: str = Field(min_length=1)
    citation_id: CanonicalId | None = None
    pending_citation: bool = False

    @model_validator(mode="after")
    def exactly_one_citation_state(self) -> SourcePassage:
        if (self.citation_id is not None) == self.pending_citation:
            raise ValueError("exactly one of citation_id or pending_citation=True must hold")
        return self


class InvariantStatement(MathesisRecord):
    """One invariant of a topology entry: the id of the check that enforces it and the check's own
    canonical statement. ``check=None`` is admitted only for the single statement of a deferred entry."""

    check: CanonicalId | None = None
    statement: str = Field(min_length=1)


class PrimitiveRecord(MathesisRecord):
    id: CanonicalId
    primitive_set: SetSlug
    symbol: str = Field(min_length=1)
    meaning: str = Field(min_length=1)
    source_passages: tuple[SourcePassage, ...] = ()
    historical_rule: str = Field(min_length=1)
    software_mapping: str = Field(min_length=1)
    confidence: TypedConfidence
    reviewed_by: CanonicalId
    golden_tests: tuple[TestName, ...] = ()
    version: VersionInt
    validation_status: ValidationStatus
    synthetic: bool = False

    @model_validator(mode="after")
    def id_matches_primitive_set(self) -> PrimitiveRecord:
        _require_id_shape(self.id, "primitive", set_value=self.primitive_set)
        return self


class OperatorRecord(MathesisRecord):
    id: CanonicalId
    operator_set: SetSlug
    arity: ArityInt
    historical_operator: str = Field(min_length=1)
    normalized_operator: GraphRelationFamily
    applies_to: tuple[SetSlug, ...] = ()
    rule: str = Field(min_length=1)
    mapping: str = Field(min_length=1)
    limits: dict[ParameterName, BoundedInt] = Field(default_factory=dict)
    source_passages: tuple[SourcePassage, ...] = ()
    confidence: TypedConfidence
    reviewed_by: CanonicalId
    golden_tests: tuple[TestName, ...] = ()
    version: VersionInt
    validation_status: ValidationStatus
    synthetic: bool = False

    @model_validator(mode="after")
    def id_matches_operator_set(self) -> OperatorRecord:
        _require_id_shape(self.id, "operator", set_value=self.operator_set)
        return self


class TopologyRecord(MathesisRecord):
    id: CanonicalId
    topology_kind: TopologyKind
    version: VersionInt
    invariants: tuple[InvariantStatement, ...] = Field(min_length=1)
    layout_contract: str = Field(min_length=1)
    historical_rule: str | None = Field(default=None, min_length=1)
    operational_use: OperationalUse
    parameters: dict[ParameterName, ParameterValue] = Field(default_factory=dict)
    source_passages: tuple[SourcePassage, ...] = ()
    confidence: TypedConfidence
    reviewed_by: CanonicalId
    golden_tests: tuple[TestName, ...] = ()
    validation_status: ValidationStatus
    synthetic: bool = False

    @property
    def checks(self) -> tuple[str, ...]:
        """The check ids the invariants name, in statement order; derived, never declared."""
        return tuple(statement.check for statement in self.invariants if statement.check is not None)

    @model_validator(mode="after")
    def id_matches_topology_shape(self) -> TopologyRecord:
        _require_id_shape(self.id, "topology")
        return self

    @model_validator(mode="after")
    def deferred_if_and_only_if_compression(self) -> TopologyRecord:
        if self.topology_kind == "symbolic_compression" and self.operational_use != "deferred":
            raise ValueError("symbolic_compression must be declared deferred")
        if self.operational_use == "deferred" and self.topology_kind != "symbolic_compression":
            raise ValueError(
                "operational_use='deferred' is admitted only for topology_kind='symbolic_compression', "
                f"not for {self.topology_kind!r}"
            )
        return self


class LensRecord(MathesisRecord):
    id: CanonicalId
    name: str = Field(min_length=1)
    version: VersionInt
    primitive_sets: tuple[SetSlug, ...] = ()
    operator_sets: tuple[SetSlug, ...] = ()
    topologies: tuple[CanonicalId, ...] = ()
    metrics: tuple[CanonicalId, ...] = ()
    source_passages: tuple[SourcePassage, ...] = ()
    confidence: TypedConfidence
    reviewed_by: CanonicalId
    golden_tests: tuple[TestName, ...] = ()
    validation_status: ValidationStatus
    # Deprecated: a lens carries no truth mode of its own -- the run's mode is the plan's. Kept
    # only so the registry loader can refuse a non-None value by name (see RegistryValidator); no
    # consumer reads it (see the grep test in tests/unit/mathesis).
    epistemic_mode: EpistemicMode | None = None
    interpretation_boundary: str = Field(min_length=1)
    synthetic: bool = False

    @model_validator(mode="after")
    def id_matches_lens_shape(self) -> LensRecord:
        _require_id_shape(self.id, "lens")
        return self

    @model_validator(mode="after")
    def references_match_their_kind_shape(self) -> LensRecord:
        _require_reference_shapes(self.topologies, "topologies", "topology")
        _require_reference_shapes(self.metrics, "metrics", "metric")
        return self


class MetricRecord(MathesisRecord):
    id: CanonicalId
    computes: str = Field(min_length=1)
    inputs: tuple[CanonicalId, ...] = ()
    deterministic: bool
    version: VersionInt
    source_passages: tuple[SourcePassage, ...] = ()
    confidence: TypedConfidence
    reviewed_by: CanonicalId
    golden_tests: tuple[TestName, ...] = ()
    validation_status: ValidationStatus
    synthetic: bool = False

    @model_validator(mode="after")
    def id_matches_metric_shape(self) -> MetricRecord:
        _require_id_shape(self.id, "metric")
        return self

    @model_validator(mode="after")
    def inputs_are_record_references(self) -> MetricRecord:
        for reference in self.inputs:
            _require_record_reference_shape(reference, "inputs")
        return self

    @model_validator(mode="after")
    def deterministic_must_be_true(self) -> MetricRecord:
        if not self.deterministic:
            raise ValueError("a metric record must declare deterministic=True")
        return self
