"""Every mathesis interface validates, keeps a closed key set, and refuses out-of-vocabulary values.

``LITERAL_FIELDS`` maps every Literal-typed field of every record in ``holomind.mathesis.interfaces``
to the vocabulary constant its members must equal, and ``EXPECTED_STRING_FIELDS`` maps every field
carrying a string anywhere in its type to the pinned pattern (or declared free text) it must carry;
both are checked in both directions against reflection so a field silently widened away from its
vocabulary or pattern fails a test here, not silently drops out of coverage.
"""

from __future__ import annotations

import dataclasses
import json
import types
import typing

import pytest
from pydantic import BaseModel, StringConstraints, TypeAdapter, ValidationError

from holomind.domain.identity import SAFE_INTEGER_MAX
from holomind.domain.vocabularies import (
    EPISTEMIC_AXIS_VALUE,
    EPISTEMIC_MODE,
    GRAPH_RELATION_FAMILY,
    IDENTIFIER_PATTERN,
)
from holomind.mathesis.interfaces import (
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
from holomind.mathesis.registry import Registries, Registry, RegistryReport
from holomind.mathesis.topologies import TOPOLOGY_CLASSES
from holomind.mathesis.topologies.base import TopologyParameters
from holomind.mathesis.vocabularies import (
    NODE_ROLE,
    OPERATIONAL_USE,
    ROW_RULE,
    TOPOLOGY_KIND,
    VALIDATION_STATUS,
)

CONFIDENCE = TypedConfidence(historical="MEDIUM", computational="HIGH")
RESOLVED_PASSAGE = SourcePassage(
    work="Synthetic work",
    part="part I",
    edition_family="Synthetic edition",
    citation_id="hm.citation.synthetic-01",
)
PENDING_PASSAGE = SourcePassage(
    work="Synthetic work", part="part I", edition_family="Synthetic edition", pending_citation=True
)


def _statements(kind: str) -> tuple[InvariantStatement, ...]:
    """Every supported check of ``kind`` as its canonical statement, in class order."""
    return tuple(
        InvariantStatement(check=check, statement=statement)
        for check, statement in TOPOLOGY_CLASSES[kind].SUPPORTED_CHECKS.items()
    )


def _primitive(**overrides: object) -> PrimitiveRecord:
    fields = {
        "id": "hm.primitive.synthetic.set.member",
        "primitive_set": "synthetic.set",
        "symbol": "S",
        "meaning": "A synthetic primitive meaning.",
        "source_passages": (PENDING_PASSAGE,),
        "historical_rule": "A synthetic historical rule.",
        "software_mapping": "A synthetic software mapping.",
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "version": 1,
        "golden_tests": ("test_golden_synthetic_witness",),
        "validation_status": "declared",
    }
    fields.update(overrides)
    return PrimitiveRecord(**fields)


def _operator(**overrides: object) -> OperatorRecord:
    fields = {
        "id": "hm.operator.synthetic.set.member",
        "operator_set": "synthetic.set",
        "arity": 2,
        "historical_operator": "a synthetic historical operator",
        "normalized_operator": "binds",
        "applies_to": ("synthetic.set",),
        "rule": "A synthetic rule.",
        "mapping": "A synthetic mapping.",
        "source_passages": (PENDING_PASSAGE,),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "version": 1,
        "golden_tests": ("test_golden_synthetic_witness",),
        "validation_status": "declared",
    }
    fields.update(overrides)
    return OperatorRecord(**fields)


def _topology(**overrides: object) -> TopologyRecord:
    fields = {
        "id": "hm.topology.synthetic-member",
        "topology_kind": "symbolic_memory",
        "version": 1,
        "invariants": _statements("symbolic_memory"),
        "layout_contract": "Layout is not part of this topology.",
        "operational_use": "active",
        "parameters": {"loci": (("a1", "alpha"), ("a2", "beta"))},
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "golden_tests": ("test_golden_synthetic_witness",),
        "validation_status": "declared",
    }
    fields.update(overrides)
    return TopologyRecord(**fields)


def _lens(**overrides: object) -> LensRecord:
    fields = {
        "id": "hm.lens.synthetic-member",
        "name": "Synthetic lens",
        "version": 1,
        "primitive_sets": ("synthetic.set",),
        "operator_sets": ("synthetic.set",),
        "topologies": ("hm.topology.synthetic-member",),
        "metrics": ("hm.metric.synthetic-member",),
        "source_passages": (PENDING_PASSAGE,),
        "golden_tests": ("test_golden_synthetic_witness",),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "validation_status": "declared",
        "epistemic_mode": "COMPARATIVE",
        "interpretation_boundary": "A synthetic interpretation boundary.",
    }
    fields.update(overrides)
    return LensRecord(**fields)


def _metric(**overrides: object) -> MetricRecord:
    fields = {
        "id": "hm.metric.synthetic-member",
        "computes": "A synthetic computation.",
        "inputs": ("hm.topology.synthetic-member",),
        "deterministic": True,
        "version": 1,
        "source_passages": (PENDING_PASSAGE,),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "golden_tests": ("test_golden_synthetic_witness",),
        "validation_status": "declared",
    }
    fields.update(overrides)
    return MetricRecord(**fields)


INSTANCES = {
    "TypedConfidence": CONFIDENCE,
    "SourcePassage": RESOLVED_PASSAGE,
    "InvariantStatement": _statements("symbolic_memory")[0],
    "PrimitiveRecord": _primitive(),
    "OperatorRecord": _operator(),
    "TopologyRecord": _topology(),
    "LensRecord": _lens(),
    "MetricRecord": _metric(),
}


def test_every_interface_record_validates_a_minimal_instance():
    for name, instance in INSTANCES.items():
        assert instance.model_dump(), name


def test_every_interface_record_is_frozen_strict_and_closed():
    for name, instance in INSTANCES.items():
        assert issubclass(type(instance), MathesisRecord), name
        assert type(instance).model_config.get("frozen") is True, name
        assert type(instance).model_config.get("strict") is True, name
        field_name = next(iter(type(instance).model_fields))
        with pytest.raises(ValidationError):
            setattr(instance, field_name, getattr(instance, field_name))


def test_every_interface_record_refuses_an_unknown_key():
    for instance in INSTANCES.values():
        payload = json.loads(instance.model_dump_json())
        payload["not_a_declared_field"] = "value"
        with pytest.raises(ValidationError):
            type(instance).model_validate_json(json.dumps(payload))


# --- SourcePassage exactly-one-citation-state rule ----------------------------------------------


def test_source_passage_accepts_a_resolved_citation():
    passage = SourcePassage(
        work="Work", part="part I", edition_family="Edition", citation_id="hm.citation.synthetic-01"
    )
    assert passage.pending_citation is False


def test_source_passage_accepts_a_pending_citation():
    passage = SourcePassage(work="Work", part="part I", edition_family="Edition", pending_citation=True)
    assert passage.citation_id is None


def test_source_passage_refuses_both_citation_id_and_pending_citation():
    with pytest.raises(ValidationError):
        SourcePassage(
            work="Work",
            part="part I",
            edition_family="Edition",
            citation_id="hm.citation.synthetic-01",
            pending_citation=True,
        )


def test_source_passage_refuses_neither_citation_id_nor_pending_citation():
    with pytest.raises(ValidationError):
        SourcePassage(work="Work", part="part I", edition_family="Edition")


# --- Literal-field reflection --------------------------------------------------------------------

_UNION_ORIGINS = (typing.Union, types.UnionType)


def _literal_args(annotation: object) -> tuple[object, ...] | None:
    origin = typing.get_origin(annotation)
    if origin is typing.Literal:
        return typing.get_args(annotation)
    if origin in _UNION_ORIGINS:
        for arg in typing.get_args(annotation):
            if typing.get_origin(arg) is typing.Literal:
                return typing.get_args(arg)
    return None


def _literal_fields(cls: type) -> dict[str, tuple[object, ...]]:
    hints = typing.get_type_hints(cls, include_extras=False)
    fields = {}
    for field_name in cls.model_fields:
        members = _literal_args(hints.get(field_name))
        if members is not None:
            fields[field_name] = members
    return fields


LITERAL_FIELDS: dict[tuple[str, str], tuple[str, ...]] = {
    ("TypedConfidence", "historical"): EPISTEMIC_AXIS_VALUE,
    ("TypedConfidence", "computational"): EPISTEMIC_AXIS_VALUE,
    ("PrimitiveRecord", "validation_status"): VALIDATION_STATUS,
    ("OperatorRecord", "normalized_operator"): GRAPH_RELATION_FAMILY,
    ("OperatorRecord", "validation_status"): VALIDATION_STATUS,
    ("TopologyRecord", "topology_kind"): TOPOLOGY_KIND,
    ("TopologyRecord", "operational_use"): OPERATIONAL_USE,
    ("TopologyRecord", "validation_status"): VALIDATION_STATUS,
    ("LensRecord", "validation_status"): VALIDATION_STATUS,
    ("LensRecord", "epistemic_mode"): EPISTEMIC_MODE,
    ("MetricRecord", "validation_status"): VALIDATION_STATUS,
}

_CLASSES_BY_NAME = {
    "TypedConfidence": TypedConfidence,
    "SourcePassage": SourcePassage,
    "InvariantStatement": InvariantStatement,
    "PrimitiveRecord": PrimitiveRecord,
    "OperatorRecord": OperatorRecord,
    "TopologyRecord": TopologyRecord,
    "LensRecord": LensRecord,
    "MetricRecord": MetricRecord,
}


def test_expected_literal_fields_have_exact_vocabulary_members():
    for (cls_name, field_name), members in LITERAL_FIELDS.items():
        reflected = _literal_fields(_CLASSES_BY_NAME[cls_name]).get(field_name)
        assert reflected is not None, f"{cls_name}.{field_name} is not Literal-typed"
        assert tuple(reflected) == tuple(members), (cls_name, field_name)


def test_reflected_literal_fields_match_the_expected_manifest():
    reflected = {
        (cls_name, field_name)
        for cls_name, cls in _CLASSES_BY_NAME.items()
        for field_name in _literal_fields(cls)
    }
    assert reflected == set(LITERAL_FIELDS)


def test_expected_literal_fields_refuse_out_of_vocabulary_case_and_padded_members():
    exercised: list[tuple[str, str]] = []
    for (cls_name, field_name), members in LITERAL_FIELDS.items():
        reference = members[0]
        candidates = ["NOT_A_MEMBER"]
        if reference.lower() != reference and reference.lower() not in members:
            candidates.append(reference.lower())
        if reference.upper() != reference and reference.upper() not in members:
            candidates.append(reference.upper())
        candidates.append(f" {reference} ")
        instance = INSTANCES[cls_name]
        base = json.loads(instance.model_dump_json())
        for value in candidates:
            mutated = dict(base)
            mutated[field_name] = value
            with pytest.raises(ValidationError):
                _CLASSES_BY_NAME[cls_name].model_validate_json(json.dumps(mutated))
        exercised.append((cls_name, field_name))
    assert exercised == list(LITERAL_FIELDS)


def test_typed_confidence_axes_are_independent_and_not_a_single_scalar():
    axes = typing.get_type_hints(TypedConfidence)
    assert set(axes) == {"historical", "computational"}
    confidence = TypedConfidence(historical="LOW", computational="HIGH")
    assert confidence.historical != confidence.computational


# --- id-shape validators --------------------------------------------------------------------------


def test_primitive_record_refuses_an_id_not_matching_its_primitive_set():
    with pytest.raises(ValidationError):
        _primitive(id="hm.primitive.other.set.member")


def test_operator_record_refuses_an_id_not_matching_its_operator_set():
    with pytest.raises(ValidationError):
        _operator(id="hm.operator.other.set.member")


def test_topology_record_refuses_an_id_outside_the_hm_topology_prefix():
    with pytest.raises(ValidationError):
        _topology(id="hm.primitive.synthetic-member")


def test_topology_record_refuses_an_id_with_more_than_one_slug_segment():
    with pytest.raises(ValidationError):
        _topology(id="hm.topology.synthetic.member")


def test_primitive_record_refuses_an_id_with_the_wrong_kind_prefix():
    with pytest.raises(ValidationError):
        _primitive(id="hm.operator.synthetic.set.member")


def test_operator_record_refuses_an_id_with_the_wrong_kind_prefix():
    with pytest.raises(ValidationError):
        _operator(id="hm.primitive.synthetic.set.member")


def test_lens_record_refuses_an_id_with_the_wrong_kind_prefix():
    with pytest.raises(ValidationError):
        _lens(id="hm.metric.synthetic-member")


def test_metric_record_refuses_an_id_with_the_wrong_kind_prefix():
    with pytest.raises(ValidationError):
        _metric(id="hm.lens.synthetic-member")


def test_topology_record_refuses_symbolic_compression_not_marked_deferred():
    with pytest.raises(ValidationError, match="symbolic_compression must be declared deferred"):
        _topology(topology_kind="symbolic_compression", operational_use="active", parameters={})


def test_topology_record_refuses_deferred_for_any_kind_other_than_symbolic_compression():
    with pytest.raises(ValidationError, match="admitted only for topology_kind='symbolic_compression'"):
        _topology(
            topology_kind="rotating_wheel",
            operational_use="deferred",
            invariants=(InvariantStatement(statement="declared but not yet operational"),),
            parameters={"rings": (("a", "b"),)},
        )


def test_topology_record_accepts_deferred_symbolic_compression():
    entry = _topology(
        topology_kind="symbolic_compression",
        operational_use="deferred",
        invariants=(InvariantStatement(statement="declared but not yet operational"),),
        parameters={},
    )
    assert entry.checks == ()


def test_topology_record_checks_are_derived_from_the_invariants_in_statement_order():
    entry = _topology()
    assert entry.checks == ("non_empty_loci", "unique_addresses")


def test_topology_record_refuses_a_declared_checks_key():
    payload = json.loads(_topology().model_dump_json())
    payload["checks"] = ["non_empty_loci", "unique_addresses"]
    with pytest.raises(ValidationError):
        TopologyRecord.model_validate_json(json.dumps(payload))


def test_topology_record_refuses_an_empty_invariants_tuple():
    with pytest.raises(ValidationError):
        _topology(invariants=())


def test_invariant_statement_refuses_an_empty_statement():
    with pytest.raises(ValidationError):
        InvariantStatement(check="non_empty_loci", statement="")


def test_invariant_statement_refuses_an_explicit_null_statement():
    with pytest.raises(ValidationError):
        InvariantStatement.model_validate_json(json.dumps({"check": "non_empty_loci", "statement": None}))


def test_topology_record_historical_rule_is_optional_and_refuses_an_empty_string():
    assert _topology().historical_rule is None
    assert _topology(historical_rule="How the source describes the figure.").historical_rule
    with pytest.raises(ValidationError):
        _topology(historical_rule="")


def test_metric_record_refuses_deterministic_false():
    with pytest.raises(ValidationError):
        _metric(deterministic=False)


def test_lens_record_refuses_an_empty_interpretation_boundary():
    with pytest.raises(ValidationError):
        _lens(interpretation_boundary="")


# --- Requiredness manifest, covering interfaces.py and registry.py alike -------------------------
#
# ``Registry``, ``Registries`` and ``RegistryReport`` are plain frozen dataclasses, not validated
# ``CanonicalRecord`` models: they carry no runtime type or pattern checking, so their own
# "requiredness" is exactly whichever fields the dataclass constructor demands (no default), and
# dropping one is refused as a ``TypeError`` from the generated ``__init__``, not a ``ValidationError``.

_PRIMITIVE_REGISTRY = Registry(registry_version=1, entries=(_primitive(),))
_OPERATOR_REGISTRY = Registry(registry_version=1, entries=(_operator(),))
_TOPOLOGY_REGISTRY = Registry(registry_version=1, entries=(_topology(),))
_LENS_REGISTRY = Registry(registry_version=1, entries=(_lens(),))
_METRIC_REGISTRY = Registry(registry_version=1, entries=(_metric(),))

_ALL_RECORD_CLASSES_BY_NAME: dict[str, type] = {
    **_CLASSES_BY_NAME,
    "Registry": Registry,
    "Registries": Registries,
    "RegistryReport": RegistryReport,
}

_DATACLASS_KWARGS: dict[str, dict[str, object]] = {
    "Registry": {"registry_version": 1, "entries": (_primitive(),)},
    "Registries": {
        "primitives": _PRIMITIVE_REGISTRY,
        "operators": _OPERATOR_REGISTRY,
        "topologies": _TOPOLOGY_REGISTRY,
        "lenses": _LENS_REGISTRY,
        "metrics": _METRIC_REGISTRY,
    },
    "RegistryReport": {
        "counts": {"primitives": 1},
        "entries_pending_citation": 0,
        "passages_pending_citation": 0,
        "pending_citation_ids": (),
    },
}

EXPECTED_REQUIRED_FIELDS: dict[str, frozenset[str]] = {
    "TypedConfidence": frozenset({"historical", "computational"}),
    "SourcePassage": frozenset({"work", "part", "edition_family"}),
    "InvariantStatement": frozenset({"statement"}),
    "PrimitiveRecord": frozenset(
        {
            "id",
            "primitive_set",
            "symbol",
            "meaning",
            "historical_rule",
            "software_mapping",
            "confidence",
            "reviewed_by",
            "version",
            "validation_status",
        }
    ),
    "OperatorRecord": frozenset(
        {
            "id",
            "operator_set",
            "arity",
            "historical_operator",
            "normalized_operator",
            "rule",
            "mapping",
            "confidence",
            "reviewed_by",
            "version",
            "validation_status",
        }
    ),
    "TopologyRecord": frozenset(
        {
            "id",
            "topology_kind",
            "version",
            "invariants",
            "layout_contract",
            "operational_use",
            "confidence",
            "reviewed_by",
            "validation_status",
        }
    ),
    "LensRecord": frozenset(
        {
            "id",
            "name",
            "version",
            "confidence",
            "reviewed_by",
            "validation_status",
            "epistemic_mode",
            "interpretation_boundary",
        }
    ),
    "MetricRecord": frozenset(
        {"id", "computes", "deterministic", "version", "confidence", "reviewed_by", "validation_status"}
    ),
    "Registry": frozenset({"registry_version", "entries"}),
    "Registries": frozenset({"primitives", "operators", "topologies", "lenses", "metrics"}),
    "RegistryReport": frozenset(
        {"counts", "entries_pending_citation", "passages_pending_citation", "pending_citation_ids"}
    ),
}


def _required_fields(cls: type) -> frozenset[str]:
    if dataclasses.is_dataclass(cls):
        return frozenset(
            field.name
            for field in dataclasses.fields(cls)
            if field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING
        )
    return frozenset(name for name, info in cls.model_fields.items() if info.is_required())


def test_reflected_required_fields_match_the_expected_required_manifest():
    """Completeness in both directions: a field silently made optional, or a new required field the
    manifest never learned about, fails this test."""
    reflected = {name: _required_fields(cls) for name, cls in _ALL_RECORD_CLASSES_BY_NAME.items()}
    assert reflected == EXPECTED_REQUIRED_FIELDS


def test_expected_required_fields_are_refused_when_absent():
    """Every manifested required field: a pydantic record refuses the JSON payload with that key
    removed; a plain dataclass refuses the constructor call with that keyword omitted."""
    exercised: list[tuple[str, str]] = []
    for cls_name, field_names in EXPECTED_REQUIRED_FIELDS.items():
        cls = _ALL_RECORD_CLASSES_BY_NAME[cls_name]
        if dataclasses.is_dataclass(cls):
            for field_name in field_names:
                kwargs = {
                    name: value for name, value in _DATACLASS_KWARGS[cls_name].items() if name != field_name
                }
                with pytest.raises(TypeError):
                    cls(**kwargs)
                exercised.append((cls_name, field_name))
            continue
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        for field_name in field_names:
            mutated = dict(base)
            del mutated[field_name]
            with pytest.raises(ValidationError):
                cls.model_validate_json(json.dumps(mutated))
            exercised.append((cls_name, field_name))
    expected_exercised = {
        (cls_name, field_name)
        for cls_name, field_names in EXPECTED_REQUIRED_FIELDS.items()
        for field_name in field_names
    }
    assert set(exercised) == expected_exercised


# --- String-field manifest: every field carrying a string anywhere in its type, both ways ----------
#
# A shape is a small closed grammar over how a string may appear in an interface field:
#   "CanonicalId" | "SetSlug" | "TestName" | "ParameterName"   a string carrying exactly that pattern;
#   "text"                                  free text (``min_length=1``), declared by name below;
#   ("alias", name)                         a named type alias pinned on its own below (the strings of
#                                           ``ParameterValue`` carry the identifier pattern; the whole
#                                           is typed by every topology's own ``Parameters`` model);
#   ("seq", inner) / ("optional", inner) / ("dict", key, value)   the containers around a string; a
#                                           dict key is described like any other string, never exempt.
# Reflection over every interface class must describe every string-carrying field as exactly one of
# these, so a bare ``str`` with neither a pinned pattern nor a minimum length has no description and
# fails here, and a field widened from a pattern to free text no longer matches its row.

_SET_SLUG_PATTERN = next(
    metadatum.pattern for metadatum in SetSlug.__metadata__ if isinstance(metadatum, StringConstraints)
)
_TEST_NAME_PATTERN = next(
    metadatum.pattern for metadatum in TestName.__metadata__ if isinstance(metadatum, StringConstraints)
)
_PARAMETER_NAME_PATTERN = next(
    metadatum.pattern for metadatum in ParameterName.__metadata__ if isinstance(metadatum, StringConstraints)
)
_PATTERN_NAMES: dict[str, str] = {
    IDENTIFIER_PATTERN: "CanonicalId",
    _SET_SLUG_PATTERN: "SetSlug",
    _TEST_NAME_PATTERN: "TestName",
    _PARAMETER_NAME_PATTERN: "ParameterName",
}
_STRING_LEAVES = frozenset({*_PATTERN_NAMES.values(), "text", "str"})


def _constraints_of(metadata: tuple[object, ...]) -> dict[str, object]:
    """Flatten the ``Annotated`` metadata pydantic attaches (a ``FieldInfo`` wrapping ``Ge``/``Le``/
    ``MinLen`` objects, or a bare ``StringConstraints``) into one constraint dict."""
    found: dict[str, object] = {}
    for metadatum in metadata:
        inner = getattr(metadatum, "metadata", None)
        if inner is not None:
            found.update(_constraints_of(tuple(inner)))
        for key in ("ge", "le", "min_length", "pattern"):
            value = getattr(metadatum, key, None)
            if value is not None:
                found[key] = value
    return found


def _string_shape(annotation: object, constraints: dict[str, object] | None = None) -> object:
    constraints = dict(constraints or {})
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        inner, *metadata = typing.get_args(annotation)
        constraints.update(_constraints_of(tuple(metadata)))
        return _string_shape(inner, constraints)
    if isinstance(annotation, typing.TypeAliasType):
        return ("alias", annotation.__name__)
    if origin in _UNION_ORIGINS:
        members = [arg for arg in typing.get_args(annotation) if arg is not type(None)]
        assert len(members) == 1 and len(typing.get_args(annotation)) == 2, annotation
        return ("optional", _string_shape(members[0], constraints))
    if origin is tuple:
        args = typing.get_args(annotation)
        assert len(args) == 2 and args[1] is Ellipsis, annotation
        return ("seq", _string_shape(args[0]))
    if origin is dict:
        key, value = typing.get_args(annotation)
        return ("dict", _string_shape(key), _string_shape(value))
    if origin is typing.Literal:
        return "literal"
    if annotation is str:
        pattern = constraints.get("pattern")
        if pattern is not None:
            assert pattern in _PATTERN_NAMES, f"unpinned pattern {pattern!r}"
            return _PATTERN_NAMES[pattern]
        if int(constraints.get("min_length", 0)) >= 1:
            return "text"
        return "str"
    if annotation is int or annotation is bool:
        return "scalar"
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return ("model", annotation.__name__)
    raise AssertionError(f"undescribable interface annotation {annotation!r}")


def _carries_a_string(shape: object) -> bool:
    if isinstance(shape, str):
        return shape in _STRING_LEAVES
    if shape[0] == "alias":
        return True
    return any(_carries_a_string(inner) for inner in shape[1:])


def _reflected_string_fields() -> dict[tuple[str, str], object]:
    reflected = {}
    for cls_name, cls in _CLASSES_BY_NAME.items():
        for field_name, field_info in cls.model_fields.items():
            shape = _string_shape(field_info.rebuild_annotation())
            if _carries_a_string(shape):
                reflected[(cls_name, field_name)] = shape
    return reflected


EXPECTED_STRING_FIELDS: dict[tuple[str, str], object] = {
    ("SourcePassage", "work"): "text",
    ("SourcePassage", "part"): "text",
    ("SourcePassage", "edition_family"): "text",
    ("SourcePassage", "citation_id"): ("optional", "CanonicalId"),
    ("InvariantStatement", "check"): ("optional", "CanonicalId"),
    ("InvariantStatement", "statement"): "text",
    ("PrimitiveRecord", "id"): "CanonicalId",
    ("PrimitiveRecord", "primitive_set"): "SetSlug",
    ("PrimitiveRecord", "symbol"): "text",
    ("PrimitiveRecord", "meaning"): "text",
    ("PrimitiveRecord", "historical_rule"): "text",
    ("PrimitiveRecord", "software_mapping"): "text",
    ("PrimitiveRecord", "reviewed_by"): "CanonicalId",
    ("PrimitiveRecord", "golden_tests"): ("seq", "TestName"),
    ("OperatorRecord", "id"): "CanonicalId",
    ("OperatorRecord", "operator_set"): "SetSlug",
    ("OperatorRecord", "historical_operator"): "text",
    ("OperatorRecord", "applies_to"): ("seq", "SetSlug"),
    ("OperatorRecord", "rule"): "text",
    ("OperatorRecord", "mapping"): "text",
    ("OperatorRecord", "limits"): ("dict", "ParameterName", "scalar"),
    ("OperatorRecord", "reviewed_by"): "CanonicalId",
    ("OperatorRecord", "golden_tests"): ("seq", "TestName"),
    ("TopologyRecord", "id"): "CanonicalId",
    ("TopologyRecord", "layout_contract"): "text",
    ("TopologyRecord", "historical_rule"): ("optional", "text"),
    ("TopologyRecord", "parameters"): ("dict", "ParameterName", ("alias", "ParameterValue")),
    ("TopologyRecord", "reviewed_by"): "CanonicalId",
    ("TopologyRecord", "golden_tests"): ("seq", "TestName"),
    ("LensRecord", "id"): "CanonicalId",
    ("LensRecord", "name"): "text",
    ("LensRecord", "primitive_sets"): ("seq", "SetSlug"),
    ("LensRecord", "operator_sets"): ("seq", "SetSlug"),
    ("LensRecord", "topologies"): ("seq", "CanonicalId"),
    ("LensRecord", "metrics"): ("seq", "CanonicalId"),
    ("LensRecord", "reviewed_by"): "CanonicalId",
    ("LensRecord", "golden_tests"): ("seq", "TestName"),
    ("LensRecord", "interpretation_boundary"): "text",
    ("MetricRecord", "id"): "CanonicalId",
    ("MetricRecord", "computes"): "text",
    ("MetricRecord", "inputs"): ("seq", "CanonicalId"),
    ("MetricRecord", "reviewed_by"): "CanonicalId",
    ("MetricRecord", "golden_tests"): ("seq", "TestName"),
}

# The only field names admitted as free text: a row whose shape is ``"text"`` must be named here.
FREE_TEXT_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "work",
        "part",
        "edition_family",
        "statement",
        "symbol",
        "meaning",
        "historical_rule",
        "software_mapping",
        "historical_operator",
        "rule",
        "mapping",
        "layout_contract",
        "name",
        "interpretation_boundary",
        "computes",
    }
)

# Rows carrying the pinned identifier pattern and no further kind rule: that pattern forbids
# whitespace only, so a path-shaped value is admitted by these rows and by no other string row.
ROWS_ADMITTING_A_PATH_SHAPED_VALUE: frozenset[tuple[str, str]] = frozenset(
    {
        ("SourcePassage", "citation_id"),
        ("InvariantStatement", "check"),
        ("PrimitiveRecord", "reviewed_by"),
        ("OperatorRecord", "reviewed_by"),
        ("TopologyRecord", "reviewed_by"),
        ("LensRecord", "reviewed_by"),
        ("MetricRecord", "reviewed_by"),
    }
)


def _leaf(shape: object) -> object:
    """The innermost shape of a row: through ``seq`` and ``optional``, never into a dict."""
    while isinstance(shape, tuple) and shape[0] in ("seq", "optional"):
        shape = shape[1]
    return shape


def _substitute(shape: object, value: object) -> object:
    """``value`` placed where the row's string goes: inside a one-element list for a ``seq`` row."""
    if isinstance(shape, tuple) and shape[0] == "seq":
        return [value]
    if isinstance(shape, tuple) and shape[0] == "optional":
        return _substitute(shape[1], value)
    return value


# What an explicit null must be accompanied by to isolate the null itself: a passage without a
# citation id must say so through ``pending_citation`` (exactly one of the two, never neither).
_NULL_COMPANIONS: dict[tuple[str, str], dict[str, object]] = {
    ("SourcePassage", "citation_id"): {"pending_citation": True},
}


def _validate_with(row: tuple[str, str], value: object):
    cls_name, field_name = row
    base = json.loads(INSTANCES[cls_name].model_dump_json())
    companions = _NULL_COMPANIONS.get(row, {}) if value is None else {}
    mutated = {**base, **companions, field_name: _substitute(EXPECTED_STRING_FIELDS[row], value)}
    return _CLASSES_BY_NAME[cls_name].model_validate_json(json.dumps(mutated))


_PATTERN_ROWS = sorted(
    row for row, shape in EXPECTED_STRING_FIELDS.items() if _leaf(shape) in _PATTERN_NAMES.values()
)
_TEXT_ROWS = sorted(row for row, shape in EXPECTED_STRING_FIELDS.items() if _leaf(shape) == "text")
_DICT_ROWS = sorted(
    row for row, shape in EXPECTED_STRING_FIELDS.items() if isinstance(shape, tuple) and shape[0] == "dict"
)
_PATH_SHAPED_VALUES = (
    chr(47) + "tmp" + chr(47) + "x",
    chr(126) + chr(47) + "x",
    "file:" + chr(47) + chr(47) + "x",
)


def test_reflected_string_fields_match_the_expected_manifest():
    """Completeness in both directions: a field missing from the manifest, a manifest row without a
    field, or a field whose pattern, optionality or nesting differs from its row fails this test."""
    assert _reflected_string_fields() == EXPECTED_STRING_FIELDS


def test_no_string_row_is_a_bare_str_and_every_text_row_is_named_free_text():
    """Every row is a pattern row, a text row named as free text, or a dict row whose key is a pattern
    (or free text named here, of which there is none): no row and no dict key is exempt."""
    for (cls_name, field_name), shape in EXPECTED_STRING_FIELDS.items():
        leaf = _leaf(shape)
        assert leaf != "str", (cls_name, field_name)
        if leaf == "text":
            assert field_name in FREE_TEXT_FIELD_NAMES, (cls_name, field_name)
        else:
            assert field_name not in FREE_TEXT_FIELD_NAMES, (cls_name, field_name)
        if isinstance(shape, tuple) and shape[0] == "dict":
            assert shape[1] in _PATTERN_NAMES.values(), (cls_name, field_name)
    assert _PATTERN_ROWS and _TEXT_ROWS and _DICT_ROWS
    assert set(_PATTERN_ROWS) | set(_TEXT_ROWS) | set(_DICT_ROWS) == set(EXPECTED_STRING_FIELDS)


def test_every_pattern_row_witness_carries_a_member_to_mutate():
    """The negatives below mutate the witness value of each row: a sequence row must carry at least
    one member and a direct row a non-empty string, or a probe would test nothing."""
    for row in _PATTERN_ROWS:
        cls_name, field_name = row
        value = json.loads(INSTANCES[cls_name].model_dump_json())[field_name]
        shape = EXPECTED_STRING_FIELDS[row]
        if isinstance(shape, tuple) and shape[0] == "seq":
            assert isinstance(value, list) and value, row
        else:
            assert isinstance(value, str) and value, row


@pytest.mark.parametrize("row", _PATTERN_ROWS)
@pytest.mark.parametrize("probe", ["zero_width_no_break_space", "empty", "space"])
def test_every_pattern_row_refuses_a_malformed_value(row: tuple[str, str], probe: str):
    cls_name, field_name = row
    base = json.loads(INSTANCES[cls_name].model_dump_json())
    shape = EXPECTED_STRING_FIELDS[row]
    current = base[field_name]
    reference = current[0] if isinstance(shape, tuple) and shape[0] == "seq" else current
    value = {"zero_width_no_break_space": reference + chr(0xFEFF), "empty": "", "space": " "}[probe]
    with pytest.raises(ValidationError):
        _validate_with(row, value)


@pytest.mark.parametrize("row", _PATTERN_ROWS)
@pytest.mark.parametrize("value", _PATH_SHAPED_VALUES)
def test_every_pattern_row_refuses_a_path_shaped_value_unless_declared_otherwise(
    row: tuple[str, str], value: str
):
    if row in ROWS_ADMITTING_A_PATH_SHAPED_VALUE:
        assert getattr(_validate_with(row, value), row[1]) == value
        return
    with pytest.raises(ValidationError):
        _validate_with(row, value)


@pytest.mark.parametrize("row", _PATTERN_ROWS)
def test_every_pattern_row_refuses_an_explicit_null_unless_optional(row: tuple[str, str]):
    shape = EXPECTED_STRING_FIELDS[row]
    if isinstance(shape, tuple) and shape[0] == "optional":
        assert getattr(_validate_with(row, None), row[1]) is None
        return
    with pytest.raises(ValidationError):
        _validate_with(row, None)


@pytest.mark.parametrize("row", _TEXT_ROWS)
def test_every_text_row_refuses_an_empty_string(row: tuple[str, str]):
    with pytest.raises(ValidationError):
        _validate_with(row, "")


@pytest.mark.parametrize("row", _TEXT_ROWS)
def test_every_text_row_refuses_an_explicit_null_unless_optional(row: tuple[str, str]):
    shape = EXPECTED_STRING_FIELDS[row]
    if isinstance(shape, tuple) and shape[0] == "optional":
        assert getattr(_validate_with(row, None), row[1]) is None
        return
    with pytest.raises(ValidationError):
        _validate_with(row, None)


_SET_SLUG_ROWS = sorted(row for row, shape in EXPECTED_STRING_FIELDS.items() if _leaf(shape) == "SetSlug")
_TEST_NAME_ROWS = sorted(row for row, shape in EXPECTED_STRING_FIELDS.items() if _leaf(shape) == "TestName")


def test_set_slug_and_test_name_rows_are_exactly_the_manifested_ones():
    assert _SET_SLUG_ROWS == [
        ("LensRecord", "operator_sets"),
        ("LensRecord", "primitive_sets"),
        ("OperatorRecord", "applies_to"),
        ("OperatorRecord", "operator_set"),
        ("PrimitiveRecord", "primitive_set"),
    ]
    assert _TEST_NAME_ROWS == [
        ("LensRecord", "golden_tests"),
        ("MetricRecord", "golden_tests"),
        ("OperatorRecord", "golden_tests"),
        ("PrimitiveRecord", "golden_tests"),
        ("TopologyRecord", "golden_tests"),
    ]


@pytest.mark.parametrize("row", _SET_SLUG_ROWS)
@pytest.mark.parametrize("value", ["not_a_slug", "Not.A.Slug", "not a set slug", "a..b", ".a.b", "a.b."])
def test_every_set_slug_row_refuses_a_malformed_slug(row: tuple[str, str], value: str):
    with pytest.raises(ValidationError):
        _validate_with(row, value)


@pytest.mark.parametrize("row", _TEST_NAME_ROWS)
@pytest.mark.parametrize(
    "value", ["TEST_GOLDEN_X", "golden_x", "test_", "test_golden-x", "test_golden_x\n", "hm.test.x"]
)
def test_every_test_name_row_refuses_a_value_outside_the_test_name_pattern(row: tuple[str, str], value: str):
    with pytest.raises(ValidationError):
        _validate_with(row, value)


@pytest.mark.parametrize("row", _TEST_NAME_ROWS)
def test_every_test_name_row_admits_a_lowercase_underscored_test_name(row: tuple[str, str]):
    assert getattr(_validate_with(row, "test_golden_witness_01"), row[1]) == ("test_golden_witness_01",)


# --- Sequence rows: a tuple of references is a set, so a repeated member is refused by field name ---

_SEQ_ROWS = sorted(
    row for row, shape in EXPECTED_STRING_FIELDS.items() if isinstance(shape, tuple) and shape[0] == "seq"
)


def test_sequence_rows_are_exactly_the_manifested_reference_tuples():
    assert _SEQ_ROWS == [
        ("LensRecord", "golden_tests"),
        ("LensRecord", "metrics"),
        ("LensRecord", "operator_sets"),
        ("LensRecord", "primitive_sets"),
        ("LensRecord", "topologies"),
        ("MetricRecord", "golden_tests"),
        ("MetricRecord", "inputs"),
        ("OperatorRecord", "applies_to"),
        ("OperatorRecord", "golden_tests"),
        ("PrimitiveRecord", "golden_tests"),
        ("TopologyRecord", "golden_tests"),
    ]


@pytest.mark.parametrize("row", _SEQ_ROWS)
def test_every_sequence_row_refuses_a_repeated_member_by_field_name(row: tuple[str, str]):
    cls_name, field_name = row
    base = json.loads(INSTANCES[cls_name].model_dump_json())
    (member,) = base[field_name]
    with pytest.raises(ValidationError, match=f"{field_name} repeats {member!r}"):
        _CLASSES_BY_NAME[cls_name].model_validate_json(json.dumps({**base, field_name: [member, member]}))


# --- Dict-keyed rows: every key names a parameter and carries the ParameterName pattern ------------


def _validate_with_key(row: tuple[str, str], key: str):
    """The row's dict replaced by ``{key: 1}``: an integer is admitted as a limit and as a parameter
    value alike, so the key is the only thing under test."""
    cls_name, field_name = row
    base = json.loads(INSTANCES[cls_name].model_dump_json())
    return _CLASSES_BY_NAME[cls_name].model_validate_json(json.dumps({**base, field_name: {key: 1}}))


def test_dict_key_rows_are_exactly_the_manifested_ones_and_every_key_is_a_parameter_name():
    assert _DICT_ROWS == [("OperatorRecord", "limits"), ("TopologyRecord", "parameters")]
    assert [EXPECTED_STRING_FIELDS[row][1] for row in _DICT_ROWS] == ["ParameterName", "ParameterName"]


@pytest.mark.parametrize("row", _DICT_ROWS)
@pytest.mark.parametrize("key", ["letters", "a", "l3", "chamber_size", "a" * 64])
def test_every_dict_key_row_admits_a_parameter_name(row: tuple[str, str], key: str):
    assert getattr(_validate_with_key(row, key), row[1]) == {key: 1}


@pytest.mark.parametrize("row", _DICT_ROWS)
@pytest.mark.parametrize(
    "key",
    [
        "",
        " ",
        "letters ",
        chr(0xFEFF),
        "letters" + chr(0xFEFF),
        chr(47) + "tmp" + chr(47) + "letters",
        chr(126) + chr(47) + "letters",
        "file:" + chr(47) + chr(47) + "letters",
        "Letters",
        "LETTERS",
        "1letters",
        "_letters",
        "letters-x",
        "letters.x",
        "a" * 65,
        "letters" + chr(0),
    ],
)
def test_every_dict_key_row_refuses_a_key_outside_the_parameter_name_pattern(row: tuple[str, str], key: str):
    with pytest.raises(ValidationError):
        _validate_with_key(row, key)


# --- ParameterValue: the strings a topology parameter carries are identifiers ----------------------


def test_parameter_value_admits_identifiers_integers_booleans_and_nested_tuples():
    parameters = {"loci": (("a1", "alpha"),), "count": 1, "flag": True, "nested": ((("a",),),)}
    assert _topology(parameters=parameters).parameters == parameters


@pytest.mark.parametrize("value", ["", " ", "a 1", "a" + chr(0xFEFF), "a\n", "a" + chr(0x2028)], ids=repr)
def test_parameter_value_refuses_a_string_outside_the_identifier_pattern(value: str):
    with pytest.raises(ValidationError):
        _topology(parameters={"loci": ((value, "alpha"),)})
    with pytest.raises(ValidationError):
        _topology(parameters={"name": value})


# --- NUL: refused by the shared base in every field, free text and identifier alike ----------------
#
# The pinned identifier pattern forbids whitespace only, so a NUL character inside a CanonicalId row
# reaches the base validator and is refused there by field name; a SetSlug, TestName or ParameterName
# row refuses it through its own narrower pattern before the base validator runs.

_NUL_BY_BASE_ROWS = sorted(
    row for row, shape in EXPECTED_STRING_FIELDS.items() if _leaf(shape) in ("text", "CanonicalId")
)
_NUL_BY_PATTERN_ROWS = sorted(
    row for row, shape in EXPECTED_STRING_FIELDS.items() if _leaf(shape) in ("SetSlug", "TestName")
)


def _nul_probe(row: tuple[str, str]) -> str:
    cls_name, field_name = row
    current = json.loads(INSTANCES[cls_name].model_dump_json())[field_name]
    shape = EXPECTED_STRING_FIELDS[row]
    reference = current[0] if isinstance(shape, tuple) and shape[0] == "seq" else current
    # An optional row's witness may be null: the probe then stands on a plain admitted word.
    return ("value" if reference is None else reference) + chr(0)


def test_nul_rows_partition_every_pattern_and_text_row():
    assert set(_NUL_BY_BASE_ROWS) | set(_NUL_BY_PATTERN_ROWS) == set(_PATTERN_ROWS) | set(_TEXT_ROWS)
    assert not set(_NUL_BY_BASE_ROWS) & set(_NUL_BY_PATTERN_ROWS)


@pytest.mark.parametrize("row", _NUL_BY_BASE_ROWS)
def test_every_text_and_identifier_row_refuses_a_nul_character_by_field_name(row: tuple[str, str]):
    with pytest.raises(ValidationError, match=f"{row[1]}: a NUL character is refused"):
        _validate_with(row, _nul_probe(row))


@pytest.mark.parametrize("row", _NUL_BY_PATTERN_ROWS)
def test_every_narrower_pattern_row_refuses_a_nul_character(row: tuple[str, str]):
    with pytest.raises(ValidationError):
        _validate_with(row, _nul_probe(row))


def test_a_nul_character_nested_in_a_parameter_value_is_refused_by_field_name():
    with pytest.raises(ValidationError, match="parameters: a NUL character is refused"):
        _topology(parameters={"loci": (("a1", "alpha" + chr(0)),)})
    with pytest.raises(ValidationError, match="parameters: a NUL character is refused"):
        _topology(parameters={"name": "a" + chr(0)})


def test_a_nul_character_in_a_nested_passage_is_refused_by_the_passage_itself():
    with pytest.raises(ValidationError, match="work: a NUL character is refused"):
        _primitive(
            source_passages=(
                SourcePassage(work="W" + chr(0), part="p", edition_family="e", pending_citation=True),
            )
        )


# --- Cross-registry references carry the id shape of the kind they name ---------------------------


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("topologies", "hm.metric.synthetic-member"),
        ("topologies", "hm.topology.two.segments"),
        ("topologies", "hm.topology."),
        ("topologies", "synthetic-member"),
        ("metrics", "hm.topology.synthetic-member"),
        ("metrics", "hm.metric.two.segments"),
        ("metrics", "hm.metric."),
        ("metrics", "synthetic-member"),
    ],
)
def test_lens_record_refuses_a_reference_outside_the_referenced_kind_shape(field_name: str, value: str):
    with pytest.raises(ValidationError, match=f"{field_name} reference"):
        _lens(**{field_name: (value,)})


def test_lens_record_admits_references_of_the_referenced_kind_shape():
    lens = _lens(topologies=("hm.topology.a", "hm.topology.b"), metrics=("hm.metric.a",))
    assert lens.topologies == ("hm.topology.a", "hm.topology.b")
    assert lens.metrics == ("hm.metric.a",)


@pytest.mark.parametrize("value", ["hm.x", "hm..x", "hm.topology.", "not-a-reference", "hmm.topology.x"])
def test_metric_record_refuses_an_input_that_is_not_a_registry_reference(value: str):
    with pytest.raises(ValidationError, match="inputs reference"):
        _metric(inputs=(value,))


@pytest.mark.parametrize(
    "value", ["hm.topology.synthetic-member", "hm.primitive.synthetic.set.member", "hm.metric.other"]
)
def test_metric_record_admits_an_input_of_any_registry_kind(value: str):
    assert _metric(inputs=(value,)).inputs == (value,)


# --- Integer-field manifest: every bounded int field in interfaces.py ------------------------------


def _integer_fields(cls: type) -> dict[str, object]:
    hints = typing.get_type_hints(cls, include_extras=False)
    fields = {}
    for field_name, field_info in cls.model_fields.items():
        annotation = hints.get(field_name)
        if annotation is int:
            fields[field_name] = field_info
            continue
        if typing.get_origin(annotation) in _UNION_ORIGINS and int in typing.get_args(annotation):
            fields[field_name] = field_info
    return fields


EXPECTED_INTEGER_FIELDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("PrimitiveRecord", "version"),
        ("OperatorRecord", "arity"),
        ("OperatorRecord", "version"),
        ("TopologyRecord", "version"),
        ("LensRecord", "version"),
        ("MetricRecord", "version"),
    }
)


def test_reflected_integer_fields_match_the_expected_integer_manifest():
    """Completeness in both directions: a new or removed int-typed field fails this test."""
    reflected = {
        (cls_name, field_name)
        for cls_name, cls in _CLASSES_BY_NAME.items()
        for field_name in _integer_fields(cls)
    }
    assert reflected == set(EXPECTED_INTEGER_FIELDS)


def test_expected_integer_fields_admit_the_safe_integer_maximum_and_refuse_out_of_range():
    """Every manifested integer field admits 1 and SAFE_INTEGER_MAX (its own ge/le bounds) and
    refuses both 0 and SAFE_INTEGER_MAX + 1."""
    exercised: list[tuple[str, str]] = []
    for cls_name, field_name in EXPECTED_INTEGER_FIELDS:
        field_info = _integer_fields(_CLASSES_BY_NAME[cls_name])[field_name]
        adapter = TypeAdapter(field_info.rebuild_annotation())
        assert adapter.validate_python(1, strict=True) == 1
        assert adapter.validate_python(SAFE_INTEGER_MAX, strict=True) == SAFE_INTEGER_MAX
        with pytest.raises(ValidationError):
            adapter.validate_python(0, strict=True)
        with pytest.raises(ValidationError):
            adapter.validate_python(SAFE_INTEGER_MAX + 1, strict=True)
        exercised.append((cls_name, field_name))
    assert set(exercised) == set(EXPECTED_INTEGER_FIELDS)


def test_operator_record_limits_values_are_bounded_integers():
    """``OperatorRecord.limits`` values are bounded the same way every other manifested integer
    field is: 1 and SAFE_INTEGER_MAX admitted, 0 and SAFE_INTEGER_MAX + 1 refused."""
    _operator(limits={"a": 1})
    _operator(limits={"a": SAFE_INTEGER_MAX})
    with pytest.raises(ValidationError):
        _operator(limits={"a": 0})
    with pytest.raises(ValidationError):
        _operator(limits={"a": SAFE_INTEGER_MAX + 1})


def test_operator_record_arity_and_limits_refuse_a_bool_in_strict_mode():
    with pytest.raises(ValidationError):
        _operator(arity=True)
    with pytest.raises(ValidationError):
        _operator(limits={"a": True})


# --- Topology Parameters manifest: every field of every Parameters class, both ways ----------------
#
# A shape is a small closed grammar over what a ``Parameters`` field may be typed as:
#   ("int", ge, le)          a bounded integer;
#   "identifier"             a string carrying exactly the pinned identifier pattern;
#   "bool"                   a boolean (strict: an integer is refused);
#   ("seq", inner, min_len)  a variadic tuple of ``inner`` with a minimum length;
#   ("fixed", (inner, ...))  a fixed-arity tuple;
#   ("optional", inner)      ``inner`` or None;
#   ("literal", members)     a closed vocabulary, exactly its members in order.
# Reflection over ``TOPOLOGY_CLASSES`` must describe every field as exactly one of these, so an
# unbounded ``int``, a bare ``str`` or a widened bound has no description and fails here.

_BOUNDED = ("int", 1, SAFE_INTEGER_MAX)
_NON_NEGATIVE = ("int", 0, SAFE_INTEGER_MAX)
_IDENTIFIER = "identifier"
_BOOL = "bool"


def _seq(inner: object, min_length: int = 0) -> tuple[object, ...]:
    return ("seq", inner, min_length)


def _fixed(*inner: object) -> tuple[object, ...]:
    return ("fixed", tuple(inner))


def _optional(inner: object) -> tuple[object, ...]:
    return ("optional", inner)


def _literal(members: tuple[str, ...]) -> tuple[object, ...]:
    return ("literal", tuple(members))


EXPECTED_PARAMETER_SHAPES: dict[tuple[str, str], object] = {
    ("rotating_wheel", "rings"): _seq(_seq(_IDENTIFIER), 1),
    ("rotating_wheel", "ring_count"): _optional(_BOUNDED),
    ("rotating_wheel", "same_members"): _optional(_seq(_IDENTIFIER)),
    ("relational_wheel", "members"): _seq(_IDENTIFIER, 2),
    ("relational_wheel", "relations"): _seq(_fixed(_IDENTIFIER, _IDENTIFIER, _IDENTIFIER)),
    ("relational_wheel", "directed"): _BOOL,
    ("relational_wheel", "member_count"): _optional(_BOUNDED),
    ("hierarchical_tree", "nodes"): _seq(_IDENTIFIER, 1),
    ("hierarchical_tree", "root"): _IDENTIFIER,
    ("hierarchical_tree", "parents"): _seq(_fixed(_IDENTIFIER, _IDENTIFIER)),
    ("hierarchical_tree", "level_count"): _optional(_BOUNDED),
    ("state_transition_matrix", "states"): _seq(_IDENTIFIER),
    ("state_transition_matrix", "matrix"): _seq(_seq(_NON_NEGATIVE)),
    ("state_transition_matrix", "row_rule"): _literal(ROW_RULE),
    ("state_transition_matrix", "row_sum"): _optional(_NON_NEGATIVE),
    ("generative_alphabet", "alphabet"): _seq(_IDENTIFIER),
    ("generative_alphabet", "rules"): _seq(_fixed(_IDENTIFIER, _seq(_IDENTIFIER))),
    ("harmonic_ratio", "ratios"): _seq(_fixed(_NON_NEGATIVE, _NON_NEGATIVE), 1),
    ("harmonic_ratio", "term_count"): _optional(_BOUNDED),
    ("symbolic_memory", "loci"): _seq(_fixed(_IDENTIFIER, _IDENTIFIER)),
    ("correspondence_network", "left"): _seq(_IDENTIFIER),
    ("correspondence_network", "right"): _seq(_IDENTIFIER),
    ("correspondence_network", "correspondences"): _seq(_fixed(_IDENTIFIER, _IDENTIFIER)),
    ("musical_table", "rows"): _seq(_IDENTIFIER, 1),
    ("musical_table", "columns"): _seq(_IDENTIFIER, 1),
    ("musical_table", "cells"): _seq(_seq(_fixed(_NON_NEGATIVE, _NON_NEGATIVE)), 1),
    ("musical_table", "dimensions"): _optional(_fixed(_BOUNDED, _BOUNDED)),
    ("holographic_network", "source_set"): _seq(_IDENTIFIER),
    ("holographic_network", "nodes"): _seq(_fixed(_IDENTIFIER, _seq(_IDENTIFIER), _literal(NODE_ROLE))),
}


def _describe(annotation: object) -> object:
    origin = typing.get_origin(annotation)
    constraints: dict[str, object] = {}
    if origin is typing.Annotated:
        annotation, *metadata = typing.get_args(annotation)
        constraints = _constraints_of(tuple(metadata))
        origin = typing.get_origin(annotation)
    if origin in _UNION_ORIGINS:
        members = [arg for arg in typing.get_args(annotation) if arg is not type(None)]
        assert len(members) == 1 and len(typing.get_args(annotation)) == 2, annotation
        return _optional(_describe(members[0]))
    if origin is tuple:
        args = typing.get_args(annotation)
        if len(args) == 2 and args[1] is Ellipsis:
            return _seq(_describe(args[0]), int(constraints.get("min_length", 0)))
        return _fixed(*(_describe(arg) for arg in args))
    if origin is typing.Literal:
        return _literal(typing.get_args(annotation))
    if annotation is bool:
        return _BOOL
    if annotation is int:
        assert "ge" in constraints and "le" in constraints, f"unbounded int: {annotation!r}"
        return ("int", constraints["ge"], constraints["le"])
    if annotation is str:
        assert constraints.get("pattern") == IDENTIFIER_PATTERN, f"not an identifier: {annotation!r}"
        return _IDENTIFIER
    raise AssertionError(f"undescribable Parameters annotation {annotation!r}")


def _reflected_parameter_shapes() -> dict[tuple[str, str], object]:
    reflected = {}
    for kind, topology_cls in TOPOLOGY_CLASSES.items():
        for field_name, field_info in topology_cls.Parameters.model_fields.items():
            reflected[(kind, field_name)] = _describe(field_info.rebuild_annotation())
    return reflected


def test_reflected_parameter_shapes_match_the_expected_manifest():
    """Completeness in both directions: a field missing from the manifest, a manifest row without a
    field, or a field whose bound, pattern or nesting differs from its row fails this test."""
    assert _reflected_parameter_shapes() == EXPECTED_PARAMETER_SHAPES


def test_symbolic_compression_parameters_declare_no_field():
    assert TOPOLOGY_CLASSES["symbolic_compression"].Parameters.model_fields == {}
    assert not any(kind == "symbolic_compression" for kind, _field in EXPECTED_PARAMETER_SHAPES)


def _witness(shape: object) -> object:
    """A value the shape admits, tuple-shaped the way a validated record hands its parameters over
    (strict mode refuses a list where a tuple is declared)."""
    if shape == _IDENTIFIER:
        return "a"
    if shape == _BOOL:
        return True
    tag = shape[0]
    if tag == "int":
        return shape[1]
    if tag == "seq":
        return tuple(_witness(shape[1]) for _ in range(max(shape[2], 1)))
    if tag == "fixed":
        return tuple(_witness(inner) for inner in shape[1])
    if tag == "optional":
        return _witness(shape[1])
    if tag == "literal":
        return shape[1][0]
    raise AssertionError(shape)


def _violation(shape: object) -> object:
    """One value the shape refuses: an out-of-range integer, an identifier carrying U+FEFF, an
    integer where a boolean is declared, a value outside a closed vocabulary, an empty tuple below a
    minimum length, or the wrong nesting (a violation one level down, or one element beyond a fixed
    arity)."""
    if shape == _IDENTIFIER:
        return "a" + chr(0xFEFF)
    if shape == _BOOL:
        return 1
    tag = shape[0]
    if tag == "int":
        return shape[2] + 1
    if tag == "literal":
        return "NOT_A_MEMBER"
    if tag == "seq":
        return () if shape[2] > 0 else (_violation(shape[1]),)
    if tag == "fixed":
        return (*_witness(shape), _witness(shape[1][-1]))
    if tag == "optional":
        return _violation(shape[1])
    raise AssertionError(shape)


# One admitted payload per kind, naming every manifested field, so a violation substituted for a
# single field is the only defect in the payload it is checked in.
PARAMETER_WITNESSES: dict[str, dict[str, object]] = {
    "rotating_wheel": {"rings": (("a", "b"), ("a", "b")), "ring_count": 2, "same_members": ("a", "b")},
    "relational_wheel": {
        "members": ("a", "b"),
        "relations": (("a", "b", "binds"),),
        "directed": False,
        "member_count": 2,
    },
    "hierarchical_tree": {"nodes": ("r", "a"), "root": "r", "parents": (("a", "r"),), "level_count": 1},
    "state_transition_matrix": {"states": ("s",), "matrix": ((1,),), "row_rule": "boolean", "row_sum": 1},
    "generative_alphabet": {"alphabet": ("a",), "rules": (("a", ("a",)),)},
    "harmonic_ratio": {"ratios": ((3, 2),), "term_count": 1},
    "symbolic_memory": {"loci": (("l1", "entry"),)},
    "correspondence_network": {"left": ("a",), "right": ("x",), "correspondences": (("a", "x"),)},
    "musical_table": {"rows": ("r",), "columns": ("c",), "cells": (((3, 2),),), "dimensions": (1, 1)},
    "holographic_network": {"source_set": ("a", "b"), "nodes": (("n", ("a",), "part"),)},
}


def test_parameter_witnesses_name_exactly_the_manifested_fields_of_every_kind():
    manifested = {
        kind: {field_name for row_kind, field_name in EXPECTED_PARAMETER_SHAPES if row_kind == kind}
        for kind in TOPOLOGY_CLASSES
        if kind != "symbolic_compression"
    }
    assert {kind: set(witness) for kind, witness in PARAMETER_WITNESSES.items()} == manifested


def _witness_parameters(kind: str) -> dict[str, object]:
    return dict(PARAMETER_WITNESSES[kind])


@pytest.mark.parametrize(("kind", "field_name"), sorted(EXPECTED_PARAMETER_SHAPES))
def test_every_parameter_row_admits_its_witness_and_refuses_its_violation(kind: str, field_name: str):
    parameters_cls = TOPOLOGY_CLASSES[kind].Parameters
    shape = EXPECTED_PARAMETER_SHAPES[(kind, field_name)]
    witness = _witness_parameters(kind)
    parameters_cls.model_validate(witness)
    with pytest.raises(ValidationError):
        parameters_cls.model_validate({**witness, field_name: _violation(shape)})


@pytest.mark.parametrize(("kind", "field_name"), sorted(EXPECTED_PARAMETER_SHAPES))
def test_every_parameter_row_admits_null_exactly_when_optional(kind: str, field_name: str):
    parameters_cls = TOPOLOGY_CLASSES[kind].Parameters
    shape = EXPECTED_PARAMETER_SHAPES[(kind, field_name)]
    payload = {**_witness_parameters(kind), field_name: None}
    if isinstance(shape, tuple) and shape[0] == "optional":
        assert getattr(parameters_cls.model_validate(payload), field_name) is None
    else:
        with pytest.raises(ValidationError):
            parameters_cls.model_validate(payload)


def test_every_integer_parameter_row_admits_both_bounds_and_refuses_beyond_them():
    """Every ``("int", ge, le)`` leaf, however deeply nested: ``ge`` and ``le`` admitted, ``ge - 1``
    and ``le + 1`` refused, through the real ``Parameters`` model rather than a rebuilt adapter."""

    def replace_leaf(shape: object, value: int) -> object:
        if shape == _IDENTIFIER or shape == _BOOL:
            return _witness(shape)
        tag = shape[0]
        if tag == "literal":
            return _witness(shape)
        if tag == "int":
            return value
        if tag == "seq":
            return tuple(replace_leaf(shape[1], value) for _ in range(max(shape[2], 1)))
        if tag == "fixed":
            return tuple(replace_leaf(inner, value) for inner in shape[1])
        return replace_leaf(shape[1], value)

    def integer_leaves(shape: object) -> list[tuple[int, int]]:
        if shape == _IDENTIFIER or shape == _BOOL:
            return []
        tag = shape[0]
        if tag == "literal":
            return []
        if tag == "int":
            return [(shape[1], shape[2])]
        if tag == "fixed":
            return [leaf for inner in shape[1] for leaf in integer_leaves(inner)]
        return integer_leaves(shape[1])

    exercised: list[tuple[str, str]] = []
    for (kind, field_name), shape in EXPECTED_PARAMETER_SHAPES.items():
        leaves = set(integer_leaves(shape))
        if not leaves:
            continue
        assert len(leaves) == 1, (kind, field_name, leaves)
        ((ge, le),) = leaves
        parameters_cls = TOPOLOGY_CLASSES[kind].Parameters
        witness = _witness_parameters(kind)
        for admitted in (ge, le):
            parameters_cls.model_validate({**witness, field_name: replace_leaf(shape, admitted)})
        for refused in (ge - 1, le + 1):
            with pytest.raises(ValidationError):
                parameters_cls.model_validate({**witness, field_name: replace_leaf(shape, refused)})
        exercised.append((kind, field_name))
    assert set(exercised) == {
        ("rotating_wheel", "ring_count"),
        ("relational_wheel", "member_count"),
        ("hierarchical_tree", "level_count"),
        ("state_transition_matrix", "matrix"),
        ("state_transition_matrix", "row_sum"),
        ("harmonic_ratio", "ratios"),
        ("harmonic_ratio", "term_count"),
        ("musical_table", "cells"),
        ("musical_table", "dimensions"),
    }


def test_every_parameters_class_refuses_a_bool_where_an_integer_leaf_is_declared():
    with pytest.raises(ValidationError):
        TOPOLOGY_CLASSES["harmonic_ratio"].Parameters.model_validate({"ratios": ((True, 1),)})
    with pytest.raises(ValidationError):
        TOPOLOGY_CLASSES["musical_table"].Parameters.model_validate(
            {"rows": ("r",), "columns": ("c",), "cells": (((1, 1),),), "dimensions": (True, 1)}
        )


def test_every_parameters_class_is_strict_and_closed_on_the_shared_base():
    for kind, topology_cls in TOPOLOGY_CLASSES.items():
        parameters_cls = topology_cls.Parameters
        assert issubclass(parameters_cls, TopologyParameters), kind
        assert parameters_cls.model_config.get("strict") is True, kind
        assert parameters_cls.model_config.get("extra") == "forbid", kind


@pytest.mark.parametrize("kind", sorted(PARAMETER_WITNESSES))
def test_every_parameters_class_refuses_an_unknown_parameter_key(kind: str):
    parameters_cls = TOPOLOGY_CLASSES[kind].Parameters
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        parameters_cls.model_validate({**_witness_parameters(kind), "unknown_parameter": 1})


def _identifier_leaves(shape: object) -> int:
    if shape == _IDENTIFIER:
        return 1
    if isinstance(shape, str):
        return 0
    tag = shape[0]
    if tag == "fixed":
        return sum(_identifier_leaves(inner) for inner in shape[1])
    if tag in ("seq", "optional"):
        return _identifier_leaves(shape[1])
    return 0


def _with_nul_in_first_string(value: object) -> tuple[object, bool]:
    """``value`` with a NUL character appended to the first string met, walking tuples in order;
    the flag says whether a string was met at all."""
    if isinstance(value, str):
        return value + chr(0), True
    if isinstance(value, tuple):
        rebuilt: list[object] = []
        done = False
        for item in value:
            if done:
                rebuilt.append(item)
                continue
            replaced, done = _with_nul_in_first_string(item)
            rebuilt.append(replaced)
        return tuple(rebuilt), done
    return value, False


_IDENTIFIER_PARAMETER_ROWS = sorted(
    row for row, shape in EXPECTED_PARAMETER_SHAPES.items() if _identifier_leaves(shape)
)


def test_identifier_parameter_rows_are_exactly_the_manifested_ones():
    assert _IDENTIFIER_PARAMETER_ROWS == [
        ("correspondence_network", "correspondences"),
        ("correspondence_network", "left"),
        ("correspondence_network", "right"),
        ("generative_alphabet", "alphabet"),
        ("generative_alphabet", "rules"),
        ("hierarchical_tree", "nodes"),
        ("hierarchical_tree", "parents"),
        ("hierarchical_tree", "root"),
        ("holographic_network", "nodes"),
        ("holographic_network", "source_set"),
        ("musical_table", "columns"),
        ("musical_table", "rows"),
        ("relational_wheel", "members"),
        ("relational_wheel", "relations"),
        ("rotating_wheel", "rings"),
        ("rotating_wheel", "same_members"),
        ("state_transition_matrix", "states"),
        ("symbolic_memory", "loci"),
    ]


@pytest.mark.parametrize(("kind", "field_name"), _IDENTIFIER_PARAMETER_ROWS)
def test_every_identifier_parameter_row_refuses_a_nul_character_by_field_name(kind: str, field_name: str):
    """One NUL character appended to the first identifier of the field's own witness value, every
    other value untouched, so the NUL refusal is the only clause that can fire."""
    witness = _witness_parameters(kind)
    mutated, found = _with_nul_in_first_string(witness[field_name])
    assert found, (kind, field_name)
    with pytest.raises(ValidationError, match=f"{field_name}: a NUL character is refused"):
        TOPOLOGY_CLASSES[kind].Parameters.model_validate({**witness, field_name: mutated})


# --- Literal leaves of the Parameters classes: the closed vocabularies a topology's own fields carry -


def _literal_leaves(shape: object) -> list[tuple[str, ...]]:
    if isinstance(shape, str):
        return []
    tag = shape[0]
    if tag == "literal":
        return [shape[1]]
    if tag == "fixed":
        return [leaf for inner in shape[1] for leaf in _literal_leaves(inner)]
    if tag in ("seq", "optional"):
        return _literal_leaves(shape[1])
    return []


PARAMETER_LITERAL_FIELDS: dict[tuple[str, str], tuple[str, ...]] = {
    ("state_transition_matrix", "row_rule"): ROW_RULE,
    ("holographic_network", "nodes"): NODE_ROLE,
}


def test_reflected_parameter_literal_leaves_match_the_expected_manifest():
    """Completeness in both directions: a Parameters field carrying a Literal anywhere in its type is
    manifested with exactly that vocabulary, and no manifested row lacks its Literal."""
    reflected = {
        row: leaves[0]
        for row, shape in _reflected_parameter_shapes().items()
        if (leaves := _literal_leaves(shape))
    }
    assert reflected == PARAMETER_LITERAL_FIELDS
    assert all(len(_literal_leaves(shape)) <= 1 for shape in _reflected_parameter_shapes().values())


def _replace_literal_leaf(shape: object, value: object) -> object:
    if isinstance(shape, str):
        return _witness(shape)
    tag = shape[0]
    if tag == "literal":
        return value
    if tag == "seq":
        return tuple(_replace_literal_leaf(shape[1], value) for _ in range(max(shape[2], 1)))
    if tag == "fixed":
        return tuple(_replace_literal_leaf(inner, value) for inner in shape[1])
    if tag == "optional":
        return _replace_literal_leaf(shape[1], value)
    return _witness(shape)


@pytest.mark.parametrize(("kind", "field_name"), sorted(PARAMETER_LITERAL_FIELDS))
def test_every_parameter_literal_leaf_admits_every_member_and_refuses_non_members(kind: str, field_name: str):
    parameters_cls = TOPOLOGY_CLASSES[kind].Parameters
    shape = EXPECTED_PARAMETER_SHAPES[(kind, field_name)]
    members = PARAMETER_LITERAL_FIELDS[(kind, field_name)]
    witness = _witness_parameters(kind)
    for member in members:
        parameters_cls.model_validate({**witness, field_name: _replace_literal_leaf(shape, member)})
    reference = members[0]
    for refused in ("NOT_A_MEMBER", reference.upper(), reference.capitalize(), f" {reference} ", ""):
        assert refused not in members
        with pytest.raises(ValidationError):
            parameters_cls.model_validate({**witness, field_name: _replace_literal_leaf(shape, refused)})
