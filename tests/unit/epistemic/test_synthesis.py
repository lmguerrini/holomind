"""HOLISTIC_NOETIC_SYNTHESIS: the seven-section composition, its partial reasons, and its determinism."""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import holomind
from holomind.domain.documentary import Citation
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.epistemic.modes import view
from holomind.epistemic.synthesis import HolisticSynthesis, SynthesisConfiguration, compose_synthesis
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
        visibility="private",
        rights_class="ORIGINAL",
        public_export_allowed=False,
    )


_SEED = "entity.synthesis.seed"
_ENTITY_A = "entity.synthesis.a"
_ENTITY_B = "entity.synthesis.b"
_ENTITY_C = "entity.synthesis.c"


def _three_facets_and_a_bridge() -> tuple[Assertion, ...]:
    """The F4 fixture: three distinct approved statements sharing one seed participant, one per facet,
    and one approved ``corresponds_to`` bridge among their participants."""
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


def test_no_common_seed_is_partial_with_a_named_reason() -> None:
    disjoint_first = _assertion("assertion.synthesis.disjoint.first", (Participant(entity_id=_ENTITY_A, role="subject"),))
    disjoint_second = _assertion("assertion.synthesis.disjoint.second", (Participant(entity_id=_ENTITY_B, role="subject"),))
    assertions = (disjoint_first, disjoint_second)
    result = view(assertions, "NOETIC_PERENNIAL")
    synthesis = compose_synthesis(result, assertions)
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


def test_bridges_admitted_narrows_the_candidate_pool_without_widening_admission() -> None:
    mystical, perennial, symbolic, bridge = _three_facets_and_a_bridge()
    assertions = (mystical, perennial, symbolic, bridge)
    result = view(assertions, "NOETIC_PERENNIAL")
    narrowed = compose_synthesis(result, assertions, bridges_admitted=())
    assert narrowed.bridges == ()
    full = compose_synthesis(result, assertions, bridges_admitted=(bridge.id,))
    assert len(full.bridges) == 1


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


_DETERMINISM_SCRIPT = """
import json, sys
sys.path.insert(0, {src!r})
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.domain.documentary import Citation
from holomind.epistemic.modes import view
from holomind.epistemic.synthesis import compose_synthesis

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
result = view(assertions, "NOETIC_PERENNIAL")
synthesis = compose_synthesis(result, assertions)
print(synthesis.derivation_key)
print(synthesis.model_dump_json())
"""


def test_determinism_across_processes_and_input_order_and_hash_seeds() -> None:
    """O6: equal inputs in any order, across two subprocesses seeded with different
    ``PYTHONHASHSEED`` values, yield byte-identical ``model_dump_json()`` and ``derivation_key``."""
    src = str(_REPOSITORY_ROOT / "src")
    outputs = []
    for hash_seed, order in (("0", (0, 1, 2)), ("1", (2, 1, 0))):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = hash_seed
        env["PYTHONPATH"] = src
        script = _DETERMINISM_SCRIPT.format(src=src, order=order)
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
