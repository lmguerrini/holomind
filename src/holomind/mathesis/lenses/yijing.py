"""YiJingTransformationLens: the two admitted lines and the eight trigrams generated from them by
doubling, read through the state-transition topology. Transformations are formal operations on
figures, never divinatory claims (see the registry entry's ``interpretation_boundary``).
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
from ..topologies import StateTransitionMatrix

_CHANGE_LINE_ID = "hm.operator.yijing.transformations.change-line"
_GENERATE_BY_DOUBLING_ID = "hm.operator.yijing.transformations.generate-by-doubling"


def _drawn_assertions(
    assertions: tuple[Assertion, ...], lens_record: LensRecord, registries: Registries
) -> tuple[Assertion, ...]:
    """The admitted assertions this lens actually draws on: those whose registry-shaped participants
    (see ``lens_owns_assertion``) all belong to its own primitive sets, operator sets or declared
    topologies -- a non-registry participant such as the Work an assertion was read from never excludes
    it."""
    return tuple(assertion for assertion in assertions if lens_owns_assertion(assertion, lens_record, registries))


def _admitted_lines(registries: Registries) -> tuple[str, str]:
    symbols = tuple(sorted(entry.symbol for entry in registries.primitives if entry.primitive_set == "yijing.lines"))
    if len(symbols) != 2:
        raise ValueError("yijing.lines must declare exactly two admitted lines")
    return symbols[0], symbols[1]


def _drawn_figures(drawn: tuple[Assertion, ...], registries: Registries) -> tuple[str, ...]:
    """The registered ``yijing.trigrams`` figures ``drawn`` actually touches, as bit-pattern symbols,
    sorted for a deterministic operator input order."""
    trigram_ids = {entry.id: entry.symbol for entry in registries.primitives if entry.primitive_set == "yijing.trigrams"}
    touched_ids = {
        participant.entity_id
        for assertion in drawn
        for participant in assertion.participants
        if participant.entity_id in trigram_ids
    }
    return tuple(sorted(trigram_ids[entity_id] for entity_id in touched_ids))


def _real_operator_results(drawn: tuple[Assertion, ...], registries: Registries) -> tuple[OperatorResult, ...]:
    """The doubling generation from the two admitted lines to the eight trigrams (emitted whenever this
    lens draws anything at all -- the generation does not depend on which trigram the seed names), and
    ``change-line`` for every position of every drawn figure -- real execution, never a placeholder."""
    if not drawn:
        return ()
    lines = _admitted_lines(registries)
    results = [
        OperatorResult(
            operator_id=_GENERATE_BY_DOUBLING_ID,
            inputs=lines,
            outputs=StateTransitionMatrix.generate(lines, 3),
        )
    ]
    for figure in _drawn_figures(drawn, registries):
        derived = tuple(
            StateTransitionMatrix.transition(lines, figure, position) for position in range(1, len(figure) + 1)
        )
        results.append(OperatorResult(operator_id=_CHANGE_LINE_ID, inputs=(figure,), outputs=derived))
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
    results = _real_operator_results(drawn, registries)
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
        basis="admitted assertions touching the yijing.lines and yijing.trigrams primitive sets",
    )
