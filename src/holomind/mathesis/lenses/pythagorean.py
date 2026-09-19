"""PythagoreanHarmonyLens: the Pythagorean ratio primitives and their two operators (``rank_by_ratio``,
``harmonize``), read through the HarmonicRatio and MusicalTable topologies. Ratios are read as harmonic
relations among numbers, never as historical claims (see the registry entry's ``interpretation_boundary``).
"""

from __future__ import annotations

from itertools import pairwise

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
from ..topologies import HarmonicRatio


def _drawn_assertions(
    assertions: tuple[Assertion, ...], lens_record: LensRecord, registries: Registries
) -> tuple[Assertion, ...]:
    """The admitted assertions this lens actually draws on: those whose registry-shaped participants
    (see ``lens_owns_assertion``) all belong to its own primitive sets, operator sets or declared
    topologies -- a non-registry participant such as the Work an assertion was read from never excludes
    it."""
    return tuple(assertion for assertion in assertions if lens_owns_assertion(assertion, lens_record, registries))


def _ratio_of(symbol: str) -> tuple[int, int]:
    numerator, denominator = symbol.split(":")
    return int(numerator), int(denominator)


def _ratio_string(ratio: tuple[int, int]) -> str:
    return f"{ratio[0]}:{ratio[1]}"


def _drawn_ratio_ids(drawn: tuple[Assertion, ...], registries: Registries) -> tuple[str, ...]:
    """The registered ``pythagorean.ratios`` primitive ids ``drawn`` actually touches, sorted for a
    deterministic operator input order."""
    ratio_ids = {
        entry.id for entry in registries.primitives if entry.primitive_set == "pythagorean.ratios"
    }
    touched = {
        participant.entity_id
        for assertion in drawn
        for participant in assertion.participants
        if participant.entity_id in ratio_ids
    }
    return tuple(sorted(touched))


def _real_operator_results(drawn: tuple[Assertion, ...], registries: Registries) -> tuple[OperatorResult, ...]:
    """``rank_by_ratio`` over the seed's own drawn ratios, and ``harmonize`` (compose) of each
    consecutive pair of the ranked sequence -- real execution, never a placeholder: a seed touching
    fewer than two ratios yields no ``harmonize`` result, and one touching none yields no result at all."""
    ratio_ids = _drawn_ratio_ids(drawn, registries)
    if not ratio_ids:
        return ()
    ratios = tuple(_ratio_of(registries.primitives.by_id(ratio_id).symbol) for ratio_id in ratio_ids)
    ranked = HarmonicRatio.rank_by_ratio(ratios)
    results = [
        OperatorResult(
            operator_id="hm.operator.pythagorean.ratios.rank-by-ratio",
            inputs=tuple(_ratio_string(ratio) for ratio in ratios),
            outputs=tuple(_ratio_string(ratio) for ratio in ranked),
        )
    ]
    for first, second in pairwise(ranked):
        composed = HarmonicRatio.compose(first, second)
        results.append(
            OperatorResult(
                operator_id="hm.operator.pythagorean.ratios.harmonize",
                inputs=(_ratio_string(first), _ratio_string(second)),
                outputs=(_ratio_string(composed),),
            )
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
    # Operators are read from each drawn assertion's own operator (registry id or declared name), never
    # inferred from a relation family shared with another tradition (see own_operator_ids).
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
        basis="admitted assertions touching the pythagorean.ratios primitive and operator sets",
    )
