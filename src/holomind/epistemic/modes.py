"""Pure presentations of one canonical assertion state under five epistemic modes."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from ..domain.epistemic import Assertion
from ..domain.vocabularies import EPISTEMIC_MODE, NOETIC_FACET, EpistemicMode, NoeticFacet

# Not part of the pinned contracts (contrast ``EPISTEMIC_MODE``, generated from them): the effective
# default a run applies when no override is given. A constant beside the vocabulary, never a member of
# it; defined here, beside ``resolve_mode``, rather than in the generated ``domain.vocabularies`` module.
DEFAULT_EPISTEMIC_MODE: EpistemicMode = "NOETIC_PERENNIAL"

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True)
_NOETIC_FACETS: frozenset[str] = frozenset(
    {"mystical_experiential", "perennial_traditional", "symbolic_analogical"}
)
_HISTORICAL_GROUNDING: frozenset[str] = frozenset({"primary_text", "academic"})


class ModeRefusal(BaseModel):
    """A mode's explanation for withholding an assertion from a presentation.

    ``assertion_id`` names the refused assertion when one exists. A caller-supplied facet outside the
    pinned vocabulary (passed to ``view`` itself, not carried by any assertion) has no assertion to name:
    ``assertion_id`` is then ``None`` and ``facet`` names the offending value instead.
    """

    model_config = _MODEL_CONFIG

    assertion_id: str | None
    rule: Literal["M1", "M2", "M3", "M4"]
    message: str
    facet: str | None = None


class Synthesis(BaseModel):
    """A holistic seed whose facet provenance is never merged."""

    model_config = _MODEL_CONFIG

    mode: EpistemicMode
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
    """``facets=None`` and ``facets=()`` both mean no narrowing: an empty sequence names no facet to
    narrow to, so it is never mistaken for a request that excludes everything."""
    if not facets:
        return list(assertions), ()
    requested = tuple(str(facet) for facet in facets)
    invalid = tuple(sorted(set(requested).difference(NOETIC_FACET)))
    refusals = tuple(
        ModeRefusal(
            assertion_id=None,
            rule="M3",
            facet=facet,
            message="the requested facet is outside the pinned noetic vocabulary",
        )
        for facet in invalid
    )
    allowed = set(requested).intersection(NOETIC_FACET)
    return [assertion for assertion in assertions if _facet(assertion) in allowed], refusals


def _deduplicated(assertions: Sequence[Assertion]) -> list[Assertion]:
    """First occurrence wins for a repeated id, so every mode returns one canonical view for a sequence
    that names the same assertion more than once."""
    seen: set[str] = set()
    deduplicated: list[Assertion] = []
    for assertion in assertions:
        if assertion.id in seen:
            continue
        seen.add(assertion.id)
        deduplicated.append(assertion)
    return deduplicated


def _facet_is_valid(assertion: Assertion) -> bool:
    facet = assertion.noetic_facet
    return facet is None or facet in NOETIC_FACET


def _validated_facets(assertions: Sequence[Assertion]) -> tuple[list[Assertion], tuple[ModeRefusal, ...]]:
    """Refuse -- and exclude from evidence, readings and synthesis alike -- any assertion whose own
    ``noetic_facet`` is outside the pinned vocabulary (reachable only through an in-process bypass; the
    store never holds such a row)."""
    valid: list[Assertion] = []
    refusals: list[ModeRefusal] = []
    for assertion in assertions:
        if _facet_is_valid(assertion):
            valid.append(assertion)
        else:
            refusals.append(
                ModeRefusal(assertion_id=assertion.id, rule="M3", message="facet outside the pinned vocabulary")
            )
    return valid, tuple(refusals)


def _sorted_refusals(refusals: Sequence[ModeRefusal]) -> tuple[ModeRefusal, ...]:
    return tuple(
        sorted(refusals, key=lambda refusal: (refusal.assertion_id is None, refusal.assertion_id or "", refusal.facet or "", refusal.rule))
    )


def _historical_refusal(assertion: Assertion) -> ModeRefusal:
    return ModeRefusal(
        assertion_id=assertion.id,
        rule="M1",
        message="noetic correspondence is not evidence of historical dependence",
    )


def resolve_mode(override: str | None) -> EpistemicMode:
    """The single place a run turns an optional external choice into the mode it actually applies:
    ``None`` resolves to :data:`DEFAULT_EPISTEMIC_MODE`; a pinned member resolves to itself; anything
    else is refused by name -- never silently substituted."""
    if override is None:
        return DEFAULT_EPISTEMIC_MODE
    if override in EPISTEMIC_MODE:
        return override  # type: ignore[return-value]
    raise ValueError(f"mode {override!r} is outside the pinned epistemic vocabulary {EPISTEMIC_MODE}")


def view(
    assertions: Sequence[Assertion],
    mode: EpistemicMode = DEFAULT_EPISTEMIC_MODE,
    facets: Sequence[NoeticFacet] | None = None,
) -> ModeView:
    """Present ``assertions`` under one mode without reading storage, time, or external state.

    Every emitted identifier and mapping key is sorted, so equivalent input sequences produce an equal
    result regardless of dictionary order.  The caller controls assertion order only where no policy
    distinction exists; identifiers make the returned view canonical.
    """
    if mode not in EPISTEMIC_MODE:
        raise ValueError("mode is outside the pinned epistemic vocabulary")
    deduplicated = _deduplicated(assertions)
    facet_valid, facet_invalid_refusals = _validated_facets(deduplicated)
    selected, requested_refusals = _requested_assertions(facet_valid, facets)
    selected = sorted(selected, key=lambda assertion: assertion.id)
    facet_refusals = facet_invalid_refusals + requested_refusals
    approved = [assertion for assertion in selected if assertion.status == "approved"]

    if mode == "SOURCE_LITERAL":
        literal_approved = [assertion for assertion in approved if assertion.reading_layer == "literal_textual"]
        refusals = list(facet_refusals)
        refusals.extend(
            ModeRefusal(
                assertion_id=assertion.id,
                rule="M2",
                message="SOURCE_LITERAL exposes literal textual readings only",
            )
            # Only approved rows are named in the M2 refusal ledger: a non-approved assertion is already
            # excluded from evidence by its status alone, never by this mode's own reading-layer policy,
            # so it never appears here either.
            for assertion in approved
            if assertion.reading_layer != "literal_textual"
        )
        evidence = tuple(sorted(assertion.id for assertion in literal_approved))
        return ModeView(
            mode=mode,
            evidence_ids=evidence,
            readings={"NOT_APPLICABLE": evidence},
            refusals=_sorted_refusals(refusals),
            synthesis=None,
        )

    readings = _group_readings(approved)
    if mode == "ACADEMIC_HISTORICAL":
        refusals = list(facet_refusals)
        evidence: list[str] = []
        for assertion in approved:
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
            refusals=_sorted_refusals(refusals),
            synthesis=None,
        )

    if mode == "CREATIVE_GENERATIVE":
        refusals = list(facet_refusals)
        # Only approved rows are named in the M4 refusal ledger, for the same reason SOURCE_LITERAL's M2
        # ledger is: a non-approved assertion is already excluded from evidence by its status alone.
        for assertion in approved:
            if assertion.claim_type == "historical":
                refusals.append(
                    ModeRefusal(
                        assertion_id=assertion.id,
                        rule="M4",
                        message="historical claims are not evidence under CREATIVE_GENERATIVE",
                    )
                )
        evidence = tuple(sorted(assertion.id for assertion in approved if assertion.claim_type != "historical"))
        return ModeView(
            mode=mode,
            evidence_ids=evidence,
            readings=readings,
            refusals=_sorted_refusals(refusals),
            synthesis=None,
        )

    evidence = tuple(sorted(assertion.id for assertion in approved))
    if mode == "COMPARATIVE":
        return ModeView(
            mode=mode,
            evidence_ids=evidence,
            readings=readings,
            refusals=_sorted_refusals(facet_refusals),
            synthesis=None,
        )

    # NOETIC_PERENNIAL is holistic: its provenance is carried by each facet, never flattened into a
    # synthetic fourth facet.  NOT_APPLICABLE remains a reading category when supplied by canonical state.
    provenance = {facet: ids for facet, ids in readings.items()}
    statements = {assertion.statement for assertion in approved}
    seed = next(iter(statements)) if len(statements) == 1 else None
    return ModeView(
        mode=mode,
        evidence_ids=evidence,
        readings=readings,
        refusals=_sorted_refusals(facet_refusals),
        synthesis=Synthesis(mode=mode, seed=seed, provenance_by_facet=provenance),
    )
