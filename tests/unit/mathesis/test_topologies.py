"""Every topology class: baseline shape sanity refused at construction (through ``Parameters``), and
every declared check independently passing a good instance and refusing a violating one, by check id."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from holomind.mathesis.topologies import (
    TOPOLOGY_CLASSES,
    CorrespondenceNetwork,
    GenerativeAlphabet,
    HarmonicRatio,
    HierarchicalTree,
    HolographicNetwork,
    MusicalTable,
    RelationalWheel,
    RotatingWheel,
    StateTransitionMatrix,
    SymbolicCompression,
    SymbolicMemory,
    Topology,
    TopologyInvariantError,
)


def test_topology_classes_cover_every_declared_kind():
    assert set(TOPOLOGY_CLASSES) == {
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
    }


def test_topology_classes_are_keyed_by_their_own_kind():
    for key, cls in TOPOLOGY_CLASSES.items():
        assert cls.kind == key


def test_supported_checks_equal_the_check_table_keys_in_order_for_every_class():
    for kind, cls in TOPOLOGY_CLASSES.items():
        assert list(cls.SUPPORTED_CHECKS) == list(cls._check_table()), kind


def test_check_table_is_abstract_on_the_base_and_a_class_without_one_cannot_be_built():
    assert "_check_table" in Topology.__abstractmethods__

    class Unfinished(Topology):
        kind = "harmonic_ratio"

        @classmethod
        def check_invariants(cls, instance, checks=None):
            return None

    with pytest.raises(TypeError, match="_check_table"):
        Unfinished()


# --- Every identifier collection a topology treats as a set refuses a repeated member --------------
#
# One repeated member per collection, everything else admitted, refused at the ``Parameters``
# boundary naming the field and the member.

REPEATED_MEMBER_CASES: dict[tuple[str, str], tuple[dict[str, object], str]] = {
    ("rotating_wheel", "rings[1]"): (
        {"rings": (("a", "b"), ("a", "a")), "ring_count": 2, "same_members": ("a", "b")},
        "a",
    ),
    ("rotating_wheel", "same_members"): (
        {"rings": (("a", "b"),), "ring_count": 1, "same_members": ("a", "b", "b")},
        "b",
    ),
    ("relational_wheel", "members"): ({"members": ("a", "b", "a"), "member_count": 3}, "a"),
    ("hierarchical_tree", "nodes"): ({"nodes": ("r", "a", "r"), "root": "r", "parents": (("a", "r"),)}, "r"),
    ("state_transition_matrix", "states"): (
        {"states": ("s1", "s2", "s1"), "matrix": ((1, 0, 0), (0, 1, 0), (0, 0, 1))},
        "s1",
    ),
    ("generative_alphabet", "alphabet"): ({"alphabet": ("a", "b", "a")}, "a"),
    ("symbolic_memory", "loci"): ({"loci": (("l1", "entry"), ("l1", "door"))}, "l1"),
    ("correspondence_network", "left"): ({"left": ("a", "a"), "right": ("x",)}, "a"),
    ("correspondence_network", "right"): ({"left": ("a",), "right": ("x", "y", "x")}, "x"),
    ("musical_table", "rows"): (
        {"rows": ("r1", "r1"), "columns": ("c1",), "cells": (((3, 2),), ((4, 3),))},
        "r1",
    ),
    ("musical_table", "columns"): (
        {"rows": ("r1",), "columns": ("c1", "c2", "c1"), "cells": (((3, 2), (4, 3), (5, 4)),)},
        "c1",
    ),
    ("holographic_network", "source_set"): ({"source_set": ("a", "b", "a"), "nodes": ()}, "a"),
    ("holographic_network", "nodes"): (
        {"source_set": ("a", "b"), "nodes": (("n", ("a",), "part"), ("n", ("b",), "part"))},
        "n",
    ),
    ("holographic_network", "nodes[0] projection"): (
        {"source_set": ("a", "b"), "nodes": (("n", ("a", "a"), "part"),)},
        "a",
    ),
}


def test_repeated_member_cases_cover_every_identifier_set_of_every_operational_kind():
    assert {kind for kind, _field in REPEATED_MEMBER_CASES} == set(TOPOLOGY_CLASSES) - {
        "harmonic_ratio",
        "symbolic_compression",
    }


@pytest.mark.parametrize(("kind", "field_label"), sorted(REPEATED_MEMBER_CASES))
def test_every_identifier_set_refuses_a_repeated_member_naming_the_field_and_the_member(
    kind: str, field_label: str
):
    parameters, member = REPEATED_MEMBER_CASES[(kind, field_label)]
    with pytest.raises(ValidationError, match=f"{kind} {re.escape(field_label)} repeats {member!r}"):
        TOPOLOGY_CLASSES[kind].Parameters.model_validate(parameters)


@pytest.mark.parametrize(("kind", "field_label"), sorted(REPEATED_MEMBER_CASES))
def test_every_repeated_member_case_is_admitted_once_the_repeat_is_removed(kind: str, field_label: str):
    """The repeated member is the only defect of each case: the same parameters with the repeat
    dropped (and a dependent cell row or matrix row with it) are admitted."""
    parameters, _member = REPEATED_MEMBER_CASES[(kind, field_label)]
    repaired = {**parameters}
    if field_label == "rings[1]":
        repaired["rings"] = (("a", "b"), ("b", "a"))
    elif field_label == "same_members":
        repaired["same_members"] = ("a", "b")
    elif field_label == "nodes[0] projection":
        repaired["nodes"] = (("n", ("a",), "part"),)
    elif kind == "holographic_network" and field_label == "nodes":
        repaired["nodes"] = (("n", ("a",), "part"), ("m", ("b",), "part"))
    elif kind == "symbolic_memory":
        repaired["loci"] = (("l1", "entry"), ("l2", "door"))
    elif kind == "state_transition_matrix":
        repaired["states"] = ("s1", "s2")
        repaired["matrix"] = ((1, 0), (0, 1))
    elif kind == "musical_table" and field_label == "rows":
        repaired["rows"] = ("r1",)
        repaired["cells"] = (((3, 2),),)
    elif kind == "musical_table":
        repaired["columns"] = ("c1", "c2")
        repaired["cells"] = (((3, 2), (4, 3)),)
    elif kind == "relational_wheel":
        repaired["members"] = ("a", "b")
        repaired["member_count"] = 2
    else:
        collection = tuple(parameters[field_label])
        repaired[field_label] = tuple(dict.fromkeys(collection))
    TOPOLOGY_CLASSES[kind].Parameters.model_validate(repaired)


def test_every_canonical_statement_is_one_non_empty_sentence():
    for kind, cls in TOPOLOGY_CLASSES.items():
        for check, statement in cls.SUPPORTED_CHECKS.items():
            assert statement and statement == statement.strip(), (kind, check)
            assert statement.endswith(".") and statement.count(".") == 1, (kind, check)


def test_check_invariants_defaults_to_every_supported_check_in_order(monkeypatch):
    ran: list[str] = []
    table = {
        check: (lambda instance, check=check: ran.append(check)) for check in HarmonicRatio.SUPPORTED_CHECKS
    }
    monkeypatch.setattr(HarmonicRatio, "_check_table", classmethod(lambda cls: table))
    HarmonicRatio.check_invariants(HarmonicRatio(ratios=((3, 2),)))
    assert ran == list(HarmonicRatio.SUPPORTED_CHECKS)


def test_check_invariants_refuses_an_undeclared_check_id():
    good = HarmonicRatio(ratios=((3, 2),))
    with pytest.raises(TopologyInvariantError, match="unknown check id"):
        HarmonicRatio.check_invariants(good, checks=("not_a_real_check",))


# --- harmonic_ratio ---------------------------------------------------------------------------------


def test_harmonic_ratio_parameters_refuses_an_empty_ratio_list():
    with pytest.raises(ValidationError):
        HarmonicRatio.Parameters(ratios=())


def test_harmonic_ratio_positive_terms_passes_and_refuses():
    HarmonicRatio.check_invariants(HarmonicRatio(ratios=((3, 2), (4, 3))), checks=("positive_terms",))
    bad = HarmonicRatio(ratios=((3, 2), (0, 1)))
    with pytest.raises(TopologyInvariantError, match="positive_terms"):
        HarmonicRatio.check_invariants(bad, checks=("positive_terms",))


def test_harmonic_ratio_reduced_passes_and_refuses():
    HarmonicRatio.check_invariants(HarmonicRatio(ratios=((3, 2),)), checks=("reduced",))
    bad = HarmonicRatio(ratios=((6, 4),))
    with pytest.raises(TopologyInvariantError, match="reduced"):
        HarmonicRatio.check_invariants(bad, checks=("reduced",))


def test_harmonic_ratio_term_count_passes_and_refuses():
    good = HarmonicRatio(ratios=((3, 2), (4, 3)), term_count=2)
    HarmonicRatio.check_invariants(good, checks=("term_count",))
    bad = HarmonicRatio(ratios=((3, 2), (4, 3)), term_count=3)
    with pytest.raises(TopologyInvariantError, match="term_count"):
        HarmonicRatio.check_invariants(bad, checks=("term_count",))


def test_harmonic_ratio_parameters_refuses_a_ratio_term_beyond_the_safe_integer_maximum():
    with pytest.raises(ValidationError):
        HarmonicRatio.Parameters(ratios=((2**70, 1),))


def test_harmonic_ratio_rank_by_ratio_refuses_a_non_positive_term():
    with pytest.raises(TopologyInvariantError, match="strictly positive"):
        HarmonicRatio.rank_by_ratio(((3, 2), (0, 1)))
    with pytest.raises(TopologyInvariantError, match="strictly positive"):
        HarmonicRatio.rank_by_ratio(((3, -2),))


def test_harmonic_ratio_rank_by_ratio_is_stable_for_equal_magnitudes():
    # 6:4 and 3:2 are the same magnitude: the given order survives, nothing is reduced or merged.
    assert HarmonicRatio.rank_by_ratio(((6, 4), (2, 1), (3, 2))) == ((6, 4), (3, 2), (2, 1))
    assert HarmonicRatio.rank_by_ratio(((3, 2), (2, 1), (6, 4))) == ((3, 2), (6, 4), (2, 1))


def test_harmonic_ratio_rank_by_ratio_orders_by_cross_multiplication_not_by_float_quotient():
    # These two differ only beyond double precision: 2**53 + 1 over 2**53 sorts strictly after 1:1.
    huge = 2**53
    assert HarmonicRatio.rank_by_ratio(((huge + 1, huge), (1, 1))) == ((1, 1), (huge + 1, huge))


def test_harmonic_ratio_rank_by_ratio_of_nothing_is_empty():
    assert HarmonicRatio.rank_by_ratio(()) == ()


def test_harmonic_ratio_reduce_compose_interval_refuse_a_non_positive_term():
    # Exactly zero, not merely negative: the guard is "<= 0", so this value alone tells apart a
    # mutant that flips the comparison to "< 0" (which would wrongly admit zero).
    with pytest.raises(TopologyInvariantError, match="strictly positive"):
        HarmonicRatio.reduce((0, 1))
    with pytest.raises(TopologyInvariantError, match="strictly positive"):
        HarmonicRatio.compose((0, 1), (3, 2))
    with pytest.raises(TopologyInvariantError, match="strictly positive"):
        HarmonicRatio.interval_between((3, 2), (0, 1))


# --- rotating_wheel ----------------------------------------------------------------------------------


def test_rotating_wheel_parameters_refuses_an_empty_ring_list():
    with pytest.raises(ValidationError):
        RotatingWheel.Parameters(rings=())


def test_rotating_wheel_equal_ring_lengths_passes_and_refuses():
    good = RotatingWheel(rings=(("a", "b", "c"), ("1", "2", "3")))
    RotatingWheel.check_invariants(good, checks=("equal_ring_lengths",))
    bad = RotatingWheel(rings=(("a", "b", "c"), ("1", "2")))
    with pytest.raises(TopologyInvariantError, match="equal_ring_lengths"):
        RotatingWheel.check_invariants(bad, checks=("equal_ring_lengths",))


def test_rotating_wheel_same_members_passes_and_refuses():
    good = RotatingWheel(rings=(("a", "b"), ("a", "b")), same_members=("a", "b"))
    RotatingWheel.check_invariants(good, checks=("same_members",))
    bad = RotatingWheel(rings=(("a", "b"), ("a", "c")), same_members=("a", "b"))
    with pytest.raises(TopologyInvariantError, match="same_members"):
        RotatingWheel.check_invariants(bad, checks=("same_members",))


def test_rotating_wheel_same_members_refuses_a_declared_member_set_that_repeats_a_member():
    """The statement speaks of the declared member set: a declaration repeating a member is refused
    by the check itself, not only at the parameter boundary."""
    repeated = RotatingWheel(rings=(("a", "b"), ("a", "b")), same_members=("a", "b", "a"))
    with pytest.raises(
        TopologyInvariantError, match="rotating_wheel.same_members: the declared member set repeats 'a'"
    ):
        RotatingWheel.check_invariants(repeated, checks=("same_members",))


def test_rotating_wheel_same_members_refuses_an_undeclared_member_set():
    no_declaration = RotatingWheel(rings=(("a", "b"),))
    with pytest.raises(TopologyInvariantError, match="same_members"):
        RotatingWheel.check_invariants(no_declaration, checks=("same_members",))


def test_rotating_wheel_unique_positions_passes_and_refuses_a_repeated_member_on_a_ring():
    good = RotatingWheel(rings=(("a", "b", "c"), ("c", "a", "b")))
    RotatingWheel.check_invariants(good, checks=("unique_positions",))
    bad = RotatingWheel(rings=(("a", "b", "c"), ("a", "a", "b")))
    with pytest.raises(
        TopologyInvariantError,
        match="rotating_wheel.unique_positions: every ring must list each member exactly once",
    ):
        RotatingWheel.check_invariants(bad, checks=("unique_positions",))


def test_rotating_wheel_same_members_alone_admits_a_repeated_member_that_unique_positions_refuses():
    """The set-semantics check and the multiplicity check are distinct: a ring repeating a member
    still carries the declared member set, and only ``unique_positions`` refuses it."""
    repeated = RotatingWheel(rings=(("a", "b"), ("a", "a", "b")), same_members=("a", "b"))
    RotatingWheel.check_invariants(repeated, checks=("same_members",))
    with pytest.raises(TopologyInvariantError, match="unique_positions"):
        RotatingWheel.check_invariants(repeated, checks=("same_members", "unique_positions"))


def test_rotating_wheel_supported_checks_are_in_the_class_order():
    assert list(RotatingWheel.SUPPORTED_CHECKS) == [
        "equal_ring_lengths",
        "same_members",
        "unique_positions",
        "min_positions",
        "ring_count",
    ]


def test_rotating_wheel_min_positions_passes_at_the_minimum_of_two_and_refuses_one():
    # Exactly two, not merely "more than one": the invariant is "< 2", so this value alone tells
    # apart a mutant that flips the comparison to "<= 2" (which would wrongly refuse it).
    good = RotatingWheel(rings=(("a", "b"),))
    RotatingWheel.check_invariants(good, checks=("min_positions",))
    bad = RotatingWheel(rings=(("a",),))
    with pytest.raises(TopologyInvariantError, match="min_positions"):
        RotatingWheel.check_invariants(bad, checks=("min_positions",))


def test_rotating_wheel_ring_count_passes_and_refuses():
    good = RotatingWheel(rings=(("a", "b"), ("c", "d")), ring_count=2)
    RotatingWheel.check_invariants(good, checks=("ring_count",))
    bad = RotatingWheel(rings=(("a", "b"), ("c", "d")), ring_count=3)
    with pytest.raises(TopologyInvariantError, match="ring_count"):
        RotatingWheel.check_invariants(bad, checks=("ring_count",))


def test_rotating_wheel_rotate_is_an_index_permutation():
    wheel = RotatingWheel(rings=(("a", "b", "c"),))
    assert wheel.rotate(0, 1) == (1, 2, 0)
    assert sorted(wheel.rotate(0, 1)) == [0, 1, 2]


def test_rotating_wheel_rotate_refuses_an_empty_ring():
    wheel = RotatingWheel(rings=((),))
    with pytest.raises(TopologyInvariantError, match="cannot rotate an empty ring"):
        wheel.rotate(0, 1)


def test_rotating_wheel_rotate_refuses_a_ring_index_out_of_range():
    wheel = RotatingWheel(rings=(("a", "b"),))
    with pytest.raises(TopologyInvariantError, match="out of range"):
        wheel.rotate(5, 1)
    with pytest.raises(TopologyInvariantError, match="out of range"):
        wheel.rotate(-1, 1)


# --- musical_table -------------------------------------------------------------------------------


def test_musical_table_parameters_refuses_an_empty_row_or_column_set():
    with pytest.raises(ValidationError):
        MusicalTable.Parameters(rows=(), columns=("c1",), cells=())


def test_musical_table_rectangular_passes_and_refuses():
    good = MusicalTable(rows=("r1",), columns=("c1", "c2"), cells=(((3, 2), (4, 3)),))
    MusicalTable.check_invariants(good, checks=("rectangular",))
    bad = MusicalTable(rows=("r1", "r2"), columns=("c1",), cells=(((3, 2),),))
    with pytest.raises(TopologyInvariantError, match="rectangular"):
        MusicalTable.check_invariants(bad, checks=("rectangular",))


def test_musical_table_rectangular_refuses_a_row_with_the_wrong_number_of_cells():
    """One cell row per declared row (2 of 2), but the second row carries one cell for two columns:
    the per-row branch, distinct from a missing row."""
    bad = MusicalTable(rows=("r1", "r2"), columns=("c1", "c2"), cells=(((3, 2), (4, 3)), ((3, 2),)))
    with pytest.raises(
        TopologyInvariantError,
        match="musical_table.rectangular: every row must have one cell per declared column",
    ):
        MusicalTable.check_invariants(bad, checks=("rectangular",))


def test_musical_table_rectangular_refuses_a_repeated_row_or_column_header():
    """One cell row per declared row: a declared row (or column) repeated is refused by the check
    itself, so the statement's "per declared row" is enforced, not only at the parameter boundary."""
    repeated_row = MusicalTable(rows=("r1", "r1"), columns=("c1",), cells=(((3, 2),), ((4, 3),)))
    with pytest.raises(
        TopologyInvariantError, match="musical_table.rectangular: the declared rows repeat 'r1'"
    ):
        MusicalTable.check_invariants(repeated_row, checks=("rectangular",))
    repeated_column = MusicalTable(rows=("r1",), columns=("c1", "c1"), cells=(((3, 2), (4, 3)),))
    with pytest.raises(
        TopologyInvariantError, match="musical_table.rectangular: the declared columns repeat 'c1'"
    ):
        MusicalTable.check_invariants(repeated_column, checks=("rectangular",))


def test_musical_table_reduced_cells_passes_and_refuses_an_unreduced_cell():
    good = MusicalTable(rows=("r1",), columns=("c1",), cells=(((3, 2),),))
    MusicalTable.check_invariants(good, checks=("reduced_cells",))
    bad = MusicalTable(rows=("r1",), columns=("c1", "c2"), cells=(((6, 4), (4, 3)),))
    with pytest.raises(TopologyInvariantError, match="reduced_cells"):
        MusicalTable.check_invariants(bad, checks=("reduced_cells",))


def test_musical_table_reduced_cells_refuses_a_zero_valued_cell_term():
    # Exactly zero, not merely negative: the invariant is "<= 0", so this value alone tells apart a
    # mutant that flips the comparison to "< 0" (which would wrongly admit zero) from the real rule.
    bad = MusicalTable(rows=("r1",), columns=("c1",), cells=(((0, 1),),))
    with pytest.raises(TopologyInvariantError, match="reduced_cells"):
        MusicalTable.check_invariants(bad, checks=("reduced_cells",))


def test_musical_table_dimensions_refuses_a_repeated_row_or_column_header():
    """The declared number of rows and columns counts a set: a repeated header is refused by the
    check itself rather than counted twice."""
    repeated_row = MusicalTable(rows=("r1", "r1"), columns=("c1",), dimensions=(2, 1))
    with pytest.raises(
        TopologyInvariantError, match="musical_table.dimensions: the declared rows repeat 'r1'"
    ):
        MusicalTable.check_invariants(repeated_row, checks=("dimensions",))
    repeated_column = MusicalTable(rows=("r1",), columns=("c1", "c1"), dimensions=(1, 2))
    with pytest.raises(
        TopologyInvariantError, match="musical_table.dimensions: the declared columns repeat 'c1'"
    ):
        MusicalTable.check_invariants(repeated_column, checks=("dimensions",))


def test_musical_table_dimensions_passes_and_refuses():
    good = MusicalTable(rows=("r1", "r2"), columns=("c1", "c2"), dimensions=(2, 2))
    MusicalTable.check_invariants(good, checks=("dimensions",))
    # A 1x1 table refused under "dimensions" when the declared shape is 2x2.
    bad = MusicalTable(rows=("r1",), columns=("c1",), dimensions=(2, 2))
    with pytest.raises(TopologyInvariantError, match="dimensions"):
        MusicalTable.check_invariants(bad, checks=("dimensions",))


# --- relational_wheel ----------------------------------------------------------------------------


def test_relational_wheel_parameters_refuses_fewer_than_two_members():
    with pytest.raises(ValidationError):
        RelationalWheel.Parameters(members=("a",))


def test_relational_wheel_parameters_refuses_duplicate_members():
    with pytest.raises(ValidationError, match="relational_wheel members repeats 'a'"):
        RelationalWheel.Parameters(members=("a", "a", "b"))


def test_relational_wheel_one_operator_per_pair_and_member_count_refuse_a_repeated_member():
    """Both statements speak of the member set ("every pair of members", "the declared number of
    members"): a repeated member is refused by each check itself, by name."""
    repeated = RelationalWheel(members=("a", "b", "a"), relations=(("a", "b", "binds"),), member_count=3)
    with pytest.raises(
        TopologyInvariantError, match="relational_wheel.one_operator_per_pair: the member set repeats 'a'"
    ):
        RelationalWheel.check_invariants(repeated, checks=("one_operator_per_pair",))
    with pytest.raises(
        TopologyInvariantError, match="relational_wheel.member_count: the member set repeats 'a'"
    ):
        RelationalWheel.check_invariants(repeated, checks=("member_count",))


def test_relational_wheel_parameters_refuses_a_relation_endpoint_outside_the_members():
    with pytest.raises(ValidationError):
        RelationalWheel.Parameters(members=("a", "b"), relations=(("a", "c", "binds"),))


def test_relational_wheel_parameters_refuses_a_relation_with_identical_endpoints():
    with pytest.raises(ValidationError):
        RelationalWheel.Parameters(members=("a", "b"), relations=(("a", "a", "binds"),))


def test_relational_wheel_one_operator_per_pair_passes_and_refuses():
    good = RelationalWheel(
        members=("a", "b", "c"),
        relations=(("a", "b", "opposes"), ("a", "c", "mirrors"), ("b", "c", "binds")),
    )
    RelationalWheel.check_invariants(good, checks=("one_operator_per_pair",))
    bad = RelationalWheel(members=("a", "b", "c"), relations=(("a", "b", "opposes"),))
    with pytest.raises(TopologyInvariantError, match="one_operator_per_pair"):
        RelationalWheel.check_invariants(bad, checks=("one_operator_per_pair",))


def test_relational_wheel_one_operator_per_pair_refuses_a_duplicated_pair():
    bad = RelationalWheel(members=("a", "b"), relations=(("a", "b", "binds"), ("b", "a", "opposes")))
    with pytest.raises(TopologyInvariantError, match="one_operator_per_pair"):
        RelationalWheel.check_invariants(bad, checks=("one_operator_per_pair",))


def test_relational_wheel_declared_direction_passes_and_refuses():
    good_undirected = RelationalWheel(members=("a", "b"), relations=(("a", "b", "binds"),), directed=False)
    RelationalWheel.check_invariants(good_undirected, checks=("declared_direction",))
    bad_undirected = RelationalWheel(
        members=("a", "b"),
        relations=(("a", "b", "binds"), ("b", "a", "opposes")),
        directed=False,
    )
    with pytest.raises(TopologyInvariantError, match="declared_direction"):
        RelationalWheel.check_invariants(bad_undirected, checks=("declared_direction",))


def test_relational_wheel_declared_direction_admits_every_pair_in_both_orientations_when_directed():
    good_directed = RelationalWheel(
        members=("a", "b", "c"),
        relations=(
            ("a", "b", "binds"),
            ("b", "a", "opposes"),
            ("a", "c", "binds"),
            ("c", "a", "opposes"),
            ("b", "c", "binds"),
            ("c", "b", "opposes"),
        ),
        directed=True,
    )
    RelationalWheel.check_invariants(good_directed, checks=("declared_direction", "one_operator_per_pair"))
    bad_directed = RelationalWheel(members=("a", "b"), relations=(("a", "b", "binds"),), directed=True)
    with pytest.raises(TopologyInvariantError, match="declared_direction: a directed wheel requires every"):
        RelationalWheel.check_invariants(bad_directed, checks=("declared_direction",))


def test_relational_wheel_declared_direction_refuses_a_directed_wheel_with_one_unreciprocated_pair():
    """One pair in both orientations and one in a single orientation: every declared pair must be
    reciprocated, not merely some."""
    bad = RelationalWheel(
        members=("a", "b", "c"),
        relations=(("a", "b", "binds"), ("b", "a", "opposes"), ("a", "c", "binds")),
        directed=True,
    )
    with pytest.raises(
        TopologyInvariantError,
        match="relational_wheel.declared_direction: a directed wheel requires every declared pair in "
        "both orientations",
    ):
        RelationalWheel.check_invariants(bad, checks=("declared_direction",))


def test_relational_wheel_declared_direction_refuses_an_undirected_wheel_with_one_reciprocated_pair():
    """Two single-orientation pairs and one reciprocated pair: no declared pair may be reciprocated."""
    bad = RelationalWheel(
        members=("a", "b", "c"),
        relations=(("a", "b", "binds"), ("a", "c", "binds"), ("b", "c", "binds"), ("c", "b", "opposes")),
        directed=False,
    )
    with pytest.raises(
        TopologyInvariantError,
        match="relational_wheel.declared_direction: an undirected wheel refuses a pair declared in both "
        "orientations",
    ):
        RelationalWheel.check_invariants(bad, checks=("declared_direction",))


def test_relational_wheel_declared_direction_admits_an_undirected_wheel_with_no_reciprocated_pair():
    good = RelationalWheel(
        members=("a", "b", "c"),
        relations=(("a", "b", "binds"), ("a", "c", "binds"), ("b", "c", "binds")),
        directed=False,
    )
    RelationalWheel.check_invariants(good, checks=("declared_direction", "one_operator_per_pair"))


def test_relational_wheel_declared_direction_canonical_statement_says_exactly_what_the_check_does():
    assert RelationalWheel.SUPPORTED_CHECKS["declared_direction"] == (
        "Every declared pair appears in both orientations when the wheel is directed, and no declared "
        "pair does when it is not."
    )


def test_relational_wheel_member_count_passes_and_refuses():
    good = RelationalWheel(members=("a", "b"), member_count=2)
    RelationalWheel.check_invariants(good, checks=("member_count",))
    bad = RelationalWheel(members=("a", "b"), member_count=3)
    with pytest.raises(TopologyInvariantError, match="member_count"):
        RelationalWheel.check_invariants(bad, checks=("member_count",))


# --- hierarchical_tree ---------------------------------------------------------------------------


def test_hierarchical_tree_parameters_refuses_an_empty_node_set():
    with pytest.raises(ValidationError):
        HierarchicalTree.Parameters(nodes=(), root="")


def test_hierarchical_tree_parameters_refuses_a_missing_root():
    with pytest.raises(ValidationError):
        HierarchicalTree.Parameters(nodes=("a", "b"))


def test_hierarchical_tree_parameters_refuses_duplicate_nodes():
    with pytest.raises(ValidationError, match="hierarchical_tree nodes repeats 'root'"):
        HierarchicalTree.Parameters(nodes=("root", "root"), root="root")


def test_hierarchical_tree_parameters_refuses_a_root_not_among_the_declared_nodes():
    with pytest.raises(ValidationError):
        HierarchicalTree.Parameters(nodes=("a", "b"), root="c")


def test_hierarchical_tree_parameters_refuses_a_parent_edge_for_the_root():
    with pytest.raises(ValidationError):
        HierarchicalTree.Parameters(nodes=("root", "a"), root="root", parents=(("root", "a"),))


def test_hierarchical_tree_parameters_refuses_a_parent_edge_to_an_undeclared_node():
    with pytest.raises(ValidationError):
        HierarchicalTree.Parameters(nodes=("root", "a"), root="root", parents=(("a", "ghost"),))


def test_hierarchical_tree_single_root_passes_and_refuses():
    good = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("b", "root")))
    HierarchicalTree.check_invariants(good, checks=("single_root",))
    orphaned = HierarchicalTree(nodes=("root", "a", "orphan"), root="root", parents=(("a", "root"),))
    with pytest.raises(TopologyInvariantError, match="single_root"):
        HierarchicalTree.check_invariants(orphaned, checks=("single_root",))


def test_hierarchical_tree_single_parent_passes_and_refuses_a_node_with_two_parents():
    good = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("b", "a")))
    HierarchicalTree.check_invariants(good, checks=("single_parent",))
    bad = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("a", "b")))
    with pytest.raises(TopologyInvariantError, match="single_parent: node 'a' has 2 parents"):
        HierarchicalTree.check_invariants(bad, checks=("single_parent",))


def test_hierarchical_tree_single_parent_refuses_the_same_edge_declared_twice():
    bad = HierarchicalTree(nodes=("root", "a"), root="root", parents=(("a", "root"), ("a", "root")))
    with pytest.raises(TopologyInvariantError, match="single_parent: node 'a' has 2 parents"):
        HierarchicalTree.check_invariants(bad, checks=("single_parent",))


def test_hierarchical_tree_duplicate_child_edge_is_refused_by_single_parent_and_by_acyclic():
    """``(("a", "b"), ("a", "root"), ("b", "a"))``: collapsing the relation into a dictionary would
    keep only ``a -> root`` and hide the ``a -> b -> a`` cycle; the relation itself refuses twice."""
    relation = HierarchicalTree(
        nodes=("root", "a", "b"), root="root", parents=(("a", "b"), ("a", "root"), ("b", "a"))
    )
    with pytest.raises(TopologyInvariantError, match="single_parent"):
        HierarchicalTree.check_invariants(relation, checks=("single_parent",))
    with pytest.raises(TopologyInvariantError, match="acyclic"):
        HierarchicalTree.check_invariants(relation, checks=("acyclic",))
    with pytest.raises(TopologyInvariantError, match="acyclic"):
        HierarchicalTree.check_invariants(relation, checks=("acyclic", "single_parent"))


def test_hierarchical_tree_level_count_refuses_a_node_with_two_parents_rather_than_choosing_one():
    bad = HierarchicalTree(
        nodes=("root", "a", "b"),
        root="root",
        parents=(("a", "root"), ("b", "root"), ("b", "a")),
        level_count=1,
    )
    with pytest.raises(TopologyInvariantError, match="level_count: a node with more than one parent"):
        HierarchicalTree.check_invariants(bad, checks=("level_count",))


def test_hierarchical_tree_level_count_refuses_a_node_without_a_path_to_the_root():
    """A declared node with no parent edge that is not the root has no level: refused by name rather
    than counted as depth zero."""
    stranded = HierarchicalTree(
        nodes=("root", "a", "stranded"), root="root", parents=(("a", "root"),), level_count=1
    )
    with pytest.raises(
        TopologyInvariantError,
        match="hierarchical_tree.level_count: a node without a path to the root has no level",
    ):
        HierarchicalTree.check_invariants(stranded, checks=("level_count",))


def test_hierarchical_tree_level_count_alone_refuses_a_cyclic_parent_relation_without_looping():
    """``level_count`` called on its own, with no ``acyclic`` check run first: the walk from a node on
    the parent relation a -> b -> a never reaches the root and is refused by name rather than looping."""
    cyclic = HierarchicalTree(
        nodes=("root", "a", "b"), root="root", parents=(("a", "b"), ("b", "a")), level_count=1
    )
    with pytest.raises(
        TopologyInvariantError,
        match="hierarchical_tree.level_count: cannot compute the level of a cyclic node",
    ):
        HierarchicalTree.check_invariants(cyclic, checks=("level_count",))


def test_hierarchical_tree_acyclic_passes_and_refuses():
    good = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("b", "a")))
    HierarchicalTree.check_invariants(good, checks=("acyclic",))
    bad = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "b"), ("b", "a")))
    with pytest.raises(TopologyInvariantError, match="acyclic"):
        HierarchicalTree.check_invariants(bad, checks=("acyclic",))


def test_hierarchical_tree_all_reachable_passes_and_refuses():
    good = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("b", "root")))
    HierarchicalTree.check_invariants(good, checks=("all_reachable",))
    disconnected = HierarchicalTree(nodes=("root", "a", "b"), root="root", parents=(("a", "root"),))
    with pytest.raises(TopologyInvariantError, match="all_reachable"):
        HierarchicalTree.check_invariants(disconnected, checks=("all_reachable",))


def test_hierarchical_tree_level_count_passes_and_refuses():
    good = HierarchicalTree(
        nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("b", "a")), level_count=2
    )
    HierarchicalTree.check_invariants(good, checks=("level_count",))
    bad = HierarchicalTree(
        nodes=("root", "a", "b"), root="root", parents=(("a", "root"), ("b", "a")), level_count=1
    )
    with pytest.raises(TopologyInvariantError, match="level_count"):
        HierarchicalTree.check_invariants(bad, checks=("level_count",))


# --- state_transition_matrix ----------------------------------------------------------------------


def test_state_transition_matrix_non_empty_states_passes_and_refuses():
    good = StateTransitionMatrix(states=("s1",), matrix=((1,),))
    StateTransitionMatrix.check_invariants(good, checks=("non_empty_states",))
    bad = StateTransitionMatrix(states=(), matrix=())
    with pytest.raises(TopologyInvariantError, match="non_empty_states"):
        StateTransitionMatrix.check_invariants(bad, checks=("non_empty_states",))


def test_state_transition_matrix_square_matrix_passes_and_refuses():
    good = StateTransitionMatrix(states=("s1", "s2"), matrix=((1, 0), (0, 1)))
    StateTransitionMatrix.check_invariants(good, checks=("square_matrix",))
    bad = StateTransitionMatrix(states=("s1", "s2"), matrix=((1, 0),))
    with pytest.raises(TopologyInvariantError, match="square_matrix"):
        StateTransitionMatrix.check_invariants(bad, checks=("square_matrix",))


def test_state_transition_matrix_square_matrix_refuses_a_repeated_state():
    """One row per state and one column per state: a repeated state is refused by the check itself,
    so the statement's "per state" is enforced, not only at the parameter boundary."""
    repeated = StateTransitionMatrix(states=("s1", "s1"), matrix=((1, 0), (0, 1)))
    with pytest.raises(
        TopologyInvariantError, match="state_transition_matrix.square_matrix: the state set repeats 's1'"
    ):
        StateTransitionMatrix.check_invariants(repeated, checks=("square_matrix",))


def test_state_transition_matrix_square_matrix_refuses_a_non_square_row():
    # One row per state (2 of 2), but the second row itself is the wrong length: a distinct
    # violation from a missing row, and the only case that reaches the per-row length check.
    bad = StateTransitionMatrix(states=("s1", "s2"), matrix=((1, 0), (0, 1, 1)))
    with pytest.raises(TopologyInvariantError, match="square_matrix"):
        StateTransitionMatrix.check_invariants(bad, checks=("square_matrix",))


def test_state_transition_matrix_row_rule_satisfied_boolean_passes_and_refuses():
    good = StateTransitionMatrix(states=("s1", "s2"), matrix=((1, 0), (0, 1)), row_rule="boolean")
    StateTransitionMatrix.check_invariants(good, checks=("row_rule_satisfied",))
    bad = StateTransitionMatrix(states=("s1", "s2"), matrix=((2, 0), (0, 1)), row_rule="boolean")
    with pytest.raises(TopologyInvariantError, match="row_rule_satisfied"):
        StateTransitionMatrix.check_invariants(bad, checks=("row_rule_satisfied",))


def test_state_transition_matrix_row_rule_satisfied_rows_sum_to_passes_and_refuses():
    good = StateTransitionMatrix(states=("s1",), matrix=((5,),), row_rule="rows_sum_to", row_sum=5)
    StateTransitionMatrix.check_invariants(good, checks=("row_rule_satisfied",))
    missing_sum = StateTransitionMatrix(states=("s1",), matrix=((5,),), row_rule="rows_sum_to")
    with pytest.raises(
        TopologyInvariantError,
        match="state_transition_matrix.row_rule_satisfied: rows_sum_to requires a row_sum",
    ):
        StateTransitionMatrix.check_invariants(missing_sum, checks=("row_rule_satisfied",))
    wrong_sum = StateTransitionMatrix(states=("s1",), matrix=((3,),), row_rule="rows_sum_to", row_sum=5)
    with pytest.raises(TopologyInvariantError, match="row_rule_satisfied"):
        StateTransitionMatrix.check_invariants(wrong_sum, checks=("row_rule_satisfied",))


def test_state_transition_matrix_row_rule_satisfied_refuses_an_unknown_row_rule():
    bad = StateTransitionMatrix(states=("s1",), matrix=((1,),), row_rule="unknown_rule")
    with pytest.raises(TopologyInvariantError, match="row_rule_satisfied"):
        StateTransitionMatrix.check_invariants(bad, checks=("row_rule_satisfied",))


def test_state_transition_matrix_generate_doubles_from_the_two_lines():
    assert StateTransitionMatrix.generate(("0", "1"), 1) == ("0", "1")
    assert set(StateTransitionMatrix.generate(("0", "1"), 2)) == {"00", "01", "10", "11"}
    trigrams = StateTransitionMatrix.generate(("0", "1"), 3)
    assert len(trigrams) == 8
    assert set(trigrams) == {format(value, "03b") for value in range(8)}
    hexagrams = StateTransitionMatrix.generate(("0", "1"), 6)
    assert len(hexagrams) == 64
    assert len(set(hexagrams)) == 64


def test_state_transition_matrix_generate_is_deterministic_across_calls():
    assert StateTransitionMatrix.generate(("0", "1"), 4) == StateTransitionMatrix.generate(("0", "1"), 4)


def test_state_transition_matrix_generate_refuses_lines_that_are_not_exactly_two_distinct_values():
    with pytest.raises(TopologyInvariantError, match="requires exactly two distinct lines"):
        StateTransitionMatrix.generate(("0", "0"), 3)
    with pytest.raises(TopologyInvariantError, match="requires exactly two distinct lines"):
        StateTransitionMatrix.generate(("0", "1", "2"), 3)


def test_state_transition_matrix_generate_refuses_a_non_positive_figure_length():
    with pytest.raises(TopologyInvariantError, match="figure_length must be a positive integer"):
        StateTransitionMatrix.generate(("0", "1"), 0)
    with pytest.raises(TopologyInvariantError, match="figure_length must be a positive integer"):
        StateTransitionMatrix.generate(("0", "1"), True)


def test_state_transition_matrix_transition_changes_exactly_one_line():
    assert StateTransitionMatrix.transition(("0", "1"), "111111", 1) == "011111"
    assert StateTransitionMatrix.transition(("0", "1"), "111111", 6) == "111110"
    assert StateTransitionMatrix.transition(("0", "1"), "000000", 3) == "001000"


def test_state_transition_matrix_transition_is_its_own_inverse():
    changed = StateTransitionMatrix.transition(("0", "1"), "101", 2)
    assert StateTransitionMatrix.transition(("0", "1"), changed, 2) == "101"


def test_state_transition_matrix_transition_refuses_a_position_out_of_range():
    with pytest.raises(TopologyInvariantError, match="out of range"):
        StateTransitionMatrix.transition(("0", "1"), "111", 0)
    with pytest.raises(TopologyInvariantError, match="out of range"):
        StateTransitionMatrix.transition(("0", "1"), "111", 4)


def test_state_transition_matrix_transition_refuses_a_figure_character_outside_the_lines():
    with pytest.raises(TopologyInvariantError, match="is not one of"):
        StateTransitionMatrix.transition(("0", "1"), "1x1", 2)


@pytest.mark.parametrize("row_rule", ["unknown_rule", "Boolean", "BOOLEAN", " boolean ", "rows_sum_to\n"])
def test_state_transition_matrix_parameters_refuse_a_row_rule_outside_the_closed_vocabulary(row_rule: str):
    with pytest.raises(ValidationError):
        StateTransitionMatrix.Parameters(states=("s1",), matrix=((1,),), row_rule=row_rule)


def test_state_transition_matrix_parameters_admit_both_row_rules():
    assert StateTransitionMatrix.Parameters(states=("s1",), matrix=((1,),), row_rule="boolean").row_rule == (
        "boolean"
    )
    assert (
        StateTransitionMatrix.Parameters(
            states=("s1",), matrix=((1,),), row_rule="rows_sum_to", row_sum=1
        ).row_rule
        == "rows_sum_to"
    )


# --- generative_alphabet --------------------------------------------------------------------------


def test_generative_alphabet_non_empty_alphabet_passes_and_refuses():
    GenerativeAlphabet.check_invariants(GenerativeAlphabet(alphabet=("a",)), checks=("non_empty_alphabet",))
    with pytest.raises(TopologyInvariantError, match="non_empty_alphabet"):
        GenerativeAlphabet.check_invariants(GenerativeAlphabet(alphabet=()), checks=("non_empty_alphabet",))


def test_generative_alphabet_unique_symbols_passes_and_refuses():
    GenerativeAlphabet.check_invariants(GenerativeAlphabet(alphabet=("a", "b")), checks=("unique_symbols",))
    with pytest.raises(TopologyInvariantError, match="unique_symbols"):
        GenerativeAlphabet.check_invariants(
            GenerativeAlphabet(alphabet=("a", "a")), checks=("unique_symbols",)
        )


def test_generative_alphabet_rules_within_alphabet_passes_and_refuses():
    good = GenerativeAlphabet(alphabet=("a", "b"), rules=(("a", ("a", "b")),))
    GenerativeAlphabet.check_invariants(good, checks=("rules_within_alphabet",))
    bad_source = GenerativeAlphabet(alphabet=("a", "b"), rules=(("z", ("a",)),))
    with pytest.raises(TopologyInvariantError, match="rules_within_alphabet"):
        GenerativeAlphabet.check_invariants(bad_source, checks=("rules_within_alphabet",))
    bad_product = GenerativeAlphabet(alphabet=("a", "b"), rules=(("a", ("c",)),))
    with pytest.raises(TopologyInvariantError, match="rules_within_alphabet"):
        GenerativeAlphabet.check_invariants(bad_product, checks=("rules_within_alphabet",))


# --- symbolic_memory -----------------------------------------------------------------------------


def test_symbolic_memory_non_empty_loci_passes_and_refuses():
    SymbolicMemory.check_invariants(SymbolicMemory(loci=(("l1", "entry"),)), checks=("non_empty_loci",))
    with pytest.raises(TopologyInvariantError, match="non_empty_loci"):
        SymbolicMemory.check_invariants(SymbolicMemory(loci=()), checks=("non_empty_loci",))


def test_symbolic_memory_unique_addresses_passes_and_refuses():
    good = SymbolicMemory(loci=(("l1", "entry"), ("l2", "door")))
    SymbolicMemory.check_invariants(good, checks=("unique_addresses",))
    bad = SymbolicMemory(loci=(("l1", "entry"), ("l1", "door")))
    with pytest.raises(TopologyInvariantError, match="unique_addresses"):
        SymbolicMemory.check_invariants(bad, checks=("unique_addresses",))


def test_symbolic_memory_compose_joins_one_letter_per_ring_in_order():
    assert SymbolicMemory.compose(("A", "B", "C")) == "A-B-C"
    assert SymbolicMemory.compose(("A",)) == "A"


def test_symbolic_memory_compose_refuses_no_letters():
    with pytest.raises(TopologyInvariantError, match="requires at least one letter"):
        SymbolicMemory.compose(())


def test_symbolic_memory_place_in_locus_appends_a_new_address():
    loci = (("l1", "entry"),)
    placed = SymbolicMemory.place_in_locus(loci, "l2", "door")
    assert placed == (("l1", "entry"), ("l2", "door"))
    assert loci == (("l1", "entry"),)  # the input tuple is never mutated in place


def test_symbolic_memory_place_in_locus_refuses_an_occupied_address():
    loci = (("l1", "entry"),)
    with pytest.raises(TopologyInvariantError, match="address 'l1' is already occupied"):
        SymbolicMemory.place_in_locus(loci, "l1", "gate")


# --- correspondence_network ------------------------------------------------------------------------


def test_correspondence_network_non_empty_sides_passes_and_refuses():
    good = CorrespondenceNetwork(left=("a",), right=("x",))
    CorrespondenceNetwork.check_invariants(good, checks=("non_empty_sides",))
    bad = CorrespondenceNetwork(left=(), right=("x",))
    with pytest.raises(TopologyInvariantError, match="non_empty_sides"):
        CorrespondenceNetwork.check_invariants(bad, checks=("non_empty_sides",))


def test_correspondence_network_unique_within_side_passes_and_refuses():
    good = CorrespondenceNetwork(left=("a", "b"), right=("x", "y"))
    CorrespondenceNetwork.check_invariants(good, checks=("unique_within_side",))
    bad = CorrespondenceNetwork(left=("a", "a"), right=("x", "y"))
    with pytest.raises(TopologyInvariantError, match="unique_within_side"):
        CorrespondenceNetwork.check_invariants(bad, checks=("unique_within_side",))


def test_correspondence_network_disjoint_sides_passes_and_refuses():
    good = CorrespondenceNetwork(left=("a", "b"), right=("x", "y"))
    CorrespondenceNetwork.check_invariants(good, checks=("disjoint_sides",))
    bad = CorrespondenceNetwork(left=("a", "b"), right=("b", "c"))
    with pytest.raises(TopologyInvariantError, match="disjoint_sides"):
        CorrespondenceNetwork.check_invariants(bad, checks=("disjoint_sides",))


def test_correspondence_network_declared_endpoints_passes_and_refuses():
    good = CorrespondenceNetwork(left=("a", "b"), right=("x", "y"), correspondences=(("a", "x"), ("b", "y")))
    CorrespondenceNetwork.check_invariants(good, checks=("declared_endpoints",))
    bad_left = CorrespondenceNetwork(left=("a", "b"), right=("x", "y"), correspondences=(("z", "x"),))
    with pytest.raises(TopologyInvariantError, match="declared_endpoints"):
        CorrespondenceNetwork.check_invariants(bad_left, checks=("declared_endpoints",))
    bad_right = CorrespondenceNetwork(left=("a", "b"), right=("x", "y"), correspondences=(("a", "z"),))
    with pytest.raises(TopologyInvariantError, match="declared_endpoints"):
        CorrespondenceNetwork.check_invariants(bad_right, checks=("declared_endpoints",))


# --- holographic_network -------------------------------------------------------------------------


def test_holographic_network_non_empty_source_set_passes_and_refuses():
    good = HolographicNetwork(source_set=("a",), nodes=(("n", ("a",), "whole"),))
    HolographicNetwork.check_invariants(good, checks=("non_empty_source_set",))
    bad = HolographicNetwork(source_set=(), nodes=(("n", ("a",), "part"),))
    with pytest.raises(TopologyInvariantError, match="non_empty_source_set"):
        HolographicNetwork.check_invariants(bad, checks=("non_empty_source_set",))


def test_holographic_network_unique_source_set_passes_and_refuses():
    good = HolographicNetwork(source_set=("a", "b"), nodes=())
    HolographicNetwork.check_invariants(good, checks=("unique_source_set",))
    bad = HolographicNetwork(source_set=("a", "a"), nodes=())
    with pytest.raises(TopologyInvariantError, match="unique_source_set"):
        HolographicNetwork.check_invariants(bad, checks=("unique_source_set",))


def test_holographic_network_non_empty_nodes_passes_and_refuses():
    good = HolographicNetwork(source_set=("a", "b"), nodes=(("n", ("a",), "part"),))
    HolographicNetwork.check_invariants(good, checks=("non_empty_nodes",))
    bad = HolographicNetwork(source_set=("a", "b"), nodes=())
    with pytest.raises(TopologyInvariantError, match="non_empty_nodes"):
        HolographicNetwork.check_invariants(bad, checks=("non_empty_nodes",))


def test_holographic_network_valid_projections_passes_and_refuses():
    good = HolographicNetwork(
        source_set=("a", "b", "c"), nodes=(("whole", ("a", "b", "c"), "whole"), ("part", ("a",), "part"))
    )
    HolographicNetwork.check_invariants(good, checks=("valid_projections",))
    empty_projection = HolographicNetwork(source_set=("a", "b"), nodes=(("n", (), "part"),))
    with pytest.raises(TopologyInvariantError, match="valid_projections"):
        HolographicNetwork.check_invariants(empty_projection, checks=("valid_projections",))
    outside_source = HolographicNetwork(source_set=("a", "b"), nodes=(("n", ("z",), "part"),))
    with pytest.raises(TopologyInvariantError, match="valid_projections"):
        HolographicNetwork.check_invariants(outside_source, checks=("valid_projections",))
    whole_not_full = HolographicNetwork(source_set=("a", "b"), nodes=(("n", ("a",), "whole"),))
    with pytest.raises(TopologyInvariantError, match="valid_projections"):
        HolographicNetwork.check_invariants(whole_not_full, checks=("valid_projections",))
    part_is_full = HolographicNetwork(source_set=("a", "b"), nodes=(("n", ("a", "b"), "part"),))
    with pytest.raises(TopologyInvariantError, match="valid_projections"):
        HolographicNetwork.check_invariants(part_is_full, checks=("valid_projections",))
    bad_role = HolographicNetwork(source_set=("a", "b"), nodes=(("n", ("a",), "half"),))
    with pytest.raises(TopologyInvariantError, match="valid_projections"):
        HolographicNetwork.check_invariants(bad_role, checks=("valid_projections",))


def test_holographic_network_valid_projections_refuses_a_projection_repeating_a_member():
    """A projection is a subset of the source set: a member listed twice is refused by the check
    itself, by name, not silently collapsed by the set comparison."""
    repeated = HolographicNetwork(source_set=("a", "b"), nodes=(("n", ("a", "a"), "part"),))
    with pytest.raises(
        TopologyInvariantError, match="holographic_network.valid_projections: node projection repeats 'a'"
    ):
        HolographicNetwork.check_invariants(repeated, checks=("valid_projections",))


@pytest.mark.parametrize("role", ["half", "Part", "WHOLE", " part ", "whole\n"])
def test_holographic_network_parameters_refuse_a_node_role_outside_the_closed_vocabulary(role: str):
    with pytest.raises(ValidationError):
        HolographicNetwork.Parameters(source_set=("a", "b"), nodes=(("n", ("a",), role),))


def test_holographic_network_parameters_admit_both_node_roles():
    parameters = HolographicNetwork.Parameters(
        source_set=("a", "b"), nodes=(("p", ("a",), "part"), ("w", ("a", "b"), "whole"))
    )
    assert [role for _name, _projection, role in parameters.nodes] == ["part", "whole"]


# --- symbolic_compression --------------------------------------------------------------------------


def test_symbolic_compression_has_no_declared_checks():
    assert SymbolicCompression.SUPPORTED_CHECKS == {}
    assert SymbolicCompression._check_table() == {}


def test_symbolic_compression_is_deferred():
    instance = SymbolicCompression()
    with pytest.raises(NotImplementedError, match="deferred"):
        SymbolicCompression.check_invariants(instance)
