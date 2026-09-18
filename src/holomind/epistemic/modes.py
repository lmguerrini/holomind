"""Pure presentations of one canonical assertion state under five epistemic modes."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from ..domain.epistemic import Assertion
from ..domain.vocabularies import EPISTEMIC_MODE, NOETIC_FACET, EpistemicMode, NoeticFacet

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True)
_NOETIC_FACETS: frozenset[str] = frozenset(
    {"mystical_experiential", "perennial_traditional", "symbolic_analogical"}
)
_HISTORICAL_GROUNDING: frozenset[str] = frozenset({"primary_text", "academic"})


class ModeRefusal(BaseModel):
    """A mode's explanation for withholding an assertion from a presentation."""

    model_config = _MODEL_CONFIG

    assertion_id: str
    rule: Literal["M1", "M2", "M3", "M4"]
    message: str


class Synthesis(BaseModel):
    """A holistic seed whose facet provenance is never merged."""

    model_config = _MODEL_CONFIG

    seed: str | None
    provenance_by_facet: Mapping[str, tuple[str, ...]]


class ModeView(BaseModel):
    """A deterministic policy view: evidence, readings, refusals, and optional synthesis."""

    model_config = _MODEL_CONFIG

    mode: EpistemicMode
    evidence_ids: tuple[str, ...]
    readings: Mapping[str, tuple[str, ...]]
    refusals: tuple[ModeRefusal, ...]
    synthesis: Synthesis | None

    @model_validator(mode="after")
    def synthesis_provenance_is_separate_and_complete(self) -> ModeView:
        """A synthesis has exactly the separate assertion sets exposed by its facet readings."""
        if self.synthesis is None:
            return self
        provenance = tuple(self.synthesis.provenance_by_facet.values())
        flattened = tuple(item for items in provenance for item in items)
        if len(flattened) != len(set(flattened)):
            raise ValueError("synthesis provenance sets must be disjoint")
        readings = tuple(item for items in self.readings.values() for item in items)
        if set(flattened) != set(readings):
            raise ValueError("synthesis provenance must equal the exposed readings")
        return self


def _facet(assertion: Assertion) -> str:
    return assertion.noetic_facet or "NOT_APPLICABLE"


def _group_readings(assertions: Sequence[Assertion]) -> dict[str, tuple[str, ...]]:
    grouped: defaultdict[str, list[str]] = defaultdict(list)
    for assertion in assertions:
        grouped[_facet(assertion)].append(assertion.id)
    return {facet: tuple(sorted(ids)) for facet, ids in sorted(grouped.items())}


def _requested_assertions(
    assertions: Sequence[Assertion], facets: Sequence[NoeticFacet] | None
) -> tuple[list[Assertion], tuple[ModeRefusal, ...]]:
    if facets is None:
        return list(assertions), ()
    requested = tuple(str(facet) for facet in facets)
    invalid = tuple(sorted(set(requested).difference(NOETIC_FACET)))
    refusals = tuple(
        ModeRefusal(
            assertion_id=facet,
            rule="M3",
            message="the requested facet is outside the pinned noetic vocabulary",
        )
        for facet in invalid
    )
    allowed = set(requested).intersection(NOETIC_FACET)
    return [assertion for assertion in assertions if _facet(assertion) in allowed], refusals


def _historical_refusal(assertion: Assertion) -> ModeRefusal:
    return ModeRefusal(
        assertion_id=assertion.id,
        rule="M1",
        message="noetic correspondence is not evidence of historical dependence",
    )


def view(
    assertions: Sequence[Assertion],
    mode: EpistemicMode,
    facets: Sequence[NoeticFacet] | None = None,
) -> ModeView:
    """Present ``assertions`` under one mode without reading storage, time, or external state.

    Every emitted identifier and mapping key is sorted, so equivalent input sequences produce an equal
    result regardless of dictionary order.  The caller controls assertion order only where no policy
    distinction exists; identifiers make the returned view canonical.
    """
    if mode not in EPISTEMIC_MODE:
        raise ValueError("mode is outside the pinned epistemic vocabulary")
    selected, facet_refusals = _requested_assertions(assertions, facets)
    selected = sorted(selected, key=lambda assertion: assertion.id)

    if mode == "SOURCE_LITERAL":
        literal = [assertion for assertion in selected if assertion.reading_layer == "literal_textual"]
        refusals = list(facet_refusals)
        refusals.extend(
            ModeRefusal(
                assertion_id=assertion.id,
                rule="M2",
                message="SOURCE_LITERAL exposes literal textual readings only",
            )
            for assertion in selected
            if assertion.reading_layer != "literal_textual"
        )
        evidence = tuple(sorted(assertion.id for assertion in literal if assertion.status == "approved"))
        return ModeView(
            mode=mode,
            evidence_ids=evidence,
            readings={"NOT_APPLICABLE": tuple(sorted(assertion.id for assertion in literal))},
            refusals=tuple(sorted(refusals, key=lambda refusal: (refusal.assertion_id, refusal.rule))),
            synthesis=None,
        )

    readings = _group_readings(selected)
    if mode == "ACADEMIC_HISTORICAL":
        refusals = list(facet_refusals)
        evidence: list[str] = []
        for assertion in selected:
            if assertion.status != "approved":
                continue
            # A noetic correspondence is refused as proof whatever it claims: it stays a reading, never
            # evidence, under this mode. Only a historical claim with historical grounding is evidence.
            if assertion.grounding_mode in {"mystical_perennial", "symbolic_analogical"}:
                refusals.append(_historical_refusal(assertion))
            elif assertion.claim_type == "historical" and assertion.grounding_mode in _HISTORICAL_GROUNDING:
                evidence.append(assertion.id)
        return ModeView(
            mode=mode,
            evidence_ids=tuple(sorted(evidence)),
            readings=readings,
            refusals=tuple(sorted(refusals, key=lambda refusal: (refusal.assertion_id, refusal.rule))),
            synthesis=None,
        )

    if mode == "CREATIVE_GENERATIVE":
        refusals = list(facet_refusals)
        for assertion in selected:
            if assertion.claim_type == "historical":
                refusals.append(
                    ModeRefusal(
                        assertion_id=assertion.id,
                        rule="M4",
                        message="historical claims are not evidence under CREATIVE_GENERATIVE",
                    )
                )
        evidence = tuple(
            sorted(
                assertion.id
                for assertion in selected
                if assertion.status == "approved" and assertion.claim_type != "historical"
            )
        )
        return ModeView(
            mode=mode,
            evidence_ids=evidence,
            readings=readings,
            refusals=tuple(sorted(refusals, key=lambda refusal: (refusal.assertion_id, refusal.rule))),
            synthesis=None,
        )

    evidence = tuple(sorted(assertion.id for assertion in selected if assertion.status == "approved"))
    if mode == "COMPARATIVE":
        return ModeView(
            mode=mode,
            evidence_ids=evidence,
            readings=readings,
            refusals=facet_refusals,
            synthesis=None,
        )

    # NOETIC_PERENNIAL is holistic: its provenance is carried by each facet, never flattened into a
    # synthetic fourth facet.  NOT_APPLICABLE remains a reading category when supplied by canonical state.
    provenance = {facet: ids for facet, ids in readings.items()}
    statements = {assertion.statement for assertion in selected}
    seed = next(iter(statements)) if len(statements) == 1 else None
    return ModeView(
        mode=mode,
        evidence_ids=evidence,
        readings=readings,
        refusals=facet_refusals,
        synthesis=Synthesis(seed=seed, provenance_by_facet=provenance),
    )
