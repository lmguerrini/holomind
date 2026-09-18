"""Properties of the pure epistemic mode policies."""

from holomind.domain.documentary import Citation
from holomind.domain.epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from holomind.epistemic.modes import view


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
