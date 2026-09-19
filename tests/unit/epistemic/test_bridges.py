"""Each bridge refusal is narrow, deterministic, and paired with an allowed case."""

import pytest

from holomind.domain.documentary import Citation
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.epistemic.bridges import (
    cross_tradition_identity_without_academic,
    evidence_not_preservable,
    grounds_correspondence,
    historical_without_evidence,
    research_support_only,
    similarity_only,
    traditions_of,
    visibility_boundary,
)


def _assertion(
    identifier: str,
    *,
    claim_type: str = "interpretive",
    grounding_mode: str = "academic",
    visibility: str = "private",
    rights_class: str = "ORIGINAL",
    evidence: bool = True,
    operator: str = "relates",
    participants: tuple[Participant, ...] | None = None,
) -> Assertion:
    citation = Citation(id=f"citation.{identifier}", manifestation_id="manifestation.synthetic", content_digest="0" * 64, start_byte=0, end_byte=1, quoted_text="S", language="en", temporal_answer="undetermined", recorded_at="1970-01-01T00:00:00Z", work="Synthetic", edition="Synthetic")
    return Assertion(id=identifier, statement="Synthetic bridge.", predicate=Predicate(relation_family="corresponds_to", normalized_operator=operator), participants=participants or (Participant(entity_id="entity.synthetic", role="subject"),), claim_type=claim_type, reading_layer="symbolic_allegorical", grounding_mode=grounding_mode, axes=EpistemicAxes(historical_evidence="LOW", noetic_authority="LOW", perennial_resonance="LOW", symbolic_resonance="LOW", lens_relevance="LOW", creative_potential="LOW"), evidence=(citation,) if evidence else (), provenance=Provenance(), temporal=Temporal(temporal_answer="undetermined"), recorded_at="1970-01-01T00:00:00Z", status="candidate", interpretation_boundary="Synthetic only.", visibility=visibility, rights_class=rights_class, public_export_allowed=False)  # type: ignore[arg-type]


def test_similarity_only_refuses_only_similarity_without_support() -> None:
    assert similarity_only({"basis": "vector_similarity"}).rule == "B1"  # type: ignore[union-attr]
    assert similarity_only({"basis": "vector_similarity", "evidence_ids": ("citation.synthetic",)}) is None


@pytest.mark.parametrize("support", (True, 1, {"x": 1}, [], ("",)))
def test_similarity_only_refuses_non_preservable_support_shapes(support: object) -> None:
    """A truthy value that is not itself a non-empty tuple/list of non-empty strings is not preservable
    evidence and must not suppress the similarity-only refusal."""
    assert similarity_only({"basis": "vector_similarity", "evidence_ids": support}).rule == "B1"  # type: ignore[union-attr]


@pytest.mark.parametrize("support", (("citation.synthetic",), ["citation.synthetic", "citation.other"]))
def test_similarity_only_preserved_by_a_non_empty_sequence_of_ids(support: object) -> None:
    assert similarity_only({"basis": "vector_similarity", "evidence_ids": support}) is None


def test_historical_without_evidence_refuses_only_ungrounded_history() -> None:
    assert historical_without_evidence(_assertion("history.bad", claim_type="historical", grounding_mode="mystical_perennial")).rule == "B2"  # type: ignore[union-attr]
    assert historical_without_evidence(_assertion("history.good", claim_type="historical", grounding_mode="academic")) is None


def test_historical_without_evidence_refuses_an_empty_evidence_tuple_alone() -> None:
    """Isolates the empty-``evidence`` clause from the grounding-mode clause: a historical claim with
    academic grounding -- otherwise clean -- is still refused when its evidence tuple is empty."""
    assert historical_without_evidence(
        _assertion("history.no-evidence", claim_type="historical", grounding_mode="academic", evidence=False)
    ).rule == "B2"  # type: ignore[union-attr]


def test_visibility_boundary_refuses_only_cross_visibility_bridges() -> None:
    assert visibility_boundary(_assertion("private"), _assertion("public", visibility="public_allowed")).rule == "B3"  # type: ignore[union-attr]
    assert visibility_boundary(_assertion("private.one"), _assertion("private.two")) is None


def test_evidence_not_preservable_refuses_only_missing_citations() -> None:
    assert evidence_not_preservable(_assertion("missing", evidence=False)).rule == "B4"  # type: ignore[union-attr]
    assert evidence_not_preservable(_assertion("present")) is None


def test_research_support_only_refuses_only_private_research_material() -> None:
    assert research_support_only(_assertion("research", rights_class="PRIVATE_RESEARCH_ONLY")).rule == "B5"  # type: ignore[union-attr]
    assert research_support_only(_assertion("original")) is None


def test_cross_tradition_identity_without_academic_refuses_only_non_academic_identity() -> None:
    participants = (Participant(entity_id="tradition.one", role="subject"), Participant(entity_id="tradition.two", role="object"))
    assert cross_tradition_identity_without_academic(_assertion("identity.bad", grounding_mode="symbolic_analogical", operator="equals", participants=participants)).rule == "B6"  # type: ignore[union-attr]
    assert cross_tradition_identity_without_academic(_assertion("identity.good", grounding_mode="academic", operator="equals", participants=participants)) is None


def test_traditions_of_reads_registry_id_shape_and_ignores_what_it_cannot_resolve() -> None:
    ids = (
        "hm.primitive.pythagorean.ratios.fifth",
        "hm.operator.lull.figure_a.bonitas",
        "not.registry.shaped",
        "entity.synthetic",
    )
    assert traditions_of(ids) == frozenset({"pythagorean", "lull"})
    assert traditions_of(()) == frozenset()


_BRIDGE_PARTICIPANTS = (
    Participant(entity_id="hm.primitive.alpha.ratios.one", role="subject"),
    Participant(entity_id="hm.primitive.beta.figure_a.two", role="object"),
)
_TRADITIONS = frozenset({"alpha", "beta"})


def _bridge(identifier: str, **overrides: object) -> Assertion:
    fields = {
        "grounding_mode": "academic",
        "operator": "concordantia",
        "participants": _BRIDGE_PARTICIPANTS,
    }
    fields.update(overrides)
    status = fields.pop("status", "candidate")
    predicate_family = fields.pop("relation_family", "corresponds_to")
    assertion = _assertion(identifier, **fields)
    return assertion.model_copy(
        update={"status": status, "predicate": assertion.predicate.model_copy(update={"relation_family": predicate_family})}
    )


def _admits(*assertions: Assertion) -> frozenset[str]:
    return frozenset(assertion.id for assertion in assertions)


def test_grounds_correspondence_requires_approved_admitted_corresponds_to_reaching_every_tradition() -> None:
    grounded = _bridge("bridge.grounded", status="approved")
    assert grounds_correspondence(grounded, _TRADITIONS, admitted_ids=_admits(grounded)) is True

    not_approved = _bridge("bridge.not-approved", status="candidate")
    assert grounds_correspondence(not_approved, _TRADITIONS, admitted_ids=_admits(not_approved)) is False

    not_admitted = _bridge("bridge.not-admitted", status="approved")
    assert grounds_correspondence(not_admitted, _TRADITIONS, admitted_ids=frozenset()) is False

    wrong_family = _bridge("bridge.wrong-family", status="approved", relation_family="opposes")
    assert grounds_correspondence(wrong_family, _TRADITIONS, admitted_ids=_admits(wrong_family)) is False

    narrower_reach = _bridge(
        "bridge.narrower-reach",
        status="approved",
        participants=(Participant(entity_id="hm.primitive.alpha.ratios.one", role="subject"),),
    )
    assert grounds_correspondence(narrower_reach, _TRADITIONS, admitted_ids=_admits(narrower_reach)) is False


def test_grounds_correspondence_no_longer_requires_academic_grounding() -> None:
    """The ``grounding_mode == "academic"`` clause is removed: a noetic bridge the caller's mode has
    admitted grounds exactly as an academic one does. Whether ACADEMIC_HISTORICAL would ever admit such
    a row as evidence is that mode's own concern (M1), never this predicate's."""
    noetic = _bridge("bridge.noetic", status="approved", grounding_mode="symbolic_analogical")
    assert grounds_correspondence(noetic, _TRADITIONS, admitted_ids=_admits(noetic)) is True


def test_grounds_correspondence_refuses_participants_reaching_only_one_of_the_named_traditions() -> None:
    """An assertion whose participants do span two traditions, but reach only one of the two named,
    grounds nothing: every named tradition must be reached, not merely some of them."""
    partial_reach = _bridge(
        "bridge.partial-reach",
        status="approved",
        participants=(
            Participant(entity_id="hm.primitive.alpha.ratios.one", role="subject"),
            Participant(entity_id="hm.primitive.gamma.figure_a.three", role="object"),
        ),
    )
    assert grounds_correspondence(partial_reach, _TRADITIONS, admitted_ids=_admits(partial_reach)) is False
    assert (
        grounds_correspondence(partial_reach, frozenset({"alpha", "gamma"}), admitted_ids=_admits(partial_reach))
        is True
    )


def test_grounds_correspondence_grounds_when_the_assertion_reaches_more_traditions_than_named() -> None:
    """Every named tradition must be reached, but reaching *more* than the named traditions is never
    itself a refusal: ``traditions`` must be a subset of what the assertion reaches, never the reverse.
    A mutant that swapped the two operands (checking that the assertion's own reach is a subset of the
    caller's named traditions, rather than the other way round) would refuse this case, since the
    assertion here reaches one tradition beyond the two actually named."""
    three_traditions = _bridge(
        "bridge.three-traditions",
        status="approved",
        participants=(
            Participant(entity_id="hm.primitive.alpha.ratios.one", role="subject"),
            Participant(entity_id="hm.primitive.beta.figure_a.two", role="object"),
            Participant(entity_id="hm.primitive.gamma.figure_a.three", role="object"),
        ),
    )
    assert grounds_correspondence(three_traditions, _TRADITIONS, admitted_ids=_admits(three_traditions)) is True


def test_grounds_correspondence_refuses_a_singleton_or_empty_tradition_set() -> None:
    """A ``traditions`` argument naming fewer than two traditions is never a cross-tradition merge to
    ground, whatever the assertion itself reaches."""
    grounded = _bridge("bridge.singleton", status="approved")
    assert grounds_correspondence(grounded, frozenset({"alpha"}), admitted_ids=_admits(grounded)) is False
    assert grounds_correspondence(grounded, frozenset(), admitted_ids=_admits(grounded)) is False


def test_grounds_correspondence_refuses_participants_confined_to_one_tradition() -> None:
    """An assertion whose own participants never leave one tradition cannot reach a pair of traditions,
    however the caller's ``traditions`` argument is shaped."""
    single_tradition_participants = (
        Participant(entity_id="hm.primitive.alpha.ratios.one", role="subject"),
        Participant(entity_id="hm.primitive.alpha.ratios.two", role="object"),
    )
    confined = _bridge("bridge.confined", status="approved", participants=single_tradition_participants)
    assert grounds_correspondence(confined, _TRADITIONS, admitted_ids=_admits(confined)) is False


def test_grounds_correspondence_refuses_a_non_academic_cross_tradition_identity_operator() -> None:
    """A ``corresponds_to`` assertion carrying an identity-like operator across more than one entity is
    still subject to B6 whatever the caller's mode admitted: non-academic grounding never grounds an
    identity-like merge."""
    identity_like = _bridge(
        "bridge.identity-like",
        status="approved",
        grounding_mode="symbolic_analogical",
        operator="identity_with",
    )
    assert grounds_correspondence(identity_like, _TRADITIONS, admitted_ids=_admits(identity_like)) is False


def test_grounds_correspondence_refuses_via_the_b2_historical_without_evidence_loop_predicate() -> None:
    """An otherwise clean bridge, refused only by B2 (a historical claim stated on grounding the rule
    does not accept) inside ``grounds_correspondence``'s own predicate loop -- never merely tested
    against ``historical_without_evidence`` in isolation, the way the predicate-level tests above already
    do. Removing the loop entirely would let this one ground, since nothing else here refuses it."""
    historical_wrong_grounding = _bridge(
        "bridge.b2-loop", status="approved", claim_type="historical", grounding_mode="mystical_perennial"
    )
    assert (
        grounds_correspondence(
            historical_wrong_grounding, _TRADITIONS, admitted_ids=_admits(historical_wrong_grounding)
        )
        is False
    )


def test_grounds_correspondence_refuses_via_the_b4_evidence_not_preservable_loop_predicate() -> None:
    """An otherwise clean bridge, refused only by B4 (no citation left to preserve) inside the loop."""
    no_evidence = _bridge("bridge.b4-loop", status="approved", evidence=False)
    assert grounds_correspondence(no_evidence, _TRADITIONS, admitted_ids=_admits(no_evidence)) is False


def test_grounds_correspondence_refuses_via_the_b5_research_support_only_loop_predicate() -> None:
    """An otherwise clean bridge, refused only by B5 (research-support-only material) inside the loop."""
    research_only = _bridge("bridge.b5-loop", status="approved", rights_class="PRIVATE_RESEARCH_ONLY")
    assert grounds_correspondence(research_only, _TRADITIONS, admitted_ids=_admits(research_only)) is False


def test_grounds_correspondence_refuses_an_assertion_the_mode_did_not_admit() -> None:
    """Admission through ``admitted_ids`` is a separate gate from status and relation family: an
    otherwise perfectly shaped bridge still grounds nothing when the caller's mode withheld it."""
    withheld = _bridge("bridge.withheld", status="approved")
    other_admitted = _bridge("bridge.other", status="approved")
    assert grounds_correspondence(withheld, _TRADITIONS, admitted_ids=_admits(other_admitted)) is False


def test_grounds_correspondence_consults_the_injected_contexts_of_resolver_not_the_default() -> None:
    """``contexts_of`` is keyword-only, defaulting to ``traditions_of`` (registry-shaped ids only, so
    every caller above is unaffected) -- but a caller may inject a wider resolver, and the gate must
    consult exactly that one: a bridge whose participants carry no registry family at all grounds nothing
    under the default, yet grounds once an injected resolver names each participant its own context."""
    non_registry_participants = (
        Participant(entity_id="work.bridges.alpha", role="subject"),
        Participant(entity_id="work.bridges.beta", role="object"),
    )
    non_registry_bridge = _bridge("bridge.non-registry", status="approved", participants=non_registry_participants)
    identity = frozenset({"work.bridges.alpha", "work.bridges.beta"})

    assert grounds_correspondence(non_registry_bridge, identity, admitted_ids=_admits(non_registry_bridge)) is False

    def _identity_contexts_of(entity_ids: object) -> frozenset[str]:
        return frozenset(entity_ids)  # type: ignore[arg-type]

    assert (
        grounds_correspondence(
            non_registry_bridge,
            identity,
            admitted_ids=_admits(non_registry_bridge),
            contexts_of=_identity_contexts_of,
        )
        is True
    )
