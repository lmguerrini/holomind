"""Properties of the pure epistemic mode policies."""

import pytest

from holomind.domain.documentary import Citation
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.epistemic.modes import DEFAULT_EPISTEMIC_MODE, resolve_mode, view


def _assertion(
    identifier: str,
    *,
    claim_type: str = "interpretive",
    reading_layer: str = "symbolic_allegorical",
    grounding_mode: str = "mystical_perennial",
    facet: str | None = "perennial_traditional",
    status: str = "approved",
    historical_evidence: str = "LOW",
    noetic_authority: str = "HIGH",
) -> Assertion:
    citation = Citation(
        id=f"citation.{identifier}", manifestation_id="manifestation.synthetic", content_digest="0" * 64,
        start_byte=0, end_byte=1, quoted_text="S", language="en", temporal_answer="undetermined",
        recorded_at="1970-01-01T00:00:00Z", work="Synthetic", edition="Synthetic",
    )
    return Assertion(
        id=identifier, statement="Synthetic shared seed.",
        predicate=Predicate(relation_family="corresponds_to", normalized_operator="relates"),
        participants=(Participant(entity_id="entity.synthetic", role="subject"),), claim_type=claim_type,  # type: ignore[arg-type]
        reading_layer=reading_layer, grounding_mode=grounding_mode,  # type: ignore[arg-type]
        axes=EpistemicAxes(
            historical_evidence=historical_evidence, noetic_authority=noetic_authority,  # type: ignore[arg-type]
            perennial_resonance="HIGH", symbolic_resonance="MEDIUM", lens_relevance="LOW", creative_potential="LOW",
        ),
        noetic_facet=facet, evidence=(citation,), provenance=Provenance(),
        temporal=Temporal(temporal_answer="undetermined"), recorded_at="1970-01-01T00:00:00Z", status=status,  # type: ignore[arg-type]
        interpretation_boundary="Synthetic only.", visibility="private", rights_class="ORIGINAL", public_export_allowed=False,
    )


def test_noetic_high_historical_low() -> None:
    assertion = _assertion("assertion.high-noetic", historical_evidence="LOW", noetic_authority="HIGH")
    result = view((assertion,), "NOETIC_PERENNIAL")
    assert assertion.axes.historical_evidence == "LOW"
    assert assertion.axes.noetic_authority == "HIGH"
    assert result.evidence_ids == (assertion.id,)
    assert result.readings == {"perennial_traditional": (assertion.id,)}


def test_synthesis_keeps_provenance_separate() -> None:
    assertions = (
        _assertion("assertion.facet.mystical", facet="mystical_experiential"),
        _assertion("assertion.facet.perennial", facet="perennial_traditional"),
        _assertion("assertion.facet.symbolic", facet="symbolic_analogical"),
    )
    result = view(assertions, "NOETIC_PERENNIAL")
    assert result.synthesis is not None and result.synthesis.seed == "Synthetic shared seed."
    provenance = result.synthesis.provenance_by_facet
    flattened = [identifier for identifiers in provenance.values() for identifier in identifiers]
    assert len(flattened) == len(set(flattened))
    assert set(flattened) == {assertion.id for assertion in assertions}


def test_source_literal_purity() -> None:
    literal = _assertion("assertion.literal", reading_layer="literal_textual", grounding_mode="primary_text", facet=None)
    perennial = _assertion("assertion.perennial", reading_layer="anagogic_mystical")
    result = view((literal, perennial), "SOURCE_LITERAL")
    assert result.readings == {"NOT_APPLICABLE": (literal.id,)}
    assert result.evidence_ids == (literal.id,)
    assert [(refusal.assertion_id, refusal.rule) for refusal in result.refusals] == [(perennial.id, "M2")]


def test_historical_refuses_noetic_only() -> None:
    noetic_history = _assertion("assertion.noetic-history", claim_type="historical")
    result = view((noetic_history,), "ACADEMIC_HISTORICAL")
    assert result.evidence_ids == ()
    assert result.readings == {"perennial_traditional": (noetic_history.id,)}
    assert [(refusal.assertion_id, refusal.rule) for refusal in result.refusals] == [(noetic_history.id, "M1")]


def test_view_is_deterministic_and_sorts_identifiers() -> None:
    first = _assertion("assertion.z")
    second = _assertion("assertion.a")
    assert view((first, second), "COMPARATIVE") == view((first, second), "COMPARATIVE")
    assert view((first, second), "COMPARATIVE").evidence_ids == ("assertion.a", "assertion.z")


def test_only_approved_counts_under_academic_historical() -> None:
    approved = _assertion(
        "assertion.academic.approved", claim_type="historical", grounding_mode="primary_text", facet=None, status="approved"
    )
    candidate = _assertion(
        "assertion.academic.candidate", claim_type="historical", grounding_mode="primary_text", facet=None, status="candidate"
    )
    result = view((approved, candidate), "ACADEMIC_HISTORICAL")
    assert result.evidence_ids == (approved.id,)
    assert result.readings == {"NOT_APPLICABLE": (approved.id,)}
    assert result.refusals == ()


def test_only_approved_counts_under_source_literal() -> None:
    approved = _assertion(
        "assertion.literal.approved", reading_layer="literal_textual", grounding_mode="primary_text", facet=None, status="approved"
    )
    candidate = _assertion(
        "assertion.literal.candidate", reading_layer="literal_textual", grounding_mode="primary_text", facet=None, status="candidate"
    )
    result = view((approved, candidate), "SOURCE_LITERAL")
    assert result.evidence_ids == (approved.id,)
    assert result.readings == {"NOT_APPLICABLE": (approved.id,)}
    assert result.refusals == ()


def test_source_literal_exposes_no_facet_even_when_one_is_set() -> None:
    literal = _assertion(
        "assertion.literal.faceted", reading_layer="literal_textual", grounding_mode="primary_text", facet="perennial_traditional"
    )
    result = view((literal,), "SOURCE_LITERAL")
    assert result.readings == {"NOT_APPLICABLE": (literal.id,)}
    assert result.refusals == ()


def test_creative_generative_marks_history_not_evidence() -> None:
    historical = _assertion("assertion.creative.history", claim_type="historical", grounding_mode="primary_text", facet=None)
    creative = _assertion("assertion.creative.made", claim_type="creative", grounding_mode="symbolic_analogical", facet="symbolic_analogical")
    result = view((historical, creative), "CREATIVE_GENERATIVE")
    assert result.evidence_ids == (creative.id,)
    assert [(refusal.assertion_id, refusal.rule) for refusal in result.refusals] == [(historical.id, "M4")]


def test_an_out_of_vocabulary_requested_facet_is_refused_m3_without_naming_an_assertion() -> None:
    assertion = _assertion("assertion.creative.plain")
    result = view((assertion,), "CREATIVE_GENERATIVE", facets=("bogus_facet",))
    assert [(refusal.assertion_id, refusal.rule, refusal.facet) for refusal in result.refusals] == [(None, "M3", "bogus_facet")]
    assert result.evidence_ids == ()


def test_readings_and_provenance_are_sorted_with_two_ids_per_facet() -> None:
    first = _assertion("assertion.sort.b", facet="perennial_traditional")
    second = _assertion("assertion.sort.a", facet="perennial_traditional")
    forward = view((first, second), "NOETIC_PERENNIAL")
    backward = view((second, first), "NOETIC_PERENNIAL")
    assert forward == backward
    assert forward.readings == {"perennial_traditional": ("assertion.sort.a", "assertion.sort.b")}
    assert forward.synthesis is not None
    assert forward.synthesis.provenance_by_facet == {"perennial_traditional": ("assertion.sort.a", "assertion.sort.b")}


def test_an_assertion_facet_outside_the_pinned_vocabulary_is_refused_m3_and_excluded_everywhere() -> None:
    """Reachable only through an in-process ``model_copy`` bypass; the store never holds such a row."""
    bad = _assertion("assertion.facet.bad").model_copy(update={"noetic_facet": "outside_vocab"})
    result = view((bad,), "NOETIC_PERENNIAL")
    assert result.evidence_ids == ()
    assert result.readings == {}
    assert result.synthesis is not None and result.synthesis.provenance_by_facet == {}
    assert [(refusal.assertion_id, refusal.rule, refusal.facet) for refusal in result.refusals] == [(bad.id, "M3", None)]


@pytest.mark.parametrize("mode", ("NOETIC_PERENNIAL", "COMPARATIVE", "SOURCE_LITERAL", "ACADEMIC_HISTORICAL", "CREATIVE_GENERATIVE"))
def test_duplicate_assertion_ids_yield_one_canonical_view_under_every_mode(mode: str) -> None:
    """A repeated id -- even carrying a different statement, the shape a genuinely duplicated proposal
    could take -- never doubles an id in ``evidence_ids`` or in any ``readings`` tuple, and never raises
    (NOETIC_PERENNIAL's synthesis validator used to reject the resulting duplicated provenance sets)."""
    first = _assertion(
        "assertion.dup", reading_layer="literal_textual", grounding_mode="primary_text", claim_type="textual", facet=None
    )
    duplicate = first.model_copy(update={"statement": "A duplicate copy of the same id."})
    for pair in ((first, duplicate), (duplicate, first)):
        result = view(pair, mode)
        assert result.evidence_ids.count(first.id) <= 1
        assert all(ids.count(first.id) <= 1 for ids in result.readings.values())


@pytest.mark.parametrize("mode", ("NOETIC_PERENNIAL", "COMPARATIVE", "SOURCE_LITERAL", "ACADEMIC_HISTORICAL", "CREATIVE_GENERATIVE"))
def test_an_exact_duplicate_is_indistinguishable_from_a_single_occurrence(mode: str) -> None:
    first = _assertion(
        "assertion.dup.exact", reading_layer="literal_textual", grounding_mode="primary_text", claim_type="textual", facet=None
    )
    exact_copy = first.model_copy()
    assert view((first, exact_copy), mode) == view((first,), mode)
    assert view((exact_copy, first), mode) == view((first,), mode)


def test_empty_facets_tuple_means_no_narrowing() -> None:
    assertion = _assertion("assertion.facets.empty")
    assert view((assertion,), "NOETIC_PERENNIAL", facets=()) == view((assertion,), "NOETIC_PERENNIAL", facets=None)


def test_a_mode_outside_the_pinned_vocabulary_is_refused() -> None:
    assertion = _assertion("assertion.mode.vocabulary")
    with pytest.raises(ValueError, match="outside the pinned epistemic vocabulary"):
        view((assertion,), "BOGUS_MODE")  # type: ignore[arg-type]


def test_synthesis_seed_is_computed_over_approved_assertions_only() -> None:
    """Isolates the seed computation from the readings/evidence filtering: a non-approved assertion with
    a different statement never widens the statement set the seed is drawn from, so a single approved
    statement still yields that statement as the seed rather than ``None``."""
    approved = _assertion("assertion.seed.approved", status="approved")
    candidate = _assertion("assertion.seed.candidate", status="candidate").model_copy(
        update={"statement": "A candidate-only statement that must not affect the seed."}
    )
    result = view((approved, candidate), "NOETIC_PERENNIAL")
    assert result.synthesis is not None
    assert result.synthesis.seed == approved.statement


def test_m2_source_literal_refusals_are_recorded_over_approved_rows_only() -> None:
    """A candidate-status assertion whose reading layer is not literal-textual is already excluded from
    evidence by its status alone; the M2 refusal ledger does not additionally name it."""
    approved_non_literal = _assertion(
        "assertion.m2.approved", reading_layer="anagogic_mystical", grounding_mode="mystical_perennial", status="approved"
    )
    candidate_non_literal = _assertion(
        "assertion.m2.candidate", reading_layer="anagogic_mystical", grounding_mode="mystical_perennial", status="candidate"
    )
    result = view((approved_non_literal, candidate_non_literal), "SOURCE_LITERAL")
    assert [(refusal.assertion_id, refusal.rule) for refusal in result.refusals] == [(approved_non_literal.id, "M2")]


def test_m4_creative_generative_refusals_are_recorded_over_approved_rows_only() -> None:
    """A candidate-status historical claim is already excluded from evidence by its status alone; the M4
    refusal ledger does not additionally name it."""
    approved_historical = _assertion("assertion.m4.approved", claim_type="historical", status="approved")
    candidate_historical = _assertion("assertion.m4.candidate", claim_type="historical", status="candidate")
    result = view((approved_historical, candidate_historical), "CREATIVE_GENERATIVE")
    assert [(refusal.assertion_id, refusal.rule) for refusal in result.refusals] == [(approved_historical.id, "M4")]


def test_default_epistemic_mode_is_noetic_perennial() -> None:
    assert DEFAULT_EPISTEMIC_MODE == "NOETIC_PERENNIAL"


def test_view_without_a_mode_argument_applies_the_default() -> None:
    """No override at the entry point: ``view`` applies ``NOETIC_PERENNIAL``, carried on both the
    returned presentation and its synthesis."""
    assertion = _assertion("assertion.default")
    result = view((assertion,))
    assert result.mode == "NOETIC_PERENNIAL"
    assert result.synthesis is not None and result.synthesis.mode == "NOETIC_PERENNIAL"


def test_resolve_mode_none_resolves_to_the_default() -> None:
    assert resolve_mode(None) == DEFAULT_EPISTEMIC_MODE


@pytest.mark.parametrize("mode", ("ACADEMIC_HISTORICAL", "SOURCE_LITERAL", "COMPARATIVE", "CREATIVE_GENERATIVE", "NOETIC_PERENNIAL"))
def test_resolve_mode_honours_an_explicit_pinned_member(mode: str) -> None:
    assert resolve_mode(mode) == mode


@pytest.mark.parametrize("value", ("noetic", "", "NOETIC_PERENNIAL ", "bogus"))
def test_resolve_mode_refuses_an_unknown_value_by_name_rather_than_substituting_it(value: str) -> None:
    with pytest.raises(ValueError, match="outside the pinned epistemic vocabulary"):
        resolve_mode(value)


def test_noetic_high_historical_low_never_raises_historical_evidence_or_lowers_noetic_authority_across_modes() -> None:
    """A noetic-HIGH / historical-LOW correspondence is a reading and admitted evidence under the
    default (no override); refused as evidence with M1 under ACADEMIC_HISTORICAL; absent under
    SOURCE_LITERAL. Its own axes never move -- no code path here raises ``historical_evidence`` or
    lowers ``noetic_authority``."""
    assertion = _assertion("assertion.non-demotion", historical_evidence="LOW", noetic_authority="HIGH")

    default_view = view((assertion,))
    assert default_view.mode == "NOETIC_PERENNIAL"
    assert assertion.id in default_view.evidence_ids

    historical_view = view((assertion,), "ACADEMIC_HISTORICAL")
    assert assertion.id not in historical_view.evidence_ids
    assert [(refusal.assertion_id, refusal.rule) for refusal in historical_view.refusals] == [(assertion.id, "M1")]

    literal_view = view((assertion,), "SOURCE_LITERAL")
    assert assertion.id not in literal_view.evidence_ids

    assert assertion.axes.historical_evidence == "LOW"
    assert assertion.axes.noetic_authority == "HIGH"
