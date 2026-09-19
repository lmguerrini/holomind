"""BrunianMemoryLens: the wheel letters clearly legible on the admitted witness, read through the
rotating-wheel and symbolic-memory topologies. The wheels are a memory mechanism, never a claim about
what Bruno remembered (see the registry entry's ``interpretation_boundary``).
"""

from __future__ import annotations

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
from ..registry import Registries
from ..topologies import RotatingWheel, SymbolicMemory

_ROTATE_WHEEL_ID = "hm.operator.bruno.memory.rotate-wheel"
_COMPOSE_IMAGE_ID = "hm.operator.bruno.memory.compose-image"


def _drawn_assertions(
    assertions: tuple[Assertion, ...], lens_record: LensRecord, registries: Registries
) -> tuple[Assertion, ...]:
    """The admitted assertions this lens actually draws on: those whose registry-shaped participants
    (see ``lens_owns_assertion``) all belong to its own primitive sets, operator sets or declared
    topologies -- a non-registry participant such as the Work an assertion was read from never excludes
    it."""
    return tuple(assertion for assertion in assertions if lens_owns_assertion(assertion, lens_record, registries))


def _drawn_letters(drawn: tuple[Assertion, ...], registries: Registries) -> tuple[str, ...]:
    """The registered ``bruno.wheels`` letters ``drawn`` actually touches, in the wheel's own ring
    order (so a rotation below is meaningful, not an arbitrary sort)."""
    wheel_ids = {entry.id: entry.symbol for entry in registries.primitives if entry.primitive_set == "bruno.wheels"}
    touched_ids = {
        participant.entity_id
        for assertion in drawn
        for participant in assertion.participants
        if participant.entity_id in wheel_ids
    }
    wheel = registries.topologies.by_id("hm.topology.bruno-rotating-wheels")
    ring: tuple[str, ...] = wheel.parameters["rings"][0]
    touched_symbols = {wheel_ids[entity_id] for entity_id in touched_ids}
    return tuple(letter for letter in ring if letter in touched_symbols)


def _rotated_ring(ring: tuple[str, ...], steps: int) -> tuple[str, ...]:
    """The ring's own members reordered by ``RotatingWheel.rotate``'s index permutation: the member at
    position ``i`` moves to position ``permutation[i]``."""
    wheel = RotatingWheel(rings=(ring,), ring_count=1, same_members=ring)
    permutation = wheel.rotate(0, steps)
    rotated: list[str | None] = [None] * len(ring)
    for index, new_position in enumerate(permutation):
        rotated[new_position] = ring[index]
    return tuple(rotated)  # type: ignore[arg-type]


def _ring_address(letter: str, rings: tuple[tuple[str, ...], ...]) -> str:
    """The one composite address of ``letter``: its own locus on every ring, exterior to interior, read
    through ``SymbolicMemory.compose`` -- ``one letter drawn from each of the rings`` as the operator
    itself declares, never the arbitrary set of letters a seed happens to draw."""
    locus_per_ring = tuple(letter for ring in rings if letter in ring)
    if len(locus_per_ring) != len(rings):
        raise ValueError(f"letter {letter!r} is not a member of every ring of the wheel")
    return SymbolicMemory.compose(locus_per_ring)


def _real_operator_results(letters: tuple[str, ...], registries: Registries) -> tuple[OperatorResult, ...]:
    """``rotate-wheel`` by one step over the seed's own drawn letters, and ``compose-image`` of each
    drawn letter's own locus on every ring into its one composite address -- real execution, never a
    placeholder."""
    if not letters:
        return ()
    wheel = registries.topologies.by_id("hm.topology.bruno-rotating-wheels")
    rings: tuple[tuple[str, ...], ...] = wheel.parameters["rings"]
    full_ring: tuple[str, ...] = rings[0]
    position_of = {letter: index for index, letter in enumerate(full_ring)}
    rotated_ring = _rotated_ring(full_ring, 1)
    rotated_outputs = tuple(rotated_ring[position_of[letter]] for letter in letters)
    addresses = tuple(_ring_address(letter, rings) for letter in letters)
    results = (
        OperatorResult(operator_id=_ROTATE_WHEEL_ID, inputs=letters, outputs=rotated_outputs),
        OperatorResult(operator_id=_COMPOSE_IMAGE_ID, inputs=letters, outputs=addresses),
    )
    return tuple(sorted(results, key=lambda result: (result.operator_id, result.inputs)))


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
    operator_ids_by_assertion = {
        assertion.id: own_operator_ids(assertion, lens_record, registries) for assertion in drawn
    }
    operators = tuple(sorted({operator_id for ids in operator_ids_by_assertion.values() for operator_id in ids}))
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
    results = _real_operator_results(_drawn_letters(drawn, registries), registries)
    return LensProjection(
        lens_id=activation.lens_id,
        version=activation.version,
        derivation_key=projection_derivation_key(activation, plan, lens_record, registries, drawn, results),
        preferred_entities=preferred_entities,
        relation_families=relation_families,
        operators=operators,
        ranking_features=ranking_features,
        layout=build_layout(lens_record, registries),
        provenance=provenance,
        provenance_axes=provenance_axes,
        passage_locators=passage_locators_of(drawn),
        results=results,
        basis="admitted assertions touching the bruno.wheels primitive set",
    )
