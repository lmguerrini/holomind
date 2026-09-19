"""HOLISTIC_NOETIC_SYNTHESIS: a pure, deterministic composition over one mode's own view of distinct
approved assertions -- never a canonical record, never persisted, and never a second source of evidence.

``compose_synthesis`` reads nothing from storage, the network, or an LLM: its only inputs are a
``ModeView`` already computed by ``holomind.epistemic.modes.view``, the assertions that view was computed
from, and the caller's own seed ids and lens projections. It never approves, creates, or elevates a
canonical record; a bridge is admitted only through the existing, unmodified bridge-refusal predicates a
correspondence is already checked against elsewhere.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from ..domain.epistemic import Assertion
from ..domain.identity import CanonicalId, Sha256, content_hash
from ..domain.vocabularies import EpistemicMode, GraphRelationFamily, GroundingMode, NoeticFacet
from .bridges import (
    BridgeRefusal,
    cross_tradition_identity_without_academic,
    evidence_not_preservable,
    historical_without_evidence,
    research_support_only,
    similarity_only,
    visibility_boundary,
)
from .modes import ModeRefusal, ModeView

if TYPE_CHECKING:
    from ..mathesis.lens_runtime import LensProjection

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

RELATING_FAMILIES: tuple[GraphRelationFamily, ...] = (
    "corresponds_to",
    "harmonizes_with",
    "mirrors",
    "combines_with",
    "encodes",
    "manifests_as",
)

_DIFFERENCE_AXES: tuple[Literal["facet", "grounding_mode", "claim_type"], ...] = (
    "facet",
    "grounding_mode",
    "claim_type",
)

_LIMIT_SOURCE_ORDER: Mapping[str, int] = {"boundary": 0, "mode_refusal": 1, "bridge_refusal": 2}

_TRANSFORM_VERSION = "1.0.0"


def _facet(assertion: Assertion) -> str:
    """The same "own facet, or NOT_APPLICABLE" rule ``holomind.epistemic.modes`` already applies."""
    return assertion.noetic_facet or "NOT_APPLICABLE"


def _axis_value(assertion: Assertion, axis: str) -> str:
    return _facet(assertion) if axis == "facet" else str(getattr(assertion, axis))


class SynthesisReading(BaseModel):
    """One contributing assertion's own facet, the lenses that drew on it, and its citation ids."""

    model_config = _MODEL_CONFIG

    assertion_id: CanonicalId
    facet: NoeticFacet
    lens_ids: tuple[CanonicalId, ...]
    citation_ids: tuple[CanonicalId, ...]
    regenerable: Literal[True] = True


class SynthesisBridge(BaseModel):
    """An approved relating assertion admitted as evidence, connecting at least two contributing
    readings, and refused by none of the existing bridge predicates."""

    model_config = _MODEL_CONFIG

    assertion_id: CanonicalId
    relation_family: GraphRelationFamily
    participants: tuple[CanonicalId, ...]
    grounding_mode: GroundingMode
    facet: NoeticFacet
    regenerable: Literal[True] = True


class SynthesisDifference(BaseModel):
    """A real difference between two contributing assertions that share a participant: computed, never
    inferred, and never suppressed."""

    model_config = _MODEL_CONFIG

    left_assertion_id: CanonicalId
    right_assertion_id: CanonicalId
    shared_participants: tuple[CanonicalId, ...]
    differs_in: tuple[Literal["facet", "grounding_mode", "claim_type"], ...]
    regenerable: Literal[True] = True


class SynthesisLimit(BaseModel):
    """A boundary the synthesis names rather than silently crossing: a contributing assertion's own
    interpretation boundary, a mode refusal, or a bridge refusal."""

    model_config = _MODEL_CONFIG

    source: Literal["boundary", "mode_refusal", "bridge_refusal"]
    reference_id: CanonicalId | None
    text: str
    regenerable: Literal[True] = True


class SynthesisConfiguration(BaseModel):
    """The integrated result other layers consume: every reading and bridge, ordered, plus the bridge
    ids and the seed this configuration is drawn from."""

    model_config = _MODEL_CONFIG

    members: tuple[tuple[CanonicalId, NoeticFacet, CanonicalId | None, Literal["reading", "bridge"]], ...]
    bridge_ids: tuple[CanonicalId, ...]
    seed_ids: tuple[CanonicalId, ...]
    regenerable: Literal[True] = True


class HolisticSynthesis(BaseModel):
    """The default synthesis behaviour of NOETIC_PERENNIAL: a derived, regenerable composition over one
    mode's own view. Never a canonical record; no repository accepts one (see the structural test
    mirroring ``RankingFeature``'s)."""

    model_config = _MODEL_CONFIG

    mode: EpistemicMode
    seed_ids: tuple[CanonicalId, ...]
    readings_by_facet: Mapping[str, tuple[CanonicalId, ...]]
    readings_by_lens: Mapping[str, tuple[CanonicalId, ...]]
    bridges: tuple[SynthesisBridge, ...]
    differences: tuple[SynthesisDifference, ...]
    limits: tuple[SynthesisLimit, ...]
    configuration: SynthesisConfiguration
    provenance: tuple[SynthesisReading, ...]
    partial_reason: str | None
    derivation_key: Sha256
    regenerable: Literal[True] = True

    @model_validator(mode="after")
    def provenance_is_disjoint_and_matches_readings_by_facet(self) -> HolisticSynthesis:
        grouped: dict[str, list[str]] = {}
        for reading in self.provenance:
            grouped.setdefault(reading.facet, []).append(reading.assertion_id)
        flattened = [identifier for identifiers in grouped.values() for identifier in identifiers]
        if len(flattened) != len(set(flattened)):
            raise ValueError("synthesis provenance must be disjoint")
        actual = {facet: tuple(sorted(ids)) for facet, ids in grouped.items()}
        expected = {facet: tuple(sorted(ids)) for facet, ids in self.readings_by_facet.items()}
        if actual != expected:
            raise ValueError("synthesis provenance must equal readings_by_facet exactly")
        return self


def _derived_seed_ids(contributing: Sequence[Assertion]) -> tuple[str, ...]:
    if not contributing:
        return ()
    participant_sets = [
        frozenset(participant.entity_id for participant in assertion.participants) for assertion in contributing
    ]
    shared = participant_sets[0]
    for participants in participant_sets[1:]:
        shared = shared & participants
    return tuple(sorted(shared))


def _differences(contributing: Sequence[Assertion]) -> tuple[SynthesisDifference, ...]:
    ordered = sorted(contributing, key=lambda assertion: assertion.id)
    differences: list[SynthesisDifference] = []
    for left, right in combinations(ordered, 2):
        left_participants = {participant.entity_id for participant in left.participants}
        right_participants = {participant.entity_id for participant in right.participants}
        shared = left_participants & right_participants
        if not shared:
            continue
        axes = tuple(axis for axis in _DIFFERENCE_AXES if _axis_value(left, axis) != _axis_value(right, axis))
        if axes:
            differences.append(
                SynthesisDifference(
                    left_assertion_id=left.id,
                    right_assertion_id=right.id,
                    shared_participants=tuple(sorted(shared)),
                    differs_in=axes,
                )
            )
    return tuple(differences)


def _admitted_bridges(
    assertions_by_id: Mapping[str, Assertion],
    evidence_ids: Sequence[str],
    candidate_ids: set[str],
    contributing: Sequence[Assertion],
) -> tuple[tuple[SynthesisBridge, ...], tuple[SynthesisLimit, ...]]:
    contributing_by_id = {assertion.id: assertion for assertion in contributing}
    bridges: list[SynthesisBridge] = []
    limits: list[SynthesisLimit] = []
    for assertion_id in sorted(set(evidence_ids) & candidate_ids):
        assertion = assertions_by_id.get(assertion_id)
        if assertion is None or assertion.predicate.relation_family not in RELATING_FAMILIES:
            continue
        own_participants = {participant.entity_id for participant in assertion.participants}
        related_ids = {
            other_id
            for other_id, other in contributing_by_id.items()
            if other_id != assertion_id
            and own_participants & {participant.entity_id for participant in other.participants}
        }
        if len(related_ids) < 2:
            continue
        refusal: BridgeRefusal | None = None
        for predicate in (
            similarity_only,
            historical_without_evidence,
            evidence_not_preservable,
            research_support_only,
            cross_tradition_identity_without_academic,
        ):
            refusal = predicate(assertion)
            if refusal is not None:
                break
        if refusal is None:
            for other_id in sorted(related_ids):
                refusal = visibility_boundary(assertion, contributing_by_id[other_id])
                if refusal is not None:
                    break
        if refusal is not None:
            limits.append(
                SynthesisLimit(
                    source="bridge_refusal", reference_id=assertion_id, text=f"{refusal.rule}: {refusal.message}"
                )
            )
            continue
        bridges.append(
            SynthesisBridge(
                assertion_id=assertion_id,
                relation_family=assertion.predicate.relation_family,
                participants=tuple(sorted(own_participants)),
                grounding_mode=assertion.grounding_mode,
                facet=_facet(assertion),
            )
        )
    return tuple(sorted(bridges, key=lambda bridge: bridge.assertion_id)), tuple(limits)


def _limits(
    contributing: Sequence[Assertion],
    mode_refusals: Sequence[ModeRefusal],
    bridge_refusal_limits: Sequence[SynthesisLimit],
) -> tuple[SynthesisLimit, ...]:
    combined = [
        SynthesisLimit(source="boundary", reference_id=assertion.id, text=assertion.interpretation_boundary)
        for assertion in contributing
    ]
    combined.extend(
        SynthesisLimit(source="mode_refusal", reference_id=refusal.assertion_id, text=refusal.message)
        for refusal in mode_refusals
    )
    combined.extend(bridge_refusal_limits)
    return tuple(
        sorted(combined, key=lambda limit: (_LIMIT_SOURCE_ORDER[limit.source], limit.reference_id or "", limit.text))
    )


def _readings_by_lens(
    projections: Sequence[LensProjection],
    contributing_ids: Sequence[str],
) -> dict[str, tuple[str, ...]]:
    """Every projection's provenance narrowed to the ids that actually contributed (a candidate-status or
    unseen id a projection names never appears), keyed by lens id, and returned in lens-id order so the
    result is byte-identical whatever order ``projections`` arrived in. A repeated lens id among
    ``projections`` is a caller defect, refused by name rather than silently keeping the last one."""
    contributing = set(contributing_ids)
    readings: dict[str, tuple[str, ...]] = {}
    for projection in projections:
        if projection.lens_id in readings:
            raise ValueError(f"duplicate lens id {projection.lens_id!r} among projections")
        readings[projection.lens_id] = tuple(sorted(contributing.intersection(projection.provenance)))
    return dict(sorted(readings.items()))


def _configuration(
    contributing: Sequence[Assertion],
    readings_by_lens: Mapping[str, tuple[str, ...]],
    bridges: Sequence[SynthesisBridge],
    seed_ids: Sequence[str],
) -> SynthesisConfiguration:
    members: list[tuple[str, str, str | None, str]] = []
    for assertion in contributing:
        facet = _facet(assertion)
        lens_ids = sorted(lens_id for lens_id, ids in readings_by_lens.items() if assertion.id in ids)
        if lens_ids:
            members.extend((assertion.id, facet, lens_id, "reading") for lens_id in lens_ids)
        else:
            members.append((assertion.id, facet, None, "reading"))
    for bridge in bridges:
        members.append((bridge.assertion_id, bridge.facet, None, "bridge"))
    ordered_members = tuple(sorted(members, key=lambda member: (member[1], member[2] or "", member[0])))
    return SynthesisConfiguration(
        members=ordered_members,
        bridge_ids=tuple(sorted(bridge.assertion_id for bridge in bridges)),
        seed_ids=tuple(seed_ids),
    )


def _derivation_key(
    mode: str,
    seed_ids: Sequence[str],
    contributing_ids: Sequence[str],
    projection_lens_ids: Sequence[str],
    bridge_ids: Sequence[str],
) -> str:
    return content_hash(
        {
            "transform_kind": "synthesis",
            "transform_version": _TRANSFORM_VERSION,
            "mode": mode,
            "seed_ids": list(seed_ids),
            "contributing_ids": list(contributing_ids),
            "projection_ids": list(projection_lens_ids),
            "bridge_ids": list(bridge_ids),
        }
    )


def _partial_reason(
    contributing: Sequence[Assertion],
    resolved_seed_ids: Sequence[str],
    view: ModeView,
) -> str | None:
    if len(contributing) < 2:
        return "fewer than two distinct approved contributions"
    if not resolved_seed_ids:
        return "no common seed among the contributing assertions"
    if view.synthesis is None:
        return f"mode {view.mode} emits no holistic synthesis"
    return None


def compose_synthesis(
    view: ModeView,
    assertions: Sequence[Assertion],
    *,
    seed_ids: Sequence[str] | None = None,
    projections: Sequence[LensProjection] = (),
    bridges_admitted: Sequence[str] | None = None,
) -> HolisticSynthesis:
    """Compose ``HOLISTIC_NOETIC_SYNTHESIS`` over ``view`` and the ``assertions`` it was computed from.

    Contributing assertions are exactly the ids the view's own readings already admitted -- never the raw
    ``assertions`` sequence re-scanned by status -- so a candidate-status row can never contribute.
    ``bridges_admitted``, when given, narrows the bridge candidate pool to that id set; it never widens
    admission past the view's own ``evidence_ids`` or past the existing bridge-refusal predicates. A
    repeated id among ``assertions`` and a reading id the view names but ``assertions`` does not carry are
    both caller defects, refused by name before anything else runs.
    """
    assertions_by_id: dict[str, Assertion] = {}
    for assertion in assertions:
        if assertion.id in assertions_by_id:
            raise ValueError(f"duplicate assertion id {assertion.id!r} among synthesis inputs")
        assertions_by_id[assertion.id] = assertion

    contributing_ids = sorted({identifier for ids in view.readings.values() for identifier in ids})
    missing_ids = sorted(identifier for identifier in contributing_ids if identifier not in assertions_by_id)
    if missing_ids:
        raise ValueError(f"view names an assertion absent from the supplied sequence: {missing_ids[0]!r}")
    contributing = [assertions_by_id[identifier] for identifier in contributing_ids]

    readings_by_facet = {facet: ids for facet, ids in view.readings.items() if ids}
    readings_by_lens = _readings_by_lens(projections, contributing_ids)

    provenance = tuple(
        SynthesisReading(
            assertion_id=assertion.id,
            facet=_facet(assertion),
            lens_ids=tuple(sorted(lens_id for lens_id, ids in readings_by_lens.items() if assertion.id in ids)),
            citation_ids=tuple(sorted(citation.id for citation in assertion.evidence)),
        )
        for assertion in sorted(contributing, key=lambda assertion: assertion.id)
    )

    resolved_seed_ids = (
        tuple(sorted(set(seed_ids))) if seed_ids is not None else _derived_seed_ids(contributing)
    )

    candidate_ids = set(bridges_admitted) if bridges_admitted is not None else set(view.evidence_ids)
    bridges, bridge_refusal_limits = _admitted_bridges(
        assertions_by_id, view.evidence_ids, candidate_ids, contributing
    )

    differences = _differences(contributing)
    limits = _limits(contributing, view.refusals, bridge_refusal_limits)
    configuration = _configuration(contributing, readings_by_lens, bridges, resolved_seed_ids)
    partial_reason = _partial_reason(contributing, resolved_seed_ids, view)
    derivation = _derivation_key(
        view.mode,
        resolved_seed_ids,
        contributing_ids,
        tuple(sorted(readings_by_lens)),
        tuple(bridge.assertion_id for bridge in bridges),
    )

    return HolisticSynthesis(
        mode=view.mode,
        seed_ids=resolved_seed_ids,
        readings_by_facet=readings_by_facet,
        readings_by_lens=readings_by_lens,
        bridges=bridges,
        differences=differences,
        limits=limits,
        configuration=configuration,
        provenance=provenance,
        partial_reason=partial_reason,
        derivation_key=derivation,
    )
