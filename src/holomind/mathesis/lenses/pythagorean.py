"""PythagoreanHarmonyLens: the Pythagorean ratio primitives and their two operators (``rank_by_ratio``,
``harmonize``), read through the HarmonicRatio and MusicalTable topologies. Ratios are read as harmonic
relations among numbers, never as historical claims (see the registry entry's ``interpretation_boundary``).
"""

from __future__ import annotations

from ...domain.epistemic import Assertion
from ..interfaces import LensRecord
from ..lens_runtime import (
    LensActivation,
    LensExecutionPlan,
    LensProjection,
    RankingFeature,
    build_layout,
    lens_owns_assertion,
    own_operator_ids,
    passage_locators_of,
    projection_derivation_key,
)
from ..registry import Registries


def _drawn_assertions(
    assertions: tuple[Assertion, ...], lens_record: LensRecord, registries: Registries
) -> tuple[Assertion, ...]:
    """The admitted assertions this lens actually draws on: those every one of whose participants
    belongs to its own primitive or operator sets (see ``lens_owns_assertion``)."""
    return tuple(assertion for assertion in assertions if lens_owns_assertion(assertion, lens_record, registries))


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
    return LensProjection(
        lens_id=activation.lens_id,
        version=activation.version,
        derivation_key=projection_derivation_key(activation, plan, lens_record, registries, drawn),
        preferred_entities=preferred_entities,
        relation_families=relation_families,
        operators=operators,
        ranking_features=ranking_features,
        layout=build_layout(lens_record, registries),
        provenance=provenance,
        provenance_axes=provenance_axes,
        passage_locators=passage_locators_of(drawn),
        basis="admitted assertions touching the pythagorean.ratios primitive and operator sets",
    )
