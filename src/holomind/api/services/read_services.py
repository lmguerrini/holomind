"""Audience-filtered assertion and citation reads.

The quarantine access policy for the internal audience is not recorded, so quarantine and
non-approved assertions are excluded, and a citation's text gate opens only when every rights and
export condition holds. Injected readers must expose exactly `get` and `successor`; an object
exposing anything else is refused at construction.
Readers also expose `successor`; a retired assertion is treated as absent, and a citation's text
gate reads the live head of its manifestation's chain, which must hold the same sha256; the separate
public-export authorisation route of a recorded decision is not modelled, so it never opens a gate.
The head's licence must be in the public build licence allowlist, and `cc_by` or `cc_by_sa` also
needs a non-empty rights statement.
The assertion-level export conditions of the snapshot projector are not applied, because this layer
exports nothing and internal reads include private assertions.
"""

from typing import Literal, Protocol, get_args

from holomind.domain._base import CanonicalRecord
from holomind.domain.documentary import DigitalManifestation, HumanAnchor
from holomind.domain.epistemic import (
    Assertion,
    EpistemicAxes,
    Participant,
    Predicate,
    Provenance,
    Temporal,
)
from holomind.domain.identity import CanonicalId, Rfc3339, Sha256
from holomind.domain.internal_vocabularies import Visibility
from holomind.domain.vocabularies import (
    AssertionStatus,
    ClaimType,
    GroundingMode,
    LicenceIdPublicBuildAllowlist,
    NoeticFacet,
    ReadingLayer,
    RightsClass,
    RightsClassPublicBuildAllowlist,
    TemporalAnswer,
)

INTERNAL_AUDIENCE = "internal"
_CHAIN_WALK_BOUND = 1000


class AudienceRefused(Exception):
    """The requested audience is unavailable."""


class AssertionReader(Protocol):
    def get(self, id: str) -> Assertion | None: ...

    def successor(self, id: str) -> str | None: ...


class ManifestationReader(Protocol):
    def get(self, id: str) -> DigitalManifestation | None: ...

    def successor(self, id: str) -> str | None: ...


class AssertionDTO(CanonicalRecord):
    id: CanonicalId
    statement: str
    predicate: Predicate
    participants: tuple[Participant, ...]
    claim_type: ClaimType
    reading_layer: ReadingLayer
    grounding_mode: GroundingMode
    axes: EpistemicAxes
    noetic_facet: NoeticFacet | None = None
    evidence: tuple[CanonicalId, ...] = ()
    provenance: Provenance
    temporal: Temporal
    recorded_at: Rfc3339
    status: AssertionStatus
    interpretation_boundary: str
    visibility: Visibility
    rights_class: RightsClass
    public_export_allowed: bool
    aliases: tuple[str, ...] = ()
    supersedes: CanonicalId | None = None


class TextGateDTO(CanonicalRecord):
    status: Literal["OPEN", "WITHHELD"]
    reason: str | None


class CitationDTO(CanonicalRecord):
    id: CanonicalId
    manifestation_id: CanonicalId
    content_digest: Sha256
    start_byte: int
    end_byte: int
    human_anchor: HumanAnchor | None = None
    text_gate: TextGateDTO
    quoted_text: str | None
    rights_class: RightsClass
    public_export_allowed: bool
    language: str
    work: str
    edition: str
    temporal_answer: TemporalAnswer


def _require_internal(audience: str) -> None:
    if audience != INTERNAL_AUDIENCE:
        raise AudienceRefused("Audience unavailable")


def _require_query_only(reader: object) -> None:
    names = {"get", "successor"}
    if (
        {name for name in dir(reader) if not name.startswith("_")} != names
        or any(name in getattr(reader, "__dict__", {}) for name in names)
        or any(not hasattr(type(reader), name) for name in names)
    ):
        raise TypeError("a read service accepts only a query-only reader")


class AssertionReadService:
    def __init__(self, assertions: AssertionReader) -> None:
        _require_query_only(assertions)
        self._assertions = assertions

    def get_assertion(self, assertion_id: str, audience: str) -> AssertionDTO | None:
        _require_internal(audience)
        assertion = self._assertions.get(assertion_id)
        if assertion is None or assertion.visibility == "quarantine" or assertion.status != "approved":
            return None
        if self._assertions.successor(assertion_id) is not None:
            return None
        return AssertionDTO(
            id=assertion.id,
            statement=assertion.statement,
            predicate=assertion.predicate,
            participants=assertion.participants,
            claim_type=assertion.claim_type,
            reading_layer=assertion.reading_layer,
            grounding_mode=assertion.grounding_mode,
            axes=assertion.axes,
            noetic_facet=assertion.noetic_facet,
            evidence=tuple(citation.id for citation in assertion.evidence),
            provenance=assertion.provenance,
            temporal=assertion.temporal,
            recorded_at=assertion.recorded_at,
            status=assertion.status,
            interpretation_boundary=assertion.interpretation_boundary,
            visibility=assertion.visibility,
            rights_class=assertion.rights_class,
            public_export_allowed=assertion.public_export_allowed,
            aliases=assertion.aliases,
            supersedes=assertion.supersedes,
        )


class CitationReadService:
    def __init__(
        self, assertions: AssertionReader, manifestations: ManifestationReader
    ) -> None:
        _require_query_only(assertions)
        _require_query_only(manifestations)
        self._assertions = assertions
        self._manifestations = manifestations

    def get_assertion_citations(
        self, assertion_id: str, audience: str
    ) -> tuple[CitationDTO, ...] | None:
        _require_internal(audience)
        assertion = self._assertions.get(assertion_id)
        if assertion is None or assertion.visibility == "quarantine" or assertion.status != "approved":
            return None
        if self._assertions.successor(assertion_id) is not None:
            return None

        result = []
        for citation in assertion.evidence:
            cited = self._manifestations.get(citation.manifestation_id)
            head = None
            if cited is not None:
                current = citation.manifestation_id
                visited = {current}
                for _ in range(_CHAIN_WALK_BOUND):
                    nxt = self._manifestations.successor(current)
                    if nxt is None:
                        head = self._manifestations.get(current)
                        break
                    if nxt in visited:
                        break
                    visited.add(nxt)
                    current = nxt
            # Conservatively require agreement and both export flags for every passage.
            is_open = (
                cited is not None
                and head is not None
                and head.sha256 == cited.sha256
                and head.rights_class == citation.rights_class
                and citation.rights_class in get_args(RightsClassPublicBuildAllowlist)
                and head.public_export_allowed is True
                and citation.public_export_allowed is True
                and head.licence_id in get_args(LicenceIdPublicBuildAllowlist)
                and not (head.licence_id in ("cc_by", "cc_by_sa") and not head.rights_statement)
            )
            result.append(
                CitationDTO(
                    id=citation.id,
                    manifestation_id=citation.manifestation_id,
                    content_digest=citation.content_digest,
                    start_byte=citation.start_byte,
                    end_byte=citation.end_byte,
                    human_anchor=citation.human_anchor,
                    text_gate=TextGateDTO(
                        status="OPEN" if is_open else "WITHHELD", reason=None
                    ),
                    quoted_text=citation.quoted_text if is_open else None,
                    rights_class=citation.rights_class,
                    public_export_allowed=citation.public_export_allowed,
                    language=citation.language,
                    work=citation.work,
                    edition=citation.edition,
                    temporal_answer=citation.temporal_answer,
                )
            )
        return tuple(result)
