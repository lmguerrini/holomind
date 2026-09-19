"""Versioned, in-memory registries loaded from tracked JSON, and the refusals that guard them.

Every registry file under ``fixtures/mathesis/`` is ``{"registry_version": int, "entries": [...]}``.
Nothing is fetched, cached or written back here: loading is a pure read of tracked data into typed,
already-validated records, and every refusal names the specific rule an entry broke.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ..domain._base import CanonicalRecord
from ..domain.identity import SAFE_INTEGER_MAX
from .interfaces import LensRecord, MetricRecord, OperatorRecord, PrimitiveRecord, TopologyRecord
from .topologies import DEFERRED_STATEMENT, TOPOLOGY_CLASSES, Topology, TopologyInvariantError

LAYOUT_KEYS: frozenset[str] = frozenset(
    {
        "x",
        "y",
        "z",
        "position",
        "positions",
        "coordinates",
        "layout",
        "colour",
        "color",
        "radius",
        "angle",
        "size",
        "width",
        "height",
        "seed",
    }
)

REGISTRY_FILE_NAMES: dict[str, str] = {
    "primitives": "primitives.json",
    "operators": "operators.json",
    "topologies": "topologies.json",
    "lenses": "lenses.json",
    "metrics": "metrics.json",
}

REGISTRY_TOP_LEVEL_KEYS: frozenset[str] = frozenset({"registry_version", "entries"})


class RegistryRefusal(ValueError):
    """Raised when a registry file or entry violates one of the mathesis population invariants."""


@dataclass(frozen=True)
class Registry[T: CanonicalRecord]:
    registry_version: int
    entries: tuple[T, ...]

    def __len__(self) -> int:
        return len(self.entries)

    def __iter__(self):
        return iter(self.entries)

    def by_id(self, entry_id: str) -> T:
        for entry in self.entries:
            if entry.id == entry_id:
                return entry
        raise KeyError(entry_id)


@dataclass(frozen=True)
class Registries:
    primitives: Registry[PrimitiveRecord]
    operators: Registry[OperatorRecord]
    topologies: Registry[TopologyRecord]
    lenses: Registry[LensRecord]
    metrics: Registry[MetricRecord]


@dataclass(frozen=True)
class RegistryReport:
    """``entries_pending_citation`` counts entries carrying at least one pending passage;
    ``passages_pending_citation`` counts the pending ``SourcePassage`` records themselves."""

    counts: dict[str, int]
    entries_pending_citation: int
    passages_pending_citation: int
    pending_citation_ids: tuple[str, ...]


def _find_layout_keys(value: object, found: set[str]) -> None:
    if isinstance(value, dict):
        for key, sub in value.items():
            if key in LAYOUT_KEYS:
                found.add(key)
            _find_layout_keys(sub, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _find_layout_keys(item, found)


class RegistryValidator:
    """Refuses a registry entry that violates any of the mathesis population invariants.

    Duplicate-id and version-regression tracking is stateful across the entries handed to a single
    validator instance: use one instance per registry file, in entry order.
    """

    def __init__(self) -> None:
        self._seen_versions: dict[str, int] = {}

    def validate(self, entry: CanonicalRecord) -> None:
        self._refuse_layout_keys(entry)
        self._refuse_id_regression(entry)
        self._refuse_missing_provenance(entry)
        self._refuse_synthetic_outside_tier0(entry)
        self._refuse_validated_without_resolved_citation(entry)
        if isinstance(entry, LensRecord):
            self._refuse_lens_epistemic_mode(entry)
        if isinstance(entry, TopologyRecord):
            self._refuse_topology_invariant_violation(entry)

    def _refuse_layout_keys(self, entry: CanonicalRecord) -> None:
        found: set[str] = set()
        _find_layout_keys(entry.model_dump(mode="json"), found)
        if found:
            raise RegistryRefusal(f"{entry.id}: entry carries refused layout keys {sorted(found)}")

    def _refuse_id_regression(self, entry: CanonicalRecord) -> None:
        version = entry.version
        previous = self._seen_versions.get(entry.id)
        if previous is not None:
            if version < previous:
                raise RegistryRefusal(
                    f"{entry.id}: version {version} regresses a previously loaded version {previous}"
                )
            raise RegistryRefusal(f"{entry.id}: duplicate id")
        self._seen_versions[entry.id] = version

    @staticmethod
    def _provenance_of(entry: CanonicalRecord) -> tuple[tuple[object, ...], bool]:
        """``(source_passages, synthetic)`` of ``entry``; a record type that declares neither field
        is a defect of the code, refused by name, never a record the provenance rule skips."""
        fields = type(entry).model_fields
        missing = [name for name in ("source_passages", "synthetic") if name not in fields]
        if missing:
            raise RegistryRefusal(
                f"{type(entry).__name__}: record type declares no provenance field(s) {missing}; "
                "every registry record type must carry source_passages and synthetic"
            )
        return entry.source_passages, entry.synthetic

    def _refuse_missing_provenance(self, entry: CanonicalRecord) -> None:
        source_passages, synthetic = self._provenance_of(entry)
        if not source_passages and not synthetic:
            raise RegistryRefusal(f"{entry.id}: entry carries neither source_passages nor synthetic=True")

    def _refuse_synthetic_outside_tier0(self, entry: CanonicalRecord) -> None:
        _source_passages, synthetic = self._provenance_of(entry)
        if not synthetic:
            return
        fields = type(entry).model_fields
        set_field = next((name for name in ("primitive_set", "operator_set") if name in fields), None)
        if set_field is None:
            raise RegistryRefusal(
                f"{entry.id}: synthetic=True is refused for {type(entry).__name__}, which carries no "
                "primitive_set or operator_set that could start with 'tier0.'"
            )
        set_value = getattr(entry, set_field)
        if not set_value.startswith("tier0."):
            raise RegistryRefusal(
                f"{entry.id}: synthetic=True is refused outside a {set_field} starting with 'tier0.'"
            )

    def _refuse_validated_without_resolved_citation(self, entry: CanonicalRecord) -> None:
        if entry.validation_status != "validated":
            return
        source_passages, _synthetic = self._provenance_of(entry)
        if not any(passage.citation_id is not None for passage in source_passages):
            raise RegistryRefusal(
                f"{entry.id}: validation_status='validated' requires at least one source passage "
                "carrying a resolved citation_id"
            )

    def _refuse_lens_epistemic_mode(self, entry: LensRecord) -> None:
        """A lens carries no truth mode; the run's mode is the plan's -- refused by name, never
        silently ignored."""
        if entry.epistemic_mode is not None:
            raise RegistryRefusal(
                f"{entry.id}: epistemic_mode is refused on a lens; a lens carries no truth mode, "
                "the run's mode is the plan's"
            )

    def _refuse_topology_invariant_violation(self, entry: TopologyRecord) -> None:
        topology_cls = TOPOLOGY_CLASSES[entry.topology_kind]
        if entry.operational_use == "deferred":
            self._refuse_deferred_statement_mismatch(entry)
        else:
            self._refuse_invariants_not_covering_every_check(entry, topology_cls)
        try:
            validated = topology_cls.Parameters.model_validate(entry.parameters)
            instance = topology_cls(**validated.model_dump())
            topology_cls.check_invariants(instance, entry.checks)
        except NotImplementedError as error:
            # Only a deferred topology may refuse execution by design; an active entry whose checker
            # is not implemented is a defect of the entry, not a state to load past.
            if entry.operational_use != "deferred":
                raise RegistryRefusal(
                    f"{entry.id}: the checker of {topology_cls.kind} is not implemented for an "
                    "active topology"
                ) from error
        except TopologyInvariantError as error:
            raise RegistryRefusal(f"{entry.id}: {error}") from error
        except (ValidationError, TypeError, ValueError, KeyError) as error:
            raise RegistryRefusal(
                f"{entry.id}: parameters do not fit {topology_cls.__name__}: {error}"
            ) from error

    @staticmethod
    def _refuse_deferred_statement_mismatch(entry: TopologyRecord) -> None:
        if len(entry.invariants) != 1:
            raise RegistryRefusal(
                f"{entry.id}: a deferred topology carries exactly one statement, "
                f"found {len(entry.invariants)}"
            )
        (statement,) = entry.invariants
        if statement.check is not None:
            raise RegistryRefusal(
                f"{entry.id}: a deferred topology names no check, found {statement.check!r}"
            )
        if statement.statement != DEFERRED_STATEMENT:
            raise RegistryRefusal(
                f"{entry.id}: a deferred topology statement must read {DEFERRED_STATEMENT!r}, "
                f"found {statement.statement!r}"
            )

    @staticmethod
    def _refuse_invariants_not_covering_every_check(
        entry: TopologyRecord, topology_cls: type[Topology]
    ) -> None:
        supported = topology_cls.SUPPORTED_CHECKS
        seen: list[str] = []
        for statement in entry.invariants:
            check = statement.check
            if check is None:
                raise RegistryRefusal(
                    f"{entry.id}: an active topology statement must name a check, "
                    f"found {statement.statement!r}"
                )
            if check not in supported:
                raise RegistryRefusal(f"{entry.id}: unknown check id {check!r} for {topology_cls.kind}")
            if check in seen:
                raise RegistryRefusal(f"{entry.id}: duplicate check id {check!r}")
            if statement.statement != supported[check]:
                raise RegistryRefusal(
                    f"{entry.id}: statement for check {check!r} diverges from the canonical statement: "
                    f"{statement.statement!r} != {supported[check]!r}"
                )
            seen.append(check)
        missing = [check for check in supported if check not in seen]
        if missing:
            raise RegistryRefusal(
                f"{entry.id}: invariants omit supported check id(s) {missing} of {topology_cls.kind}"
            )
        if seen != list(supported):
            raise RegistryRefusal(
                f"{entry.id}: invariants must follow the class order {list(supported)}, found {seen}"
            )


def _refuse_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """``object_pairs_hook``: a JSON object naming the same key twice is refused, never reduced to its
    last value."""
    seen: dict[str, object] = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"duplicate key {key!r}")
        seen[key] = value
    return seen


def _load_registry[T: CanonicalRecord](path: Path, record_type: type[T]) -> Registry[T]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise RegistryRefusal(f"{path.name}: registry file could not be read") from error
    try:
        payload = json.loads(raw, object_pairs_hook=_refuse_duplicate_keys)
    except json.JSONDecodeError as error:
        raise RegistryRefusal(f"{path.name}: registry file is not valid JSON") from error
    except RecursionError as error:
        raise RegistryRefusal(f"{path.name}: registry file nesting too deep") from error
    except ValueError as error:
        raise RegistryRefusal(f"{path.name}: registry file carries a {error}") from error
    if not isinstance(payload, dict) or "registry_version" not in payload or "entries" not in payload:
        raise RegistryRefusal(f"{path.name}: registry file must carry registry_version and entries")
    extra_keys = set(payload) - REGISTRY_TOP_LEVEL_KEYS
    if extra_keys:
        raise RegistryRefusal(
            f"{path.name}: registry file carries refused top-level key(s) {sorted(extra_keys)}"
        )
    version = payload["registry_version"]
    if isinstance(version, bool) or not isinstance(version, int) or not 1 <= version <= SAFE_INTEGER_MAX:
        raise RegistryRefusal(
            f"{path.name}: registry_version must be an integer from 1 up to the safe-integer maximum"
        )
    if not isinstance(payload["entries"], list):
        raise RegistryRefusal(f"{path.name}: entries must be a list")

    validator = RegistryValidator()
    entries: list[T] = []
    for raw_entry in payload["entries"]:
        # JSON mode, not Python mode: a real JSON array is accepted where a record declares a tuple,
        # matching every other import boundary in this codebase (see ADR-001).
        try:
            entry = record_type.model_validate_json(json.dumps(raw_entry))
        except (ValidationError, TypeError, ValueError, KeyError) as error:
            entry_id = raw_entry.get("id", "<unknown>") if isinstance(raw_entry, dict) else "<unknown>"
            raise RegistryRefusal(
                f"{path.name}: entry {entry_id!r} could not be constructed: {error}"
            ) from error
        validator.validate(entry)
        entries.append(entry)
    return Registry(registry_version=payload["registry_version"], entries=tuple(entries))


def _refuse_lens_cross_references(registries: Registries) -> None:
    """Refuse a ``LensRecord`` naming a primitive set, operator set, topology or metric that no other
    registry actually carries: a lens's references are checked for their shape at construction time
    (``interfaces.py``), and for their existence here, once every registry has loaded."""
    primitive_sets = {entry.primitive_set for entry in registries.primitives}
    operator_sets = {entry.operator_set for entry in registries.operators}
    topology_ids = {entry.id for entry in registries.topologies}
    metric_ids = {entry.id for entry in registries.metrics}
    for lens in registries.lenses:
        for reference in lens.primitive_sets:
            if reference not in primitive_sets:
                raise RegistryRefusal(f"{lens.id}: primitive_sets reference {reference!r} does not exist")
        for reference in lens.operator_sets:
            if reference not in operator_sets:
                raise RegistryRefusal(f"{lens.id}: operator_sets reference {reference!r} does not exist")
        for reference in lens.topologies:
            if reference not in topology_ids:
                raise RegistryRefusal(f"{lens.id}: topologies reference {reference!r} does not exist")
        for reference in lens.metrics:
            if reference not in metric_ids:
                raise RegistryRefusal(f"{lens.id}: metrics reference {reference!r} does not exist")


def load_registries(root: Path) -> Registries:
    mathesis_dir = Path(root) / "fixtures" / "mathesis"
    registries = Registries(
        primitives=_load_registry(mathesis_dir / REGISTRY_FILE_NAMES["primitives"], PrimitiveRecord),
        operators=_load_registry(mathesis_dir / REGISTRY_FILE_NAMES["operators"], OperatorRecord),
        topologies=_load_registry(mathesis_dir / REGISTRY_FILE_NAMES["topologies"], TopologyRecord),
        lenses=_load_registry(mathesis_dir / REGISTRY_FILE_NAMES["lenses"], LensRecord),
        metrics=_load_registry(mathesis_dir / REGISTRY_FILE_NAMES["metrics"], MetricRecord),
    )
    _refuse_lens_cross_references(registries)
    return registries


def report(registries: Registries) -> RegistryReport:
    counts = {
        "primitives": len(registries.primitives),
        "operators": len(registries.operators),
        "topologies": len(registries.topologies),
        "lenses": len(registries.lenses),
        "metrics": len(registries.metrics),
    }
    pending_ids: list[str] = []
    pending_passages = 0
    for registry in (
        registries.primitives,
        registries.operators,
        registries.topologies,
        registries.lenses,
        registries.metrics,
    ):
        for entry in registry.entries:
            pending_in_entry = sum(1 for passage in entry.source_passages if passage.pending_citation)
            pending_passages += pending_in_entry
            if pending_in_entry:
                pending_ids.append(entry.id)
    return RegistryReport(
        counts=counts,
        entries_pending_citation=len(pending_ids),
        passages_pending_citation=pending_passages,
        pending_citation_ids=tuple(pending_ids),
    )
