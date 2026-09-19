"""HOLISTIC_NOETIC_SYNTHESIS: the seven-section composition, its partial reasons, and its determinism."""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import holomind
from holomind.domain.documentary import Citation
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.domain.vocabularies import EPISTEMIC_MODE
from holomind.epistemic.modes import view
from holomind.epistemic.synthesis import HolisticSynthesis, SynthesisConfiguration, compose_synthesis
from holomind.mathesis.lens_runtime import LensProjection
from holomind.persistence import repositories as repository_module

_REPOSITORY_ROOT = Path(holomind.__file__).resolve().parents[2]


def _citation(identifier: str) -> Citation:
    return Citation(
        id=identifier, manifestation_id="manifestation.synthetic", content_digest="0" * 64,
        start_byte=0, end_byte=1, quoted_text="S", language="en", temporal_answer="undetermined",
        recorded_at="1970-01-01T00:00:00Z", work="Synthetic", edition="Synthetic",
    )


def _assertion(
    identifier: str,
    participants: tuple[Participant, ...],
    *,
    claim_type: str = "interpretive",
    grounding_mode: str = "mystical_perennial",
    facet: str | None = "perennial_traditional",
    relation_family: str = "cites",
    operator: str = "describes",
    status: str = "approved",
    visibility: str = "private",
    rights_class: str = "ORIGINAL",
) -> Assertion:
    return Assertion(
        id=identifier,
        statement=f"Synthetic synthesis witness for {identifier}.",
        predicate=Predicate(relation_family=relation_family, normalized_operator=operator),  # type: ignore[arg-type]
        participants=participants,
        claim_type=claim_type,  # type: ignore[arg-type]
        reading_layer="symbolic_allegorical",
        grounding_mode=grounding_mode,  # type: ignore[arg-type]
        axes=EpistemicAxes(
            historical_evidence="LOW", noetic_authority="HIGH", perennial_resonance="HIGH",
            symbolic_resonance="MEDIUM", lens_relevance="LOW", creative_potential="MEDIUM",
        ),
        noetic_facet=facet,  # type: ignore[arg-type]
        evidence=(_citation(f"citation.{identifier}"),),
        provenance=Provenance(),
        temporal=Temporal(temporal_answer="undetermined"),
        recorded_at="1970-01-01T00:00:00Z",
        status=status,  # type: ignore[arg-type]
        interpretation_boundary=f"Limited to the synthetic witness {identifier}.",
        visibility=visibility,  # type: ignore[arg-type]
        rights_class=rights_class,  # type: ignore[arg-type]
        public_export_allowed=False,
    )


def _projection(lens_id: str, provenance: tuple[str, ...]) -> LensProjection:
    return LensProjection(
        lens_id=lens_id, version=1, derivation_key="0" * 64, preferred_entities=(),
        relation_families=(), operators=(), ranking_features=(), layout=(),
        provenance=provenance, basis="synthetic synthesis projection witness",
    )


_SEED = "entity.synthesis.seed"
_ENTITY_A = "entity.synthesis.a"
_ENTITY_B = "entity.synthesis.b"
_ENTITY_C = "entity.synthesis.c"


def _three_facets_and_a_bridge() -> tuple[Assertion, ...]:
    """Three distinct approved statements sharing one seed participant, one per facet, and one approved
    ``corresponds_to`` bridge among their participants."""
    mystical = _assertion(
        "assertion.synthesis.mystical",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
        facet="mystical_experiential", grounding_mode="mystical_perennial", claim_type="interpretive",
    )
    perennial = _assertion(
        "assertion.synthesis.perennial",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_B, role="object")),
        facet="perennial_traditional", grounding_mode="mystical_perennial", claim_type="interpretive",
    )
    symbolic = _assertion(
        "assertion.synthesis.symbolic",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_C, role="object")),
        facet="symbolic_analogical", grounding_mode="symbolic_analogical", claim_type="textual",
    )
    bridge = _assertion(
        "assertion.synthesis.bridge",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
        facet=None, grounding_mode="academic", claim_type="interpretive",
        relation_family="corresponds_to", operator="corresponds",
    )
    return (mystical, perennial, symbolic, bridge)


def test_three_facets_one_seed_and_one_bridge_populate_all_seven_sections() -> None:
    mystical, perennial, symbolic, bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic, bridge)
    result = view(assertions, "NOETIC_PERENNIAL")

    synthesis = compose_synthesis(result, assertions)

    assert synthesis.mode == "NOETIC_PERENNIAL"
    assert synthesis.partial_reason is None
    assert synthesis.seed_ids == (_SEED,)

    assert dict(synthesis.readings_by_facet) == {
        "mystical_experiential": (mystical.id,),
        "perennial_traditional": (perennial.id,),
        "symbolic_analogical": (symbolic.id,),
        "NOT_APPLICABLE": (bridge.id,),
    }

    assert len(synthesis.bridges) == 1
    (only_bridge,) = synthesis.bridges
    assert only_bridge.assertion_id == bridge.id
    assert only_bridge.relation_family == "corresponds_to"
    assert only_bridge.participants == (_ENTITY_A, _SEED)

    # Every contributing pair shares the seed participant, so every pair is compared; the two facet
    # statements that share a grounding mode differ only in facet, never in an axis they actually agree on.
    mystical_vs_perennial = next(
        d for d in synthesis.differences if {d.left_assertion_id, d.right_assertion_id} == {mystical.id, perennial.id}
    )
    assert mystical_vs_perennial.differs_in == ("facet",)
    assert mystical_vs_perennial.shared_participants == (_SEED,)
    assert len(synthesis.differences) == 6  # every one of C(4, 2) pairs shares the seed participant

    assert len(synthesis.limits) == 4
    assert {limit.source for limit in synthesis.limits} == {"boundary"}
    assert {limit.reference_id for limit in synthesis.limits} == {a.id for a in assertions}

    assert isinstance(synthesis.configuration, SynthesisConfiguration)
    assert len(synthesis.configuration.members) == 5  # four readings plus one bridge role for the bridge
    assert synthesis.configuration.bridge_ids == (bridge.id,)
    assert synthesis.configuration.seed_ids == (_SEED,)
    ordered_facets = [member[1] for member in synthesis.configuration.members]
    assert ordered_facets == sorted(ordered_facets)

    assert {reading.assertion_id for reading in synthesis.provenance} == {a.id for a in assertions}
    for reading in synthesis.provenance:
        assert reading.citation_ids == (f"citation.{reading.assertion_id}",)

    assert len(synthesis.derivation_key) == 64
    int(synthesis.derivation_key, 16)  # a real hex digest, not a placeholder


def test_a_noetic_high_historical_low_correspondence_holds_its_ground_across_every_mode() -> None:
    """A single approved ``corresponds_to`` correspondence -- noetic-HIGH, historical-LOW, grounded in
    ``mystical_perennial`` -- between two contributing readings that share one seed: a reading, evidence
    and an admitted bridge under the default mode; refused as evidence and never a bridge under
    ACADEMIC_HISTORICAL; absent entirely under SOURCE_LITERAL. Its own six axes are never touched by any
    of it."""
    mystical = _assertion(
        "assertion.synthesis.founder.mystical",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
        facet="mystical_experiential",
    )
    perennial = _assertion(
        "assertion.synthesis.founder.perennial",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_B, role="object")),
        facet="perennial_traditional",
    )
    correspondence = _assertion(
        "assertion.synthesis.founder.correspondence",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
        facet=None, relation_family="corresponds_to", operator="corresponds",
    )
    assert correspondence.axes.noetic_authority == "HIGH"
    assert correspondence.axes.historical_evidence == "LOW"
    assert correspondence.grounding_mode == "mystical_perennial"
    expected_axes = correspondence.axes.model_dump()
    assertions = (mystical, perennial, correspondence)

    default_result = view(assertions, "NOETIC_PERENNIAL")
    default_synthesis = compose_synthesis(default_result, assertions)
    assert correspondence.id in default_result.evidence_ids
    assert correspondence.id in {reading.assertion_id for reading in default_synthesis.provenance}
    assert [bridge.assertion_id for bridge in default_synthesis.bridges] == [correspondence.id]
    assert correspondence.id in default_synthesis.configuration.bridge_ids
    assert correspondence.axes.model_dump() == expected_axes

    historical_result = view(assertions, "ACADEMIC_HISTORICAL")
    historical_synthesis = compose_synthesis(historical_result, assertions)
    m1_refusal_ids = {refusal.assertion_id for refusal in historical_result.refusals if refusal.rule == "M1"}
    assert correspondence.id in m1_refusal_ids
    assert correspondence.id not in historical_result.evidence_ids
    assert historical_synthesis.bridges == ()
    assert correspondence.id not in historical_synthesis.configuration.bridge_ids
    assert historical_synthesis.partial_reason == "mode ACADEMIC_HISTORICAL emits no holistic synthesis"
    assert correspondence.axes.model_dump() == expected_axes

    literal_result = view(assertions, "SOURCE_LITERAL")
    literal_synthesis = compose_synthesis(literal_result, assertions)
    assert literal_synthesis.provenance == ()
    assert literal_synthesis.bridges == ()
    assert correspondence.id not in dict(literal_synthesis.readings_by_facet).get("NOT_APPLICABLE", ())
    assert correspondence.axes.model_dump() == expected_axes


def test_two_same_facet_contributions_never_invent_a_second_facet() -> None:
    first = _assertion(
        "assertion.synthesis.same-facet.first",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
        facet="perennial_traditional",
    )
    second = _assertion(
        "assertion.synthesis.same-facet.second",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_B, role="object")),
        facet="perennial_traditional",
    )
    assertions = (first, second)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
    assert dict(synthesis.readings_by_facet) == {"perennial_traditional": (first.id, second.id)}
    assert synthesis.partial_reason is None


def test_a_difference_pair_names_exactly_the_axes_that_actually_differ() -> None:
    shared_endpoints = (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object"))

    same_facet_left = _assertion(
        "assertion.synthesis.diff.two-axis.left", shared_endpoints,
        facet="perennial_traditional", grounding_mode="mystical_perennial", claim_type="interpretive",
    )
    same_facet_right = _assertion(
        "assertion.synthesis.diff.two-axis.right", shared_endpoints,
        facet="perennial_traditional", grounding_mode="symbolic_analogical", claim_type="textual",
    )
    two_axis_pair = (same_facet_left, same_facet_right)
    two_axis_result = view(two_axis_pair, "NOETIC_PERENNIAL")
    two_axis_synthesis = compose_synthesis(two_axis_result, two_axis_pair)
    (two_axis_difference,) = two_axis_synthesis.differences
    assert two_axis_difference.differs_in == ("grounding_mode", "claim_type")

    every_axis_left = _assertion(
        "assertion.synthesis.diff.three-axis.left", shared_endpoints,
        facet="perennial_traditional", grounding_mode="mystical_perennial", claim_type="interpretive",
    )
    every_axis_right = _assertion(
        "assertion.synthesis.diff.three-axis.right", shared_endpoints,
        facet="symbolic_analogical", grounding_mode="symbolic_analogical", claim_type="textual",
    )
    three_axis_pair = (every_axis_left, every_axis_right)
    three_axis_result = view(three_axis_pair, "NOETIC_PERENNIAL")
    three_axis_synthesis = compose_synthesis(three_axis_result, three_axis_pair)
    (three_axis_difference,) = three_axis_synthesis.differences
    assert three_axis_difference.differs_in == ("facet", "grounding_mode", "claim_type")


def test_a_single_contribution_is_partial_with_a_named_reason() -> None:
    only = _assertion(
        "assertion.synthesis.lonely",
        (Participant(entity_id=_SEED, role="subject"),),
    )
    result = view((only,), "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, (only,))
    assert synthesis.partial_reason == "fewer than two distinct approved contributions"
    # The rest of the result is still returned, never suppressed by the partial reason.
    assert dict(synthesis.readings_by_facet) == {"perennial_traditional": (only.id,)}


def test_comparative_mode_is_partial_with_the_mode_reason_but_still_returns_readings() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)
    result = view(assertions, "COMPARATIVE")
    assert result.synthesis is None
    synthesis = compose_synthesis(result, assertions)
    assert synthesis.mode == "COMPARATIVE"
    assert synthesis.partial_reason == "mode COMPARATIVE emits no holistic synthesis"
    assert len(synthesis.readings_by_facet) == 3
    assert len(synthesis.differences) > 0
    assert len(synthesis.limits) == 3


def test_source_literal_view_without_a_literal_reading_is_partial_never_raised() -> None:
    non_literal = _assertion(
        "assertion.synthesis.non-literal-correspondence",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
        relation_family="corresponds_to", operator="corresponds",
    )
    result = view((non_literal,), "SOURCE_LITERAL")
    assert result.readings == {"NOT_APPLICABLE": ()}
    synthesis = compose_synthesis(result, (non_literal,))
    assert synthesis.partial_reason == "fewer than two distinct approved contributions"
    # The empty group is kept exactly as the view exposes it -- never dropped as if it never existed.
    assert dict(synthesis.readings_by_facet) == {"NOT_APPLICABLE": ()}
    assert synthesis.provenance == ()
    assert synthesis.bridges == ()


@pytest.mark.parametrize("mode", EPISTEMIC_MODE)
def test_the_empty_view_is_partial_never_raised_under_every_mode(mode: str) -> None:
    result = view((), mode)
    synthesis = compose_synthesis(result, ())
    assert synthesis.mode == mode
    assert synthesis.partial_reason == "fewer than two distinct approved contributions"
    # SOURCE_LITERAL always exposes its own empty NOT_APPLICABLE group; every other mode groups nothing
    # at all when it is handed nothing -- both are the view's own readings, kept as given.
    expected_readings = {"NOT_APPLICABLE": ()} if mode == "SOURCE_LITERAL" else {}
    assert dict(synthesis.readings_by_facet) == expected_readings
    assert synthesis.configuration.members == ()


def test_no_common_seed_is_partial_with_a_named_reason() -> None:
    disjoint_first = _assertion("assertion.synthesis.disjoint.first", (Participant(entity_id=_ENTITY_A, role="subject"),))
    disjoint_second = _assertion("assertion.synthesis.disjoint.second", (Participant(entity_id=_ENTITY_B, role="subject"),))
    assertions = (disjoint_first, disjoint_second)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
    assert synthesis.seed_ids == ()
    assert synthesis.partial_reason == "no common seed among the contributing assertions"


def test_two_shared_participants_yield_a_two_entry_derived_seed() -> None:
    both_shared = (
        Participant(entity_id=_SEED, role="subject"),
        Participant(entity_id=_ENTITY_A, role="object"),
    )
    first = _assertion("assertion.synthesis.two-shared.first", both_shared, facet="mystical_experiential")
    second = _assertion("assertion.synthesis.two-shared.second", both_shared, facet="perennial_traditional")
    assertions = (first, second)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
    assert synthesis.seed_ids == (_ENTITY_A, _SEED)
    assert synthesis.partial_reason is None


def test_a_declared_empty_seed_is_partial_with_the_no_seed_reason() -> None:
    disjoint_first = _assertion("assertion.synthesis.given-empty.first", (Participant(entity_id=_ENTITY_A, role="subject"),))
    disjoint_second = _assertion("assertion.synthesis.given-empty.second", (Participant(entity_id=_ENTITY_B, role="subject"),))
    assertions = (disjoint_first, disjoint_second)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions, seed_ids=())
    assert synthesis.seed_ids == ()
    assert synthesis.partial_reason == "no common seed among the contributing assertions"


def test_a_declared_empty_seed_overrides_a_naturally_shared_participant() -> None:
    shared = (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object"))
    first = _assertion("assertion.synthesis.override-empty.first", shared, facet="mystical_experiential")
    second = _assertion("assertion.synthesis.override-empty.second", shared, facet="perennial_traditional")
    assertions = (first, second)
    result = view(assertions, "NOETIC_PERENNIAL")
    # Without an override the two assertions would derive a non-empty seed from their shared participants;
    # an explicit empty declaration still wins over that derivation.
    derived = compose_synthesis(result, assertions)
    assert derived.seed_ids != ()
    synthesis = compose_synthesis(result, assertions, seed_ids=())
    assert synthesis.seed_ids == ()
    assert synthesis.partial_reason == "no common seed among the contributing assertions"


def test_caller_supplied_seed_ids_are_used_verbatim_and_never_flagged_partial_for_seed() -> None:
    disjoint_first = _assertion("assertion.synthesis.given.first", (Participant(entity_id=_ENTITY_A, role="subject"),))
    disjoint_second = _assertion("assertion.synthesis.given.second", (Participant(entity_id=_ENTITY_B, role="subject"),))
    assertions = (disjoint_first, disjoint_second)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions, seed_ids=("entity.synthesis.given-seed",))
    assert synthesis.seed_ids == ("entity.synthesis.given-seed",)
    assert synthesis.partial_reason is None


def test_caller_supplied_seed_ids_are_deduplicated_and_sorted_regardless_of_order() -> None:
    disjoint_first = _assertion("assertion.synthesis.given-many.first", (Participant(entity_id=_ENTITY_A, role="subject"),))
    disjoint_second = _assertion("assertion.synthesis.given-many.second", (Participant(entity_id=_ENTITY_B, role="subject"),))
    assertions = (disjoint_first, disjoint_second)
    result = view(assertions, "NOETIC_PERENNIAL")
    forward = compose_synthesis(result, assertions, seed_ids=(_ENTITY_B, _ENTITY_A, _ENTITY_A))
    backward = compose_synthesis(result, assertions, seed_ids=(_ENTITY_A, _ENTITY_B))
    assert forward.seed_ids == (_ENTITY_A, _ENTITY_B)
    assert forward.model_dump_json() == backward.model_dump_json()


def test_bridges_admitted_narrows_the_candidate_pool_without_widening_admission() -> None:
    mystical, perennial, symbolic, bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic, bridge)
    result = view(assertions, "NOETIC_PERENNIAL")
    narrowed = compose_synthesis(result, assertions, bridges_admitted=())
    assert narrowed.bridges == ()
    full = compose_synthesis(result, assertions, bridges_admitted=(bridge.id,))
    assert len(full.bridges) == 1


def test_bridges_admitted_cannot_widen_past_the_views_own_evidence_ids() -> None:
    mystical, perennial, symbolic, bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)  # the bridge never reaches the view itself
    result = view(assertions, "NOETIC_PERENNIAL")
    assert bridge.id not in result.evidence_ids
    synthesis = compose_synthesis(result, assertions + (bridge,), bridges_admitted=(bridge.id,))
    assert synthesis.bridges == ()


def test_a_candidate_status_row_never_contributes() -> None:
    approved = _assertion(
        "assertion.synthesis.status.approved",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
    )
    candidate = _assertion(
        "assertion.synthesis.status.candidate",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_B, role="object")),
        status="candidate",
    )
    assertions = (approved, candidate)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
    assert candidate.id not in {reading.assertion_id for reading in synthesis.provenance}
    assert synthesis.partial_reason == "fewer than two distinct approved contributions"


def test_a_duplicate_assertion_id_among_assertions_is_refused_by_name() -> None:
    original = _assertion(
        "assertion.synthesis.dup",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
    )
    repeated = _assertion(
        "assertion.synthesis.dup",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_B, role="object")),
        status="candidate",
    )
    result = view((original,), "NOETIC_PERENNIAL")
    with pytest.raises(ValueError, match="duplicate assertion id"):
        compose_synthesis(result, (original, repeated))


def test_a_reading_id_absent_from_assertions_is_refused_by_name() -> None:
    kept = _assertion(
        "assertion.synthesis.mismatch.kept",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object")),
    )
    dropped = _assertion(
        "assertion.synthesis.mismatch.dropped",
        (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_B, role="object")),
    )
    result = view((kept, dropped), "NOETIC_PERENNIAL")
    with pytest.raises(ValueError, match="view names an assertion absent from the supplied sequence"):
        compose_synthesis(result, (kept,))


def test_a_mode_refusal_becomes_its_own_named_limit() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)
    result = view(assertions, "ACADEMIC_HISTORICAL")
    synthesis = compose_synthesis(result, assertions)
    mode_refusal_limits = {limit.reference_id: limit for limit in synthesis.limits if limit.source == "mode_refusal"}
    assert mystical.id in mode_refusal_limits
    assert mode_refusal_limits[mystical.id].text == "noetic correspondence is not evidence of historical dependence"


def test_a_bridge_sharing_a_participant_with_only_one_reading_is_not_admitted() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    lonely_bridge = _assertion(
        "assertion.synthesis.bridge.lonely",
        (Participant(entity_id=_ENTITY_A, role="subject"), Participant(entity_id="entity.synthesis.only-one", role="object")),
        facet=None, grounding_mode="academic", relation_family="corresponds_to", operator="corresponds",
    )
    assertions = (mystical, perennial, symbolic, lonely_bridge)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
    assert synthesis.bridges == ()
    assert lonely_bridge.id not in synthesis.configuration.bridge_ids


def test_bridge_refusal_predicates_each_yield_exactly_one_named_limit() -> None:
    mystical, perennial, symbolic, _default_bridge = _three_facets_and_a_bridge()
    base = (mystical, perennial, symbolic)
    endpoints = (Participant(entity_id=_SEED, role="subject"), Participant(entity_id=_ENTITY_A, role="object"))

    historical_without_evidence = _assertion(
        "assertion.synthesis.bridge.b2", endpoints, facet=None,
        claim_type="historical", grounding_mode="mystical_perennial",
        relation_family="corresponds_to", operator="corresponds",
    )
    visibility_crossing = _assertion(
        "assertion.synthesis.bridge.b3", endpoints, facet=None, grounding_mode="academic",
        relation_family="corresponds_to", operator="corresponds", visibility="public_allowed",
    )
    research_support_only = _assertion(
        "assertion.synthesis.bridge.b5", endpoints, facet=None, grounding_mode="academic",
        relation_family="corresponds_to", operator="corresponds", rights_class="PRIVATE_RESEARCH_ONLY",
    )
    identity_without_academic = _assertion(
        "assertion.synthesis.bridge.b6", endpoints, facet=None, grounding_mode="mystical_perennial",
        relation_family="corresponds_to", operator="is_identical_to",
    )

    for refused_bridge, rule in (
        (historical_without_evidence, "B2"),
        (visibility_crossing, "B3"),
        (research_support_only, "B5"),
        (identity_without_academic, "B6"),
    ):
        assertions = base + (refused_bridge,)
        result = view(assertions, "NOETIC_PERENNIAL")
        synthesis = compose_synthesis(result, assertions)
        assert synthesis.bridges == ()
        bridge_refusal_limits = [limit for limit in synthesis.limits if limit.source == "bridge_refusal"]
        assert len(bridge_refusal_limits) == 1
        (limit,) = bridge_refusal_limits
        assert limit.reference_id == refused_bridge.id
        assert limit.text.startswith(f"{rule}:")

    identity_with_academic = _assertion(
        "assertion.synthesis.bridge.b6-ok", endpoints, facet=None, grounding_mode="academic",
        relation_family="corresponds_to", operator="is_identical_to",
    )
    assertions = base + (identity_with_academic,)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
    assert [bridge.assertion_id for bridge in synthesis.bridges] == [identity_with_academic.id]
    assert synthesis.configuration.bridge_ids == (identity_with_academic.id,)
    assert not any(limit.source == "bridge_refusal" for limit in synthesis.limits)


def test_a_lens_projection_populates_readings_by_lens_provenance_and_configuration() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)
    result = view(assertions, "NOETIC_PERENNIAL")
    alpha = _projection("hm.lens.alpha", (mystical.id, "assertion.synthesis.unseen"))
    beta = _projection("hm.lens.beta", (perennial.id,))

    synthesis = compose_synthesis(result, assertions, projections=(beta, alpha))

    assert dict(synthesis.readings_by_lens) == {
        "hm.lens.alpha": (mystical.id,),
        "hm.lens.beta": (perennial.id,),
    }
    reading_by_id = {reading.assertion_id: reading for reading in synthesis.provenance}
    assert reading_by_id[mystical.id].lens_ids == ("hm.lens.alpha",)
    assert reading_by_id[perennial.id].lens_ids == ("hm.lens.beta",)
    assert reading_by_id[symbolic.id].lens_ids == ()
    lens_members = {member for member in synthesis.configuration.members if member[2] is not None}
    assert lens_members == {
        (mystical.id, "mystical_experiential", "hm.lens.alpha", "reading"),
        (perennial.id, "perennial_traditional", "hm.lens.beta", "reading"),
    }


def test_readings_by_lens_is_canonicalised_regardless_of_projection_order() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)
    result = view(assertions, "NOETIC_PERENNIAL")
    alpha = _projection("hm.lens.alpha", (mystical.id,))
    beta = _projection("hm.lens.beta", (perennial.id,))

    forward = compose_synthesis(result, assertions, projections=(alpha, beta))
    backward = compose_synthesis(result, assertions, projections=(beta, alpha))

    assert list(forward.readings_by_lens) == ["hm.lens.alpha", "hm.lens.beta"]
    assert forward.model_dump_json() == backward.model_dump_json()


def test_duplicate_lens_id_among_projections_is_refused_by_name() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)
    result = view(assertions, "NOETIC_PERENNIAL")
    first = _projection("hm.lens.alpha", (mystical.id,))
    second = _projection("hm.lens.alpha", (perennial.id,))
    with pytest.raises(ValueError, match="duplicate lens id"):
        compose_synthesis(result, assertions, projections=(first, second))


def test_no_repository_accepts_a_holistic_synthesis_or_its_configuration() -> None:
    """Mirrors the ``RankingFeature`` structural test: neither ``HolisticSynthesis`` nor
    ``SynthesisConfiguration`` is ever a repository's own declared record type."""
    record_types = {
        value.record_type
        for _, value in inspect.getmembers(repository_module, inspect.isclass)
        if hasattr(value, "record_type")
    }
    assert HolisticSynthesis not in record_types
    assert SynthesisConfiguration not in record_types


def test_derivation_key_is_bound_to_both_the_mode_and_the_seed_ids() -> None:
    mystical, perennial, symbolic, _bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic)

    perennial_result = view(assertions, "NOETIC_PERENNIAL")
    perennial_synthesis = compose_synthesis(perennial_result, assertions)
    comparative_result = view(assertions, "COMPARATIVE")
    comparative_synthesis = compose_synthesis(comparative_result, assertions)
    assert perennial_synthesis.derivation_key != comparative_synthesis.derivation_key

    seeded_with_a = compose_synthesis(perennial_result, assertions, seed_ids=(_ENTITY_A,))
    seeded_with_b = compose_synthesis(perennial_result, assertions, seed_ids=(_ENTITY_B,))
    assert seeded_with_a.derivation_key != seeded_with_b.derivation_key


_DETERMINISM_SCRIPT = """
import json, sys
sys.path.insert(0, {src!r})
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.domain.documentary import Citation
from holomind.epistemic.modes import view
from holomind.epistemic.synthesis import compose_synthesis
from holomind.mathesis.lens_runtime import LensProjection

def projection(lens_id, provenance):
    return LensProjection(
        lens_id=lens_id, version=1, derivation_key="0" * 64, preferred_entities=(),
        relation_families=(), operators=(), ranking_features=(), layout=(),
        provenance=provenance, basis="synthetic determinism witness",
    )

def citation(identifier):
    return Citation(
        id=identifier, manifestation_id="manifestation.synthetic", content_digest="0" * 64,
        start_byte=0, end_byte=1, quoted_text="S", language="en", temporal_answer="undetermined",
        recorded_at="1970-01-01T00:00:00Z", work="Synthetic", edition="Synthetic",
    )

def assertion(identifier, participants, facet, grounding_mode, claim_type, relation_family, operator):
    return Assertion(
        id=identifier, statement=f"Synthetic synthesis witness for {{identifier}}.",
        predicate=Predicate(relation_family=relation_family, normalized_operator=operator),
        participants=participants, claim_type=claim_type, reading_layer="symbolic_allegorical",
        grounding_mode=grounding_mode,
        axes=EpistemicAxes(
            historical_evidence="LOW", noetic_authority="HIGH", perennial_resonance="HIGH",
            symbolic_resonance="MEDIUM", lens_relevance="LOW", creative_potential="MEDIUM",
        ),
        noetic_facet=facet, evidence=(citation(f"citation.{{identifier}}"),), provenance=Provenance(),
        temporal=Temporal(temporal_answer="undetermined"), recorded_at="1970-01-01T00:00:00Z",
        status="approved", interpretation_boundary=f"Limited to the synthetic witness {{identifier}}.",
        visibility="private", rights_class="ORIGINAL", public_export_allowed=False,
    )

seed = "entity.synthesis.seed"
mystical = assertion(
    "assertion.synthesis.mystical",
    (Participant(entity_id=seed, role="subject"), Participant(entity_id="entity.synthesis.a", role="object")),
    "mystical_experiential", "mystical_perennial", "interpretive", "encodes", "describes",
)
perennial = assertion(
    "assertion.synthesis.perennial",
    (Participant(entity_id=seed, role="subject"), Participant(entity_id="entity.synthesis.b", role="object")),
    "perennial_traditional", "mystical_perennial", "interpretive", "encodes", "describes",
)
symbolic = assertion(
    "assertion.synthesis.symbolic",
    (Participant(entity_id=seed, role="subject"), Participant(entity_id="entity.synthesis.c", role="object")),
    "symbolic_analogical", "symbolic_analogical", "textual", "encodes", "describes",
)
ordered = [mystical, perennial, symbolic]
assertions = tuple(ordered[index] for index in {order!r})
projections_ordered = [
    projection("hm.lens.alpha", (mystical.id,)),
    projection("hm.lens.beta", (perennial.id,)),
]
projections = tuple(projections_ordered[index] for index in {projection_order!r})
seed_ids = tuple({seed_ids!r})
result = view(assertions, "NOETIC_PERENNIAL")
synthesis = compose_synthesis(result, assertions, seed_ids=seed_ids, projections=projections)
print(synthesis.derivation_key)
print(synthesis.model_dump_json())
"""


def test_determinism_across_processes_and_input_order_and_hash_seeds() -> None:
    """Equal inputs in any order -- assertions, lens projections and caller seed ids alike -- across two
    subprocesses seeded with different ``PYTHONHASHSEED`` values yield byte-identical
    ``model_dump_json()`` and ``derivation_key``."""
    src = str(_REPOSITORY_ROOT / "src")
    outputs = []
    combinations = (
        ("0", (0, 1, 2), (0, 1), ("entity.synthesis.a", "entity.synthesis.b")),
        ("1", (2, 1, 0), (1, 0), ("entity.synthesis.b", "entity.synthesis.a", "entity.synthesis.a")),
    )
    for hash_seed, order, projection_order, seed_ids in combinations:
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = hash_seed
        env["PYTHONPATH"] = src
        script = _DETERMINISM_SCRIPT.format(
            src=src, order=order, projection_order=projection_order, seed_ids=seed_ids,
        )
        completed = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, check=False, env=env,
        )
        assert completed.returncode == 0, completed.stderr
        outputs.append(completed.stdout)
    first_key, first_json = outputs[0].splitlines()
    second_key, second_json = outputs[1].splitlines()
    assert first_key == second_key
    assert json.loads(first_json) == json.loads(second_json)
    assert first_json == second_json
