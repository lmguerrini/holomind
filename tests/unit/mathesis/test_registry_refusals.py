"""Every RegistryValidator refusal isolates one defect and names it in the refusal message."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import holomind
from holomind.domain._base import CanonicalRecord
from holomind.domain.identity import CanonicalId
from holomind.mathesis.interfaces import (
    InvariantStatement,
    LensRecord,
    MetricRecord,
    OperatorRecord,
    PrimitiveRecord,
    SourcePassage,
    TopologyRecord,
    TypedConfidence,
    VersionInt,
)
from holomind.mathesis.registry import (
    LAYOUT_KEYS,
    Registry,
    RegistryRefusal,
    RegistryValidator,
    _load_registry,
)
from holomind.mathesis.topologies import DEFERRED_STATEMENT, TOPOLOGY_CLASSES, HarmonicRatio

CONFIDENCE = TypedConfidence(historical="MEDIUM", computational="HIGH")
PENDING = SourcePassage(work="Work", part="part I", edition_family="Edition", pending_citation=True)
RESOLVED = SourcePassage(
    work="Work", part="part I", edition_family="Edition", citation_id="hm.citation.synthetic-01"
)
DEFERRED = (InvariantStatement(statement=DEFERRED_STATEMENT),)


def _statements(kind: str) -> tuple[InvariantStatement, ...]:
    """Every supported check of ``kind`` as its canonical statement, in class order."""
    return tuple(
        InvariantStatement(check=check, statement=statement)
        for check, statement in TOPOLOGY_CLASSES[kind].SUPPORTED_CHECKS.items()
    )


def _statements_json(kind: str) -> list[dict[str, str]]:
    return [statement.model_dump(mode="json") for statement in _statements(kind)]


def _primitive(**overrides: object) -> PrimitiveRecord:
    fields = {
        "id": "hm.primitive.synthetic.set.member",
        "primitive_set": "synthetic.set",
        "symbol": "S",
        "meaning": "A synthetic meaning.",
        "source_passages": (PENDING,),
        "historical_rule": "A synthetic rule.",
        "software_mapping": "A synthetic mapping.",
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "version": 1,
        "validation_status": "declared",
    }
    fields.update(overrides)
    return PrimitiveRecord(**fields)


def _operator(**overrides: object) -> OperatorRecord:
    fields = {
        "id": "hm.operator.synthetic.set.member",
        "operator_set": "synthetic.set",
        "arity": 2,
        "historical_operator": "a synthetic operator",
        "normalized_operator": "binds",
        "applies_to": ("synthetic.set",),
        "rule": "A synthetic rule.",
        "mapping": "A synthetic mapping.",
        "source_passages": (PENDING,),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "version": 1,
        "validation_status": "declared",
    }
    fields.update(overrides)
    return OperatorRecord(**fields)


def _topology(**overrides: object) -> TopologyRecord:
    fields = {
        "id": "hm.topology.synthetic-member",
        "topology_kind": "harmonic_ratio",
        "version": 1,
        "invariants": _statements("harmonic_ratio"),
        "layout_contract": "Layout is not part of this topology.",
        "operational_use": "active",
        "parameters": {"ratios": ((1, 1), (2, 1)), "term_count": 2},
        "source_passages": (PENDING,),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "validation_status": "declared",
    }
    fields.update(overrides)
    return TopologyRecord(**fields)


def _lens(**overrides: object) -> LensRecord:
    fields = {
        "id": "hm.lens.synthetic-member",
        "name": "Synthetic lens",
        "version": 1,
        "source_passages": (PENDING,),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "validation_status": "declared",
        "interpretation_boundary": "A synthetic interpretation boundary.",
    }
    fields.update(overrides)
    return LensRecord(**fields)


def _metric(**overrides: object) -> MetricRecord:
    fields = {
        "id": "hm.metric.synthetic-member",
        "computes": "A synthetic computation.",
        "deterministic": True,
        "version": 1,
        "source_passages": (PENDING,),
        "confidence": CONFIDENCE,
        "reviewed_by": "hm.reviewer.synthetic",
        "validation_status": "declared",
    }
    fields.update(overrides)
    return MetricRecord(**fields)


# One minimal admitted payload per record type, so a rule parametrised over every type is exercised
# against the real record of each, not against a stand-in.
RECORD_BUILDERS = {
    "PrimitiveRecord": _primitive,
    "OperatorRecord": _operator,
    "TopologyRecord": _topology,
    "LensRecord": _lens,
    "MetricRecord": _metric,
}


def test_record_builders_cover_every_registry_record_type():
    assert set(RECORD_BUILDERS) == {
        "PrimitiveRecord",
        "OperatorRecord",
        "TopologyRecord",
        "LensRecord",
        "MetricRecord",
    }
    for name, build in RECORD_BUILDERS.items():
        assert type(build()).__name__ == name
        RegistryValidator().validate(build())


@pytest.mark.parametrize("record_type", sorted(RECORD_BUILDERS))
def test_refuses_an_entry_of_every_type_with_no_source_and_not_synthetic(record_type: str):
    entry = RECORD_BUILDERS[record_type](source_passages=(), synthetic=False)
    with pytest.raises(
        RegistryRefusal, match=f"{entry.id}: entry carries neither source_passages nor synthetic"
    ):
        RegistryValidator().validate(entry)


class _UnprovenancedRecord(CanonicalRecord):
    """A record type that declares no provenance fields at all: a defect of the code, never a record
    the provenance rule may skip."""

    id: CanonicalId
    version: VersionInt
    validation_status: str


def test_refuses_a_record_type_without_provenance_fields_as_a_code_defect():
    entry = _UnprovenancedRecord(id="hm.other.synthetic", version=1, validation_status="declared")
    with pytest.raises(
        RegistryRefusal,
        match=r"_UnprovenancedRecord: record type declares no provenance field\(s\) "
        r"\['source_passages', 'synthetic'\]",
    ):
        RegistryValidator().validate(entry)


@pytest.mark.parametrize(
    "rule",
    [
        "_refuse_missing_provenance",
        "_refuse_synthetic_outside_tier0",
        "_refuse_validated_without_resolved_citation",
    ],
)
def test_each_provenance_rule_on_its_own_refuses_a_record_type_without_provenance_fields(rule: str):
    """Each rule reads the provenance fields for itself and refuses their absence by name: none of
    them returns silently, relying on a sibling rule to raise."""
    entry = _UnprovenancedRecord(id="hm.other.synthetic", version=1, validation_status="validated")
    with pytest.raises(RegistryRefusal, match="_UnprovenancedRecord: record type declares no provenance"):
        getattr(RegistryValidator(), rule)(entry)


@pytest.mark.parametrize("record_type", ["TopologyRecord", "LensRecord", "MetricRecord"])
@pytest.mark.parametrize("source_passages", [(), (PENDING,)])
def test_refuses_a_synthetic_entry_of_a_type_without_a_set_field(record_type: str, source_passages: tuple):
    """A topology, a lens and a metric carry no primitive_set or operator_set, so none can ever be a
    tier0 entry: synthetic is refused outright for them, whether or not they also cite a source."""
    entry = RECORD_BUILDERS[record_type](source_passages=source_passages, synthetic=True)
    with pytest.raises(
        RegistryRefusal,
        match=f"{entry.id}: synthetic=True is refused for {record_type}, which carries no primitive_set "
        "or operator_set",
    ):
        RegistryValidator().validate(entry)


# --- A lens carries no truth mode of its own --------------------------------------------------------


def test_refuses_a_lens_epistemic_mode_by_name():
    entry = _lens(epistemic_mode="COMPARATIVE")
    with pytest.raises(
        RegistryRefusal,
        match=f"{entry.id}: epistemic_mode is refused on a lens; a lens carries no truth mode",
    ):
        RegistryValidator().validate(entry)


def test_accepts_a_lens_with_no_epistemic_mode():
    entry = _lens()
    assert entry.epistemic_mode is None
    RegistryValidator().validate(entry)


def test_no_consumer_reads_lens_record_epistemic_mode():
    """The field is declared in interfaces.py and refused, by name, only in registry.py's own
    loader; no other module in the package reads ``.epistemic_mode`` off a lens."""
    package_root = Path(holomind.__file__).resolve().parent
    allowed = {package_root / "mathesis" / "registry.py"}
    hits = [
        path
        for path in package_root.rglob("*.py")
        if path not in allowed and ".epistemic_mode" in path.read_text(encoding="utf-8")
    ]
    assert hits == []


# --- validation_status='validated' requires a resolved citation ------------------------------------


@pytest.mark.parametrize("record_type", sorted(RECORD_BUILDERS))
def test_refuses_validated_with_only_pending_passages(record_type: str):
    entry = RECORD_BUILDERS[record_type](source_passages=(PENDING, PENDING), validation_status="validated")
    with pytest.raises(
        RegistryRefusal,
        match=f"{entry.id}: validation_status='validated' requires at least one source passage carrying "
        "a resolved citation_id",
    ):
        RegistryValidator().validate(entry)


def test_refuses_validated_for_a_synthetic_tier0_entry_without_passages():
    entry = _primitive(
        id="hm.primitive.tier0.synthetic.member",
        primitive_set="tier0.synthetic",
        source_passages=(),
        synthetic=True,
        validation_status="validated",
    )
    with pytest.raises(RegistryRefusal, match="validation_status='validated' requires"):
        RegistryValidator().validate(entry)


@pytest.mark.parametrize("record_type", sorted(RECORD_BUILDERS))
def test_accepts_validated_with_one_resolved_passage_among_pending_ones(record_type: str):
    entry = RECORD_BUILDERS[record_type](source_passages=(PENDING, RESOLVED), validation_status="validated")
    RegistryValidator().validate(entry)


@pytest.mark.parametrize("status", ["declared", "deprecated"])
def test_accepts_a_non_validated_status_with_only_pending_passages(status: str):
    RegistryValidator().validate(_primitive(validation_status=status))


def test_accepts_a_synthetic_entry_with_no_source_inside_tier0():
    entry = _primitive(
        id="hm.primitive.tier0.synthetic.member",
        source_passages=(),
        synthetic=True,
        primitive_set="tier0.synthetic",
    )
    RegistryValidator().validate(entry)


def test_refuses_synthetic_outside_tier0():
    entry = _primitive(
        id="hm.primitive.pythagorean.ratios.member",
        source_passages=(),
        synthetic=True,
        primitive_set="pythagorean.ratios",
    )
    with pytest.raises(RegistryRefusal, match="tier0"):
        RegistryValidator().validate(entry)


def test_refuses_synthetic_operator_outside_tier0():
    entry = _operator(
        id="hm.operator.lull.figure_t.member",
        source_passages=(),
        synthetic=True,
        operator_set="lull.figure_t",
    )
    with pytest.raises(RegistryRefusal, match="tier0"):
        RegistryValidator().validate(entry)


def test_refuses_duplicate_id():
    validator = RegistryValidator()
    validator.validate(_primitive())
    with pytest.raises(RegistryRefusal, match="duplicate id"):
        validator.validate(_primitive())


def test_refuses_version_regression():
    validator = RegistryValidator()
    validator.validate(_primitive(version=2))
    with pytest.raises(RegistryRefusal, match="regresses"):
        validator.validate(_primitive(version=1))


# The refused layout keys, pinned by value: removing a member from the registry's set fails here.
EXPECTED_LAYOUT_KEYS: frozenset[str] = frozenset(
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


def test_layout_keys_equal_the_expected_pinned_set():
    assert LAYOUT_KEYS == EXPECTED_LAYOUT_KEYS


@pytest.mark.parametrize("key", sorted(EXPECTED_LAYOUT_KEYS))
def test_refuses_a_top_level_layout_key(key: str):
    """A layout key declared directly in a topology's own ``parameters``: every one of
    ``LAYOUT_KEYS``, not only an arbitrary slice of it."""
    entry = _topology(parameters={"ratios": ((1, 1),), "term_count": 1, key: 1})
    with pytest.raises(RegistryRefusal, match="layout keys") as excinfo:
        RegistryValidator().validate(entry)
    assert key in str(excinfo.value)


@pytest.mark.parametrize("key", sorted(EXPECTED_LAYOUT_KEYS))
def test_refuses_a_nested_layout_key(key: str):
    """The same layout key, nested one field deeper inside an unrelated record's ``limits`` dict: the
    scanner is not special-cased to a single field or record type. Every one of ``LAYOUT_KEYS``, not
    only an arbitrary slice of it."""
    entry = _operator(limits={key: 1})
    with pytest.raises(RegistryRefusal, match="layout keys") as excinfo:
        RegistryValidator().validate(entry)
    assert key in str(excinfo.value)


def test_refuses_a_topology_invariant_violation():
    entry = _topology(parameters={"ratios": ((0, 1),), "term_count": 1})
    with pytest.raises(RegistryRefusal, match="positive_terms"):
        RegistryValidator().validate(entry)


def test_accepts_a_topology_entry_whose_parameters_satisfy_its_invariants():
    entry = _topology(parameters={"ratios": ((3, 2), (4, 3)), "term_count": 2})
    RegistryValidator().validate(entry)


def test_refuses_an_unknown_parameter_key_as_an_extra_input():
    """A parameter key no ``Parameters`` field declares (and no layout key rule catches first) is
    refused by the closed key set, through the validator, naming the entry."""
    entry = _topology(parameters={"ratios": ((3, 2),), "term_count": 1, "unknown_parameter": 1})
    with pytest.raises(
        RegistryRefusal,
        match=r"(?s)hm\.topology\.synthetic-member: parameters do not fit HarmonicRatio: .*"
        r"unknown_parameter.*Extra inputs are not permitted",
    ):
        RegistryValidator().validate(entry)


# --- Every identifier collection a topology treats as a set refuses a repeated member --------------
#
# One entry per collection, its only defect the repeated member, refused through the real validator
# as a ``RegistryRefusal`` naming the entry, the class, the field and the member.

REPEATED_MEMBER_ENTRIES: dict[tuple[str, str], tuple[dict[str, object], str]] = {
    ("rotating_wheel", "rings[0]"): (
        {"rings": (("a", "a"), ("a", "b")), "ring_count": 2, "same_members": ("a", "b")},
        "a",
    ),
    ("rotating_wheel", "same_members"): (
        {"rings": (("a", "b"), ("b", "a")), "ring_count": 2, "same_members": ("a", "a")},
        "a",
    ),
    ("relational_wheel", "members"): (
        {"members": ("a", "b", "b"), "relations": (("a", "b", "binds"),), "member_count": 3},
        "b",
    ),
    ("hierarchical_tree", "nodes"): (
        {"nodes": ("r", "a", "a"), "root": "r", "parents": (("a", "r"),), "level_count": 1},
        "a",
    ),
    ("state_transition_matrix", "states"): (
        {"states": ("s1", "s1"), "matrix": ((1, 0), (0, 1)), "row_rule": "boolean"},
        "s1",
    ),
    ("generative_alphabet", "alphabet"): ({"alphabet": ("a", "b", "b"), "rules": ()}, "b"),
    ("symbolic_memory", "loci"): ({"loci": (("l1", "entry"), ("l2", "door"), ("l1", "gate"))}, "l1"),
    ("correspondence_network", "left"): (
        {"left": ("a", "b", "a"), "right": ("x",), "correspondences": (("a", "x"),)},
        "a",
    ),
    ("correspondence_network", "right"): (
        {"left": ("a",), "right": ("x", "x"), "correspondences": (("a", "x"),)},
        "x",
    ),
    ("musical_table", "rows"): (
        {"rows": ("r1", "r1"), "columns": ("c1",), "cells": (((3, 2),), ((4, 3),)), "dimensions": (2, 1)},
        "r1",
    ),
    ("musical_table", "columns"): (
        {"rows": ("r1",), "columns": ("c1", "c1"), "cells": (((3, 2), (4, 3)),), "dimensions": (1, 2)},
        "c1",
    ),
    ("holographic_network", "source_set"): (
        {"source_set": ("a", "b", "b"), "nodes": (("n", ("a",), "part"),)},
        "b",
    ),
    ("holographic_network", "nodes"): (
        {"source_set": ("a", "b"), "nodes": (("n", ("a",), "part"), ("n", ("b",), "part"))},
        "n",
    ),
    ("holographic_network", "nodes[1] projection"): (
        {"source_set": ("a", "b"), "nodes": (("n", ("a",), "part"), ("m", ("b", "b"), "part"))},
        "b",
    ),
}


def test_repeated_member_entries_cover_every_identifier_set_of_every_operational_kind():
    assert {kind for kind, _field in REPEATED_MEMBER_ENTRIES} == set(TOPOLOGY_CLASSES) - {
        "harmonic_ratio",
        "symbolic_compression",
    }


@pytest.mark.parametrize(("kind", "field_label"), sorted(REPEATED_MEMBER_ENTRIES))
def test_refuses_a_topology_entry_repeating_a_member_of_an_identifier_set(kind: str, field_label: str):
    parameters, member = REPEATED_MEMBER_ENTRIES[(kind, field_label)]
    entry = _topology(topology_kind=kind, invariants=_statements(kind), parameters=parameters)
    class_name = TOPOLOGY_CLASSES[kind].__name__
    with pytest.raises(
        RegistryRefusal,
        match=rf"(?s)hm\.topology\.synthetic-member: parameters do not fit {class_name}: .*"
        rf"{kind} {re.escape(field_label)} repeats {member!r}",
    ):
        RegistryValidator().validate(entry)


def test_refuses_a_rotating_wheel_with_mismatched_ring_lengths():
    entry = _topology(
        topology_kind="rotating_wheel",
        parameters={"rings": (("a", "b", "c"), ("1", "2")), "ring_count": 2, "same_members": ("a", "b")},
        invariants=_statements("rotating_wheel"),
    )
    with pytest.raises(RegistryRefusal, match="equal_ring_lengths"):
        RegistryValidator().validate(entry)


# --- The invariants of an active entry are exactly the supported checks of its kind ---------------


def test_refuses_an_unknown_check_id_for_the_kind():
    entry = _topology(
        invariants=(
            *_statements("harmonic_ratio"),
            InvariantStatement(check="not_a_real_check", statement="A statement no check enforces."),
        )
    )
    with pytest.raises(RegistryRefusal, match="unknown check id 'not_a_real_check' for harmonic_ratio"):
        RegistryValidator().validate(entry)


def test_refuses_invariants_covering_only_a_subset_of_the_supported_checks():
    entry = _topology(invariants=_statements("harmonic_ratio")[1:])
    with pytest.raises(RegistryRefusal, match=r"omit supported check id\(s\) \['positive_terms'\]"):
        RegistryValidator().validate(entry)


def test_refuses_a_duplicate_check_id_in_the_invariants():
    statements = _statements("harmonic_ratio")
    entry = _topology(invariants=(*statements, statements[0]))
    with pytest.raises(RegistryRefusal, match="duplicate check id 'positive_terms'"):
        RegistryValidator().validate(entry)


def test_refuses_a_statement_that_diverges_from_the_canonical_wording():
    statements = list(_statements("harmonic_ratio"))
    statements[0] = InvariantStatement(check="positive_terms", statement="every term is positive")
    entry = _topology(invariants=tuple(statements))
    with pytest.raises(RegistryRefusal, match="statement for check 'positive_terms' diverges"):
        RegistryValidator().validate(entry)


def test_refuses_a_statement_that_diverges_by_trailing_whitespace_only():
    statements = list(_statements("harmonic_ratio"))
    statements[0] = InvariantStatement(check="positive_terms", statement=statements[0].statement + " ")
    entry = _topology(invariants=tuple(statements))
    with pytest.raises(RegistryRefusal, match="diverges from the canonical statement"):
        RegistryValidator().validate(entry)


def test_refuses_invariants_out_of_the_class_order():
    statements = _statements("harmonic_ratio")
    entry = _topology(invariants=(statements[1], statements[0], statements[2]))
    with pytest.raises(RegistryRefusal, match="must follow the class order"):
        RegistryValidator().validate(entry)


def test_refuses_an_active_statement_that_names_no_check():
    entry = _topology(
        invariants=(*_statements("harmonic_ratio"), InvariantStatement(statement="Prose with no check."))
    )
    with pytest.raises(RegistryRefusal, match="an active topology statement must name a check"):
        RegistryValidator().validate(entry)


def test_refuses_a_deferred_entry_that_names_a_check():
    entry = _topology(
        topology_kind="symbolic_compression",
        operational_use="deferred",
        invariants=(InvariantStatement(check="reduced", statement=DEFERRED_STATEMENT),),
        parameters={},
    )
    with pytest.raises(RegistryRefusal, match="a deferred topology names no check, found 'reduced'"):
        RegistryValidator().validate(entry)


def test_refuses_a_deferred_entry_with_more_than_one_statement():
    entry = _topology(
        topology_kind="symbolic_compression",
        operational_use="deferred",
        invariants=(*DEFERRED, *DEFERRED),
        parameters={},
    )
    with pytest.raises(RegistryRefusal, match="exactly one statement, found 2"):
        RegistryValidator().validate(entry)


def test_refuses_a_deferred_entry_whose_statement_is_not_the_closed_wording():
    entry = _topology(
        topology_kind="symbolic_compression",
        operational_use="deferred",
        invariants=(InvariantStatement(statement="declared but not yet operational."),),
        parameters={},
    )
    with pytest.raises(RegistryRefusal, match="a deferred topology statement must read"):
        RegistryValidator().validate(entry)


def test_accepts_a_deferred_entry_carrying_exactly_the_closed_wording():
    entry = _topology(
        topology_kind="symbolic_compression", operational_use="deferred", invariants=DEFERRED, parameters={}
    )
    RegistryValidator().validate(entry)
    assert entry.checks == ()


# --- A checker that is not implemented is admitted only for a deferred entry ----------------------


def test_refuses_an_active_entry_whose_checker_is_not_implemented(monkeypatch):
    def not_implemented(cls, instance, checks=None):
        raise NotImplementedError("not yet")

    monkeypatch.setattr(HarmonicRatio, "check_invariants", classmethod(not_implemented))
    with pytest.raises(
        RegistryRefusal,
        match="hm.topology.synthetic-member: the checker of harmonic_ratio is not implemented for an "
        "active topology",
    ):
        RegistryValidator().validate(_topology())


def test_accepts_the_deferred_entry_whose_checker_is_not_implemented():
    entry = _topology(
        topology_kind="symbolic_compression", operational_use="deferred", invariants=DEFERRED, parameters={}
    )
    RegistryValidator().validate(entry)


# --- Typed Parameters: every malformed parameter is refused by name ------------------------------


def test_refuses_a_ratio_term_beyond_the_safe_integer_maximum():
    entry = _topology(parameters={"ratios": ((2**70, 1),), "term_count": 1})
    with pytest.raises(RegistryRefusal, match="parameters do not fit HarmonicRatio"):
        RegistryValidator().validate(entry)


def test_refuses_a_topology_entry_with_string_ratio_terms():
    entry = _topology(parameters={"ratios": (("a", "b"),), "term_count": 1})
    with pytest.raises(RegistryRefusal, match="hm.topology.synthetic-member: parameters do not fit"):
        RegistryValidator().validate(entry)


def test_refuses_a_topology_entry_with_a_one_element_pair():
    entry = _topology(parameters={"ratios": ((1,),), "term_count": 1})
    with pytest.raises(RegistryRefusal, match="hm.topology.synthetic-member: parameters do not fit"):
        RegistryValidator().validate(entry)


def test_refuses_a_topology_entry_with_boolean_terms():
    entry = _topology(parameters={"ratios": ((True, False),), "term_count": 1})
    with pytest.raises(RegistryRefusal, match="hm.topology.synthetic-member: parameters do not fit"):
        RegistryValidator().validate(entry)


def test_refuses_a_topology_entry_with_a_missing_parameter():
    entry = _topology(parameters={})
    with pytest.raises(RegistryRefusal, match="hm.topology.synthetic-member: parameters do not fit"):
        RegistryValidator().validate(entry)


def test_refuses_an_active_symbolic_compression_entry_through_load(tmp_path):
    payload = {
        "registry_version": 1,
        "entries": [
            {
                "id": "hm.topology.synthetic-compression",
                "topology_kind": "symbolic_compression",
                "version": 1,
                "invariants": [{"statement": DEFERRED_STATEMENT}],
                "layout_contract": "No layout of its own.",
                "operational_use": "active",
                "parameters": {},
                "source_passages": [
                    {
                        "work": "Synthetic work",
                        "part": "part I",
                        "edition_family": "Synthetic edition",
                        "pending_citation": True,
                    }
                ],
                "confidence": {"historical": "MEDIUM", "computational": "UNKNOWN"},
                "reviewed_by": "hm.reviewer.synthetic",
                "validation_status": "declared",
                "synthetic": False,
            }
        ],
    }
    path = tmp_path / "topologies.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="symbolic_compression must be declared deferred"):
        _load_registry(path, TopologyRecord)


def test_refuses_a_deferred_rotating_wheel_through_load(tmp_path):
    payload = {
        "registry_version": 1,
        "entries": [
            {
                "id": "hm.topology.synthetic-wheel",
                "topology_kind": "rotating_wheel",
                "version": 1,
                "invariants": [{"statement": DEFERRED_STATEMENT}],
                "layout_contract": "No layout of its own.",
                "operational_use": "deferred",
                "parameters": {"rings": [["a", "b"]]},
                "source_passages": [
                    {
                        "work": "Synthetic work",
                        "part": "part I",
                        "edition_family": "Synthetic edition",
                        "pending_citation": True,
                    }
                ],
                "confidence": {"historical": "MEDIUM", "computational": "UNKNOWN"},
                "reviewed_by": "hm.reviewer.synthetic",
                "validation_status": "declared",
                "synthetic": False,
            }
        ],
    }
    path = tmp_path / "topologies.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="admitted only for topology_kind='symbolic_compression'"):
        _load_registry(path, TopologyRecord)


def test_refuses_a_state_transition_matrix_row_that_does_not_sum_to_the_declared_row_sum_through_load(tmp_path):
    payload = {
        "registry_version": 1,
        "entries": [
            {
                "id": "hm.topology.synthetic-state-transition",
                "topology_kind": "state_transition_matrix",
                "version": 1,
                "invariants": _statements_json("state_transition_matrix"),
                "layout_contract": "No layout of its own.",
                "operational_use": "active",
                "parameters": {
                    "states": ["s1"],
                    "matrix": [[5]],
                    "row_rule": "rows_sum_to",
                    "row_sum": 6,
                },
                "source_passages": [
                    {
                        "work": "Synthetic work",
                        "part": "part I",
                        "edition_family": "Synthetic edition",
                        "pending_citation": True,
                    }
                ],
                "confidence": {"historical": "MEDIUM", "computational": "UNKNOWN"},
                "reviewed_by": "hm.reviewer.synthetic",
                "validation_status": "declared",
                "synthetic": False,
            }
        ],
    }
    path = tmp_path / "topologies.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="row_rule_satisfied: row does not sum to row_sum"):
        _load_registry(path, TopologyRecord)


# --- Registry, and _load_registry file-shape refusals ---------------------------------------------


def test_registry_by_id_refuses_an_unknown_id():
    registry = Registry(registry_version=1, entries=(_primitive(),))
    with pytest.raises(KeyError):
        registry.by_id("hm.primitive.does-not-exist")


def test_load_registry_refuses_a_file_that_cannot_be_read(tmp_path):
    missing = tmp_path / "missing.json"
    with pytest.raises(RegistryRefusal, match="could not be read"):
        _load_registry(missing, PrimitiveRecord)


def test_load_registry_refuses_invalid_json(tmp_path):
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json", encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="not valid JSON"):
        _load_registry(malformed, PrimitiveRecord)


def test_load_registry_refuses_pathologically_deep_nesting_by_name(tmp_path):
    """A file nested deeper than the parser can walk is refused naming the file, never escaped as a
    bare ``RecursionError``."""
    deep = tmp_path / "deep.json"
    depth = 100_000
    deep.write_text('{"registry_version": 1, "entries": ' + "[" * depth + "]" * depth + "}", encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="deep.json: registry file nesting too deep"):
        _load_registry(deep, PrimitiveRecord)


def test_load_registry_refuses_a_duplicate_json_key_by_name(tmp_path):
    """A JSON object naming the same key twice is refused, never reduced to its last value."""
    duplicated = tmp_path / "duplicated.json"
    duplicated.write_text('{"registry_version": 1, "registry_version": 2, "entries": []}', encoding="utf-8")
    with pytest.raises(
        RegistryRefusal, match="duplicated.json: registry file carries a duplicate key 'registry_version'"
    ):
        _load_registry(duplicated, PrimitiveRecord)


def test_load_registry_refuses_a_duplicate_json_key_inside_an_entry(tmp_path):
    entry = _primitive().model_dump_json(exclude_none=True)
    payload = '{"registry_version": 1, "entries": [' + entry[:-1] + ', "version": 2}]}'
    duplicated = tmp_path / "primitives.json"
    duplicated.write_text(payload, encoding="utf-8")
    with pytest.raises(
        RegistryRefusal, match="primitives.json: registry file carries a duplicate key 'version'"
    ):
        _load_registry(duplicated, PrimitiveRecord)


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"entries": []},
        {"registry_version": 1},
    ],
)
def test_load_registry_refuses_a_payload_missing_registry_version_or_entries(tmp_path, payload):
    path = tmp_path / "shape.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="registry_version and entries"):
        _load_registry(path, PrimitiveRecord)


@pytest.mark.parametrize("version", [0, -1, 1.5, "1", True, 2**53])
def test_load_registry_refuses_a_registry_version_outside_the_bounded_integers(tmp_path, version):
    path = tmp_path / "primitives.json"
    path.write_text(json.dumps({"registry_version": version, "entries": []}), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="registry_version must be an integer"):
        _load_registry(path, PrimitiveRecord)


def test_load_registry_refuses_entries_that_are_not_a_list(tmp_path):
    path = tmp_path / "primitives.json"
    path.write_text(json.dumps({"registry_version": 1, "entries": {}}), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="entries must be a list"):
        _load_registry(path, PrimitiveRecord)


def test_load_registry_refuses_an_extra_top_level_key(tmp_path):
    path = tmp_path / "primitives.json"
    path.write_text(json.dumps({"registry_version": 1, "entries": [], "extra": True}), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="top-level key"):
        _load_registry(path, PrimitiveRecord)


def test_load_registry_refuses_a_file_that_is_not_valid_utf8(tmp_path):
    path = tmp_path / "primitives.json"
    path.write_bytes(b"\xff\xfe\x00\x01not utf-8")
    with pytest.raises(RegistryRefusal, match="could not be read"):
        _load_registry(path, PrimitiveRecord)


def test_load_registry_refuses_an_operator_limit_keyed_outside_the_parameter_name_pattern(tmp_path):
    """A limit key is a parameter name: a path-shaped key, assembled in memory, is refused at entry
    construction naming the file and the entry."""
    payload = json.loads(_operator().model_dump_json(exclude_none=True))
    payload["limits"] = {chr(47) + "tmp" + chr(47) + "letters": 9}
    path = tmp_path / "operators.json"
    path.write_text(json.dumps({"registry_version": 1, "entries": [payload]}), encoding="utf-8")
    with pytest.raises(
        RegistryRefusal,
        match="operators.json: entry 'hm.operator.synthetic.set.member' could not be constructed",
    ):
        _load_registry(path, OperatorRecord)


def test_load_registry_refuses_an_entry_that_cannot_be_constructed(tmp_path):
    """The ``model_validate_json`` branch inside ``_load_registry``'s loop: a malformed entry raises a
    bare ``ValidationError`` unless the loop wraps it, naming the file and the entry."""
    payload = {"registry_version": 1, "entries": [{"id": "hm.primitive.synthetic.set.member"}]}
    path = tmp_path / "primitives.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="could not be constructed"):
        _load_registry(path, PrimitiveRecord)


def test_refuses_a_synthetic_set_value_that_merely_contains_tier0_as_a_substring():
    """``xtier0.foo`` is refused exactly like any other non-``tier0.`` set: the rule is a prefix
    check, not a substring search."""
    entry = _primitive(
        id="hm.primitive.xtier0.foo.member",
        source_passages=(),
        synthetic=True,
        primitive_set="xtier0.foo",
    )
    with pytest.raises(RegistryRefusal, match="tier0"):
        RegistryValidator().validate(entry)


_SYNTHETIC_TOPOLOGY_SOURCE = [
    {
        "work": "Synthetic work",
        "part": "part I",
        "edition_family": "Synthetic edition",
        "pending_citation": True,
    }
]


def test_load_registry_refuses_a_topology_whose_parameters_do_not_fit(tmp_path):
    payload = {
        "registry_version": 1,
        "entries": [
            {
                "id": "hm.topology.synthetic-member",
                "topology_kind": "harmonic_ratio",
                "version": 1,
                "invariants": _statements_json("harmonic_ratio"),
                "layout_contract": "Layout is not part of this topology.",
                "operational_use": "active",
                "parameters": {"ratios": [["a", "b"]], "term_count": 1},
                "source_passages": _SYNTHETIC_TOPOLOGY_SOURCE,
                "confidence": {"historical": "MEDIUM", "computational": "HIGH"},
                "reviewed_by": "hm.reviewer.synthetic",
                "validation_status": "declared",
                "synthetic": False,
            }
        ],
    }
    path = tmp_path / "topologies.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RegistryRefusal, match="parameters do not fit"):
        _load_registry(path, TopologyRecord)


def test_load_registry_accepts_a_deferred_topology_through_load(tmp_path):
    payload = {
        "registry_version": 1,
        "entries": [
            {
                "id": "hm.topology.synthetic-compression",
                "topology_kind": "symbolic_compression",
                "version": 1,
                "invariants": [{"statement": DEFERRED_STATEMENT}],
                "layout_contract": "No layout of its own.",
                "operational_use": "deferred",
                "parameters": {},
                "source_passages": _SYNTHETIC_TOPOLOGY_SOURCE,
                "confidence": {"historical": "MEDIUM", "computational": "UNKNOWN"},
                "reviewed_by": "hm.reviewer.synthetic",
                "validation_status": "declared",
                "synthetic": False,
            }
        ],
    }
    path = tmp_path / "topologies.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    registry = _load_registry(path, TopologyRecord)
    assert registry.entries[0].operational_use == "deferred"
