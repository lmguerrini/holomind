"""LullianCombinatoryLens: the Figure A principles and the Figure T operators, read through the
RotatingWheel and RelationalWheel topologies. A wheel is not a Lullian relation unless Figure T grounds
it (see the registry entry's ``interpretation_boundary``).
"""

from __future__ import annotations

from itertools import combinations

from ...domain.epistemic import Assertion
from ..interfaces import LensRecord
from ..lens_runtime import (
    LensActivation,
    LensExecutionPlan,
    LensProjection,
    OperatorResult,
    RankingFeature,
    build_layout,
    lens_owns_assertion,
    own_operator_ids,
    passage_locators_of,
    projection_derivation_key,
)
from ..lull import count_chambers
from ..registry import Registries
from ..topologies import RotatingWheel

_GENERATE_COMBINATIONS_ID = "hm.operator.lull.figure_t.generate-combinations"
_ROTATING_WHEEL_ID = "hm.topology.lull-rotating-wheel"


def _drawn_assertions(
    assertions: tuple[Assertion, ...], lens_record: LensRecord, registries: Registries
) -> tuple[Assertion, ...]:
    """The admitted assertions this lens actually draws on: those whose registry-shaped participants
    (see ``lens_owns_assertion``) all belong to its own primitive sets, operator sets or declared
    topologies -- a non-registry participant such as the Work an assertion was read from never excludes
    it."""
    return tuple(assertion for assertion in assertions if lens_owns_assertion(assertion, lens_record, registries))


def _drawn_letters(drawn: tuple[Assertion, ...], registries: Registries) -> tuple[str, ...]:
    """The registered ``lull.figure_a`` letters ``drawn`` actually touches, in the rotating wheel's
    own ring order (so a rotation below is meaningful, not an arbitrary sort)."""
    figure_a_ids = {entry.id for entry in registries.primitives if entry.primitive_set == "lull.figure_a"}
    touched_ids = {
        participant.entity_id
        for assertion in drawn
        for participant in assertion.participants
        if participant.entity_id in figure_a_ids
    }
    symbol_by_id = {entry.id: entry.symbol for entry in registries.primitives if entry.id in touched_ids}
    wheel = registries.topologies.by_id(_ROTATING_WHEEL_ID)
    ring: tuple[str, ...] = wheel.parameters["rings"][0]
    return tuple(letter for letter in ring if letter in set(symbol_by_id.values()))


def _rotated_ring(ring: tuple[str, ...], steps: int) -> tuple[str, ...]:
    """The ring's own members reordered by ``RotatingWheel.rotate``'s index permutation: the member at
    position ``i`` moves to position ``permutation[i]``."""
    wheel = RotatingWheel(rings=(ring,), ring_count=1, same_members=ring)
    permutation = wheel.rotate(0, steps)
    rotated: list[str | None] = [None] * len(ring)
    for index, new_position in enumerate(permutation):
        rotated[new_position] = ring[index]
    return tuple(rotated)  # type: ignore[arg-type]


def _generate_combinations_results(
    letters: tuple[str, ...], registries: Registries
) -> tuple[OperatorResult, ...]:
    """``generate-combinations`` over the seed's own drawn Figure A letters: every unordered pair, and
    every ``chamber_size``-combination read through the operator's own declared ``readings`` rotations
    of the full wheel ring (``RotatingWheel.rotate``) -- real execution, never a placeholder. Fewer than
    two drawn letters yields no pairs; fewer than ``chamber_size`` yields no chambers."""
    if len(letters) < 2:
        return ()
    operator = registries.operators.by_id(_GENERATE_COMBINATIONS_ID)
    chamber_size = operator.limits["chamber_size"]
    readings = operator.limits["readings"]
    wheel = registries.topologies.by_id(_ROTATING_WHEEL_ID)
    full_ring: tuple[str, ...] = wheel.parameters["rings"][0]
    position_of = {letter: index for index, letter in enumerate(full_ring)}

    pairs = tuple(sorted("".join(pair) for pair in combinations(letters, 2)))
    chambers: list[str] = []
    if len(letters) >= chamber_size:
        for combo in combinations(letters, chamber_size):
            positions = tuple(position_of[letter] for letter in combo)
            for reading in range(readings):
                rotated_ring = _rotated_ring(full_ring, reading)
                chambers.append("".join(rotated_ring[position] for position in positions))
    outputs = tuple(sorted({*pairs, *chambers}))
    if not outputs:
        return ()
    return (
        OperatorResult(operator_id=_GENERATE_COMBINATIONS_ID, inputs=letters, outputs=outputs),
    )


def _wheel_grounded_result(
    drawn: tuple[Assertion, ...], registries: Registries
) -> tuple[OperatorResult, ...]:
    """One ``generate-combinations`` ``OperatorResult`` of real chamber counting whenever a drawn
    assertion names the registered rotating wheel topology directly (``hm.topology.lull-rotating-wheel``
    itself as a participant, not merely a letter on it): the wheel's own first ring length and the
    operator's own declared ``chamber_size``/``readings`` limits feed ``mathesis.lull.count_chambers``,
    never a constant, so a different registered wheel or different declared limits change the count the
    same way. Independent of ``_generate_combinations_results`` above -- a seed may yield both, since
    they differ by ``inputs``."""
    if not any(
        participant.entity_id == _ROTATING_WHEEL_ID
        for assertion in drawn
        for participant in assertion.participants
    ):
        return ()
    operator = registries.operators.by_id(_GENERATE_COMBINATIONS_ID)
    chamber_size = operator.limits["chamber_size"]
    readings = operator.limits["readings"]
    wheel = registries.topologies.by_id(_ROTATING_WHEEL_ID)
    full_ring: tuple[str, ...] = wheel.parameters["rings"][0]
    letters = len(full_ring)
    triads, chambers = count_chambers(letters, chamber_size, readings)
    return (
        OperatorResult(
            operator_id=_GENERATE_COMBINATIONS_ID,
            inputs=(_ROTATING_WHEEL_ID, str(letters), str(chamber_size), str(readings)),
            outputs=(f"triads:{triads}", f"chambers:{chambers}"),
        ),
    )


def project(
    *,
    activation: LensActivation,
    plan: LensExecutionPlan,
    assertions: tuple[Assertion, ...],
    lens_record: LensRecord,
    registries: Registries,
) -> LensProjection:
    drawn = _drawn_assertions(assertions, lens_record, registries)
    relation_families = tuple(sorted({assertion.predicate.relation_family for assertion in drawn}))
    preferred_entities = tuple(
        sorted({participant.entity_id for assertion in drawn for participant in assertion.participants})
    )
    # Operators are read from each drawn assertion's own operator (registry id or declared name), never
    # inferred from a relation family shared with another tradition (see own_operator_ids): a Figure-A
    # assertion carrying a foreign operator names no Figure-T operator here, whatever family its
    # relation shares with one.
    operator_ids_by_assertion = {
        assertion.id: own_operator_ids(assertion, lens_record, registries) for assertion in drawn
    }
    operators = tuple(sorted({operator_id for ids in operator_ids_by_assertion.values() for operator_id in ids}))
    # A wheel is not a Lullian relation unless Figure T grounds it: the two wheel topologies are
    # emitted only when at least one drawn assertion actually names a registered Figure-T operator.
    figure_t_grounded = any(operator_ids_by_assertion[assertion.id] for assertion in drawn)
    ranking_features = tuple(
        sorted(
            (
                RankingFeature(name="lens_relevance", basis=assertion.id, value=assertion.axes.lens_relevance)
                for assertion in drawn
            ),
            key=lambda feature: feature.basis,
        )
    )
    provenance = tuple(sorted(assertion.id for assertion in drawn))
    provenance_axes = {assertion.id: assertion.axes for assertion in drawn}
    layout = build_layout(lens_record, registries) if figure_t_grounded else ()
    letter_results = (
        _generate_combinations_results(_drawn_letters(drawn, registries), registries) if figure_t_grounded else ()
    )
    wheel_results = _wheel_grounded_result(drawn, registries)
    results = tuple(
        sorted((*letter_results, *wheel_results), key=lambda result: (result.operator_id, result.inputs))
    )
    basis = (
        "admitted assertions touching the lull.figure_a primitive set and the lull.figure_t operator set"
        if figure_t_grounded
        else "no Figure-T grounding: admitted assertions touch the lull.figure_a primitive set but name "
        "no registered Figure-T operator, so a wheel is not a Lullian relation here"
    )
    return LensProjection(
        lens_id=activation.lens_id,
        version=activation.version,
        derivation_key=projection_derivation_key(activation, plan, lens_record, registries, drawn, results),
        preferred_entities=preferred_entities,
        relation_families=relation_families,
        operators=operators,
        ranking_features=ranking_features,
        layout=layout,
        provenance=provenance,
        provenance_axes=provenance_axes,
        passage_locators=passage_locators_of(drawn),
        results=results,
        basis=basis,
    )
