"""LullianCombinatoryLens: the Figure A principles and the Figure T operators, read through the
RotatingWheel and RelationalWheel topologies. A wheel is not a Lullian relation unless Figure T grounds
it (see the registry entry's ``interpretation_boundary``).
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
    basis = (
        "admitted assertions touching the lull.figure_a primitive set and the lull.figure_t operator set"
        if figure_t_grounded
        else "no Figure-T grounding: admitted assertions touch the lull.figure_a primitive set but name "
        "no registered Figure-T operator, so a wheel is not a Lullian relation here"
    )
    return LensProjection(
        lens_id=activation.lens_id,
        version=activation.version,
        derivation_key=projection_derivation_key(activation, plan, lens_record, registries, drawn),
        preferred_entities=preferred_entities,
        relation_families=relation_families,
        operators=operators,
        ranking_features=ranking_features,
        layout=layout,
        provenance=provenance,
        provenance_axes=provenance_axes,
        passage_locators=passage_locators_of(drawn),
        basis=basis,
    )
