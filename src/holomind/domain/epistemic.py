"""Epistemic-layer records for n-ary, locator-grounded assertions."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from ._base import CanonicalRecord
from .documentary import Citation
from .identity import (
    CanonicalId,
    IsoDateOrDatetime,
    NonNegativeSafeInt,
    Rfc3339,
    Semver,
    Sha256,
    iso_date_or_datetime_is_ordered,
)
from .internal_vocabularies import (
    CandidateDisposition,
    ConfigurationKind,
    ParticipantRole,
    TransformKind,
    Visibility,
)
from .vocabularies import (
    AssertionStatus,
    ClaimType,
    EpistemicAxisValue,
    GraphRelationFamily,
    GroundingMode,
    NoeticFacet,
    ReadingLayer,
    RightsClass,
    TemporalAnswer,
)


class Predicate(CanonicalRecord):
    """A normalized relation with an optional source-language operator."""

    relation_family: GraphRelationFamily
    historical_operator: str | None = None
    normalized_operator: str


class Participant(CanonicalRecord):
    """An entity's typed role in an assertion or ordered configuration."""

    entity_id: CanonicalId
    role: ParticipantRole
    position: NonNegativeSafeInt | None = None


class EpistemicAxes(CanonicalRecord):
    """Six independent typed axes; they intentionally cannot contain a scalar confidence."""

    historical_evidence: EpistemicAxisValue
    noetic_authority: EpistemicAxisValue
    perennial_resonance: EpistemicAxisValue
    symbolic_resonance: EpistemicAxisValue
    lens_relevance: EpistemicAxisValue
    creative_potential: EpistemicAxisValue


class Provenance(CanonicalRecord):
    distillation_run_id: CanonicalId | None = None
    model_fingerprint: str | None = None
    prompt_fingerprint: str | None = None
    reviewer_id: CanonicalId | None = None
    derivation_key: Sha256 | None = None
    # The field names an importer filled in place of an absent value, so a caller can see what was
    # stated by the source document and what was supplied by the import boundary instead. Closed to
    # the fields an import can actually default, not any string: this is a positive assertion about
    # what was filled, never an open-ended label.
    defaulted_at_import: tuple[Literal["reading_layer", "temporal"], ...] = ()


class Temporal(CanonicalRecord):
    valid_from: IsoDateOrDatetime | None = None
    valid_to: IsoDateOrDatetime | None = None
    temporal_answer: TemporalAnswer

    @model_validator(mode="after")
    def validity_is_ordered(self) -> Temporal:
        if not iso_date_or_datetime_is_ordered(self.valid_from, self.valid_to):
            raise ValueError("valid_to must not precede valid_from")
        return self


def _enforce_epistemic_contract_invariants(record: Assertion | Configuration) -> None:
    """The epistemic invariants shared by ``Assertion`` and ``Configuration``: a mathematical claim
    requires ``formal_computation`` grounding and at least one evidence id, an approved status requires
    at least one evidence id, evidence ids are unique, and a record never supersedes itself."""
    if record.claim_type == "mathematical" and (
        record.grounding_mode != "formal_computation" or not record.evidence
    ):
        raise ValueError("mathematical assertions require formal_computation grounding and evidence")
    if record.status == "approved" and not record.evidence:
        raise ValueError("approved assertions require evidence")
    evidence_ids = [citation.id for citation in record.evidence]
    if len(evidence_ids) != len(set(evidence_ids)):
        raise ValueError("evidence ids must be unique")
    supersedes = getattr(record, "supersedes", None)
    if supersedes is not None and supersedes == record.id:
        raise ValueError("a record cannot supersede itself")


class Assertion(CanonicalRecord):
    id: CanonicalId
    statement: str = Field(min_length=1)
    predicate: Predicate
    participants: tuple[Participant, ...] = Field(min_length=1)
    claim_type: ClaimType
    reading_layer: ReadingLayer
    grounding_mode: GroundingMode
    axes: EpistemicAxes
    noetic_facet: NoeticFacet | None = None
    evidence: tuple[Citation, ...] = ()
    provenance: Provenance
    temporal: Temporal
    recorded_at: Rfc3339
    status: AssertionStatus
    interpretation_boundary: str = Field(min_length=1)
    visibility: Visibility
    rights_class: RightsClass
    public_export_allowed: bool
    aliases: tuple[str, ...] = ()
    supersedes: CanonicalId | None = None

    @model_validator(mode="after")
    def enforce_contract_invariants(self) -> Assertion:
        _enforce_epistemic_contract_invariants(self)
        return self


class Configuration(CanonicalRecord):
    """An n-ary arrangement whose positions are ordered, complete, and append-only."""

    id: CanonicalId
    aliases: tuple[str, ...] = ()
    statement: str = Field(min_length=1)
    predicate: Predicate = Predicate(relation_family="UNKNOWN", normalized_operator="configures")
    positions: tuple[Participant, ...] = Field(min_length=1)
    claim_type: ClaimType = "UNKNOWN"
    reading_layer: ReadingLayer = "UNKNOWN"
    grounding_mode: GroundingMode = "UNKNOWN"
    axes: EpistemicAxes = EpistemicAxes(
        historical_evidence="UNKNOWN",
        noetic_authority="UNKNOWN",
        perennial_resonance="UNKNOWN",
        symbolic_resonance="UNKNOWN",
        lens_relevance="UNKNOWN",
        creative_potential="UNKNOWN",
    )
    noetic_facet: NoeticFacet = "NOT_APPLICABLE"
    evidence: tuple[Citation, ...] = ()
    configuration_kind: ConfigurationKind
    operators: tuple[str, ...] = ()
    provenance: Provenance
    temporal: Temporal
    recorded_at: Rfc3339
    status: AssertionStatus = "candidate"
    interpretation_boundary: str = Field(
        default="Configuration records an ordered arrangement.", min_length=1
    )
    visibility: Visibility
    rights_class: RightsClass
    public_export_allowed: bool

    @model_validator(mode="after")
    def positions_are_ordered_and_complete(self) -> Configuration:
        values = [participant.position for participant in self.positions]
        if any(value is None for value in values) or values != list(range(len(values))):
            raise ValueError("configuration positions must be sorted, present, and gap-free from zero")
        return self

    @model_validator(mode="after")
    def enforce_contract_invariants(self) -> Configuration:
        _enforce_epistemic_contract_invariants(self)
        return self


class Claim(CanonicalRecord):
    id: CanonicalId
    assertion_id: CanonicalId
    aliases: tuple[str, ...] = ()
    statement: str | None = None


class Interpretation(CanonicalRecord):
    id: CanonicalId
    assertion_id: CanonicalId
    aliases: tuple[str, ...] = ()
    interpretation_boundary: str


class Correspondence(CanonicalRecord):
    id: CanonicalId
    members: tuple[CanonicalId, ...] = Field(min_length=2)
    shared_time: Temporal | None = None
    temporal_answer: TemporalAnswer
    aliases: tuple[str, ...] = ()


class Transformation(CanonicalRecord):
    id: CanonicalId
    inputs: tuple[CanonicalId, ...]
    transform_kind: TransformKind
    transform_version: Semver
    derivation_key: Sha256
    aliases: tuple[str, ...] = ()


class SpecificationRecord(CanonicalRecord):
    id: CanonicalId
    specification: str
    aliases: tuple[str, ...] = ()


class ReviewDecision(CanonicalRecord):
    id: CanonicalId
    candidate_id: CanonicalId
    decision: CandidateDisposition
    reviewer_id: CanonicalId
    recorded_at: Rfc3339
    temporal: Temporal
    rationale: str
