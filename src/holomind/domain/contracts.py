"""Pure projections between canonical records and pinned contract document shapes."""

from __future__ import annotations

import json
from collections.abc import Mapping

from pydantic import Field, ValidationError, field_validator, model_validator

from ._base import CanonicalRecord
from .documentary import Citation
from .epistemic import Assertion, EpistemicAxes, Participant, Predicate, Provenance, Temporal
from .identity import CanonicalId, IsoDateOrDatetime, Rfc3339, iso_date_or_datetime_is_ordered
from .vocabularies import (
    AssertionStatus,
    ClaimType,
    GroundingMode,
    NoeticFacet,
    ReadingLayer,
    TemporalAnswer,
)

# The optional keys the pinned schema refuses an explicit JSON null for: each is either absent (not
# stated) or a real member of its vocabulary/shape, never null in between.
_NULL_REFUSED_KEYS = ("reading_layer", "status", "noetic_facet", "temporal", "recorded_at", "supersedes")

# The nested keys of the document's own "temporal" object the pinned schema refuses an explicit JSON
# null for, same as the top-level keys above.
_TEMPORAL_NULL_REFUSED_KEYS = ("valid_from", "valid_to")

# The closed key set of the pinned assertion_v1 document shape; a document key outside this set is
# refused rather than silently ignored. Kept in step with the pinned schema by a contract test that
# reads schemas/assertion_v1.schema.json once and asserts this constant equals its property set.
ASSERTION_V1_KEYS = frozenset(
    {
        "id",
        "statement",
        "claim_type",
        "grounding_mode",
        "reading_layer",
        "epistemic_axes",
        "evidence",
        "interpretation_boundary",
        "status",
        "noetic_facet",
        "temporal",
        "recorded_at",
        "supersedes",
    }
)


class TemporalDocument(CanonicalRecord):
    """A strict domain-side mirror of the pinned document shape's nested ``temporal`` object.

    The pin refuses an explicit JSON null for ``valid_from``/``valid_to`` here just as it does for the
    top-level null-refused keys; the canonical ``Temporal`` keeps admitting one (the Llull witness
    legitimately carries a null there), so this mirror, not ``Temporal`` itself, carries the refusal.
    """

    valid_from: IsoDateOrDatetime | None = None
    valid_to: IsoDateOrDatetime | None = None
    temporal_answer: TemporalAnswer

    @field_validator(*_TEMPORAL_NULL_REFUSED_KEYS, mode="before")
    @classmethod
    def refuse_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("null is not a value the pinned schema admits; omit the key instead")
        return value

    @model_validator(mode="after")
    def validity_is_ordered(self) -> TemporalDocument:
        if not iso_date_or_datetime_is_ordered(self.valid_from, self.valid_to):
            raise ValueError("valid_to must not precede valid_from")
        return self


class AssertionDocument(CanonicalRecord):
    """A strict domain-side mirror of the pinned ``assertion_v1`` document shape.

    Every defect the pinned validator refuses is refused here too: an unknown key (the base record's
    closed shape), a missing required key, a non-member vocabulary value, a malformed pattern-typed
    value, and the schema's own conditional rules — an ``approved`` assertion needs evidence; a
    ``mathematical`` claim needs ``formal_computation`` grounding and evidence. Required keys mirror the
    pinned schema's ``required`` list exactly; every other key is optional, as it is in the schema.

    The domain is properly stricter than the pin in exactly three ways: it refuses a calendar-invalid
    date or datetime (29 February in a non-leap year, year 0000) the pin's pattern alone cannot catch,
    a reversed validity window (``valid_to`` before ``valid_from``), and self-supersession
    (``supersedes`` equal to the document's own ``id``).
    """

    id: CanonicalId
    statement: str = Field(min_length=1)
    claim_type: ClaimType
    grounding_mode: GroundingMode
    reading_layer: ReadingLayer | None = None
    epistemic_axes: EpistemicAxes
    evidence: tuple[CanonicalId, ...]
    interpretation_boundary: str = Field(min_length=1)
    status: AssertionStatus | None = None
    noetic_facet: NoeticFacet | None = None
    temporal: TemporalDocument | None = None
    recorded_at: Rfc3339 | None = None
    supersedes: CanonicalId | None = None

    @field_validator(*_NULL_REFUSED_KEYS, mode="before")
    @classmethod
    def refuse_explicit_null(cls, value: object) -> object:
        # A per-field before-validator, not a model-level one: a model-level before/wrap validator
        # would switch the inner validation to Python mode, where strict mode refuses the JSON list
        # given for the ``evidence`` tuple field.
        if value is None:
            raise ValueError("null is not a value the pinned schema admits; omit the key instead")
        return value

    @model_validator(mode="after")
    def evidence_ids_are_unique(self) -> AssertionDocument:
        if len(self.evidence) != len(set(self.evidence)):
            raise ValueError("evidence ids must be unique")
        return self

    @model_validator(mode="after")
    def refuse_self_supersession(self) -> AssertionDocument:
        if self.supersedes is not None and self.supersedes == self.id:
            raise ValueError("a record cannot supersede itself")
        return self

    @model_validator(mode="after")
    def enforce_contract_conditional_rules(self) -> AssertionDocument:
        if self.status == "approved" and not self.evidence:
            raise ValueError("approved assertions require evidence")
        if self.claim_type == "mathematical" and (
            self.grounding_mode != "formal_computation" or not self.evidence
        ):
            raise ValueError("mathematical assertions require formal_computation grounding and evidence")
        return self


def to_contract_assertion(assertion: Assertion) -> dict:
    """Project an assertion into the closed ``assertion_v1`` document shape.

    ``noetic_facet`` is emitted only when the assertion actually carries one: the vocabulary has no
    undetermined member, so an absent facet is stated by omitting the key, never by a placeholder value.
    """
    document = {
        "id": assertion.id,
        "statement": assertion.statement,
        "claim_type": assertion.claim_type,
        "grounding_mode": assertion.grounding_mode,
        "reading_layer": assertion.reading_layer,
        "epistemic_axes": assertion.axes.model_dump(),
        "evidence": [citation.id for citation in assertion.evidence],
        "interpretation_boundary": assertion.interpretation_boundary,
        "status": assertion.status,
        "temporal": assertion.temporal.model_dump(exclude_none=True),
    }
    if assertion.noetic_facet is not None:
        document["noetic_facet"] = assertion.noetic_facet
    document["recorded_at"] = assertion.recorded_at
    if assertion.supersedes is not None:
        document["supersedes"] = assertion.supersedes
    return document


def to_contract_source_reference(citation: Citation) -> dict:
    """Project one byte-range citation into ``source_reference_v1``."""
    document = {
        "id": citation.id,
        "work": citation.work,
        "edition": citation.edition,
        "manifestation_id": citation.manifestation_id,
        "language": citation.language,
        "locator": {
            "kind": "byte_range",
            "content_digest": citation.content_digest,
            "start_byte": citation.start_byte,
            "end_byte": citation.end_byte,
        },
        "rights_class": citation.rights_class,
        "public_export_allowed": citation.public_export_allowed,
    }
    if citation.human_anchor is not None:
        document["locator"]["human_anchor"] = citation.human_anchor.model_dump(exclude_none=True)
    if citation.licence_id is not None:
        document["licence_id"] = citation.licence_id
    if citation.rights_statement is not None:
        document["rights_statement"] = citation.rights_statement
    if citation.rights_evidence is not None:
        document["rights_evidence"] = citation.rights_evidence
    return document


def _refuse_non_json_native(value: object) -> None:
    """Walk ``value`` and refuse anything ``json.dumps`` would coerce rather than refuse.

    ``json.dumps`` silently turns a Python tuple into a JSON array, a behaviour the pinned validator
    does not share: given the same mapping directly, it refuses a tuple outright (``() is not of type
    'array'``). Walking the mapping first, before it is ever handed to ``json.dumps``, catches a tuple,
    a set, bytes, or any other non-JSON-native value the same way the pin would. Only ``dict`` (with
    string keys), ``list``, ``str``, ``int``, ``float``, ``bool``, and ``None`` are JSON-native; a
    ``bool`` is accepted here because it is a valid JSON value on its own terms, not because it is
    silently substituted wherever an ``int`` is meant.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"a mapping key must be a string, not {type(key).__name__}")
            _refuse_non_json_native(item)
        return
    if isinstance(value, list):
        for item in value:
            _refuse_non_json_native(item)
        return
    raise ValueError(f"{type(value).__name__} is not a JSON-native value")


def candidate_from_contract_assertion(
    document: Mapping,
    *,
    provenance: Provenance,
    predicate: Predicate,
    participants: tuple[Participant, ...],
    citations: Mapping[str, Citation],
    recorded_at: Rfc3339 | None = None,
) -> Assertion:
    """Create a review candidate from a contract assertion document, refusing what the pin refuses.

    ``document`` is validated through ``AssertionDocument`` before any field is read; a refusal there
    (a non-mapping document, a non-string key at any level, a value that is not JSON-native — a tuple,
    a set, bytes, or any other value ``json.dumps`` would otherwise coerce rather than refuse — an
    unknown key, a missing required key, a non-member vocabulary value, a malformed pattern-typed
    value, or a conditional rule) surfaces as ``ValueError`` — never a bare ``KeyError``/``TypeError``.
    ``temporal``, ``supersedes`` and ``evidence`` are always taken from the document itself, and so is
    ``recorded_at`` whenever the document carries one (a different caller value is refused). A document
    without a recording time is recorded now, at the caller's stated ``recorded_at`` — the canonical
    record always has one — and a document without one and no caller value is refused: nothing here
    overwrites what the document says, and nothing is fabricated in its place.

    The domain is properly stricter than the pin in exactly three ways: it refuses a calendar-invalid
    date or datetime (29 February in a non-leap year, year 0000) the pin's pattern alone cannot catch,
    a reversed validity window (``valid_to`` before ``valid_from``), and self-supersession
    (``supersedes`` equal to the document's own ``id``).

    Fill-in rule: an absent ``reading_layer`` becomes ``"UNKNOWN"`` and an absent ``temporal`` becomes
    ``Temporal(temporal_answer="undetermined")`` — both explicit third answers, not silent copies of a
    real value — and the resulting ``provenance.defaulted_at_import`` names exactly the fields the
    import filled in this way. ``noetic_facet`` is never defaulted: the vocabulary has no undetermined
    member and ``NOT_APPLICABLE`` is itself a positive claim, so an absent facet stays absent (``None``)
    on the candidate rather than being filled with one.

    Every evidence id in the document must resolve through the caller-supplied ``citations`` mapping to
    a citation whose own id matches the id it was looked up by; an id the caller cannot resolve, or a
    resolved citation carrying a different id, is refused rather than accepted or fabricated.
    ``predicate`` and ``participants`` are taken from the caller unchanged; a participant that
    references the document's own id is refused rather than accepted as a self-referential relation.

    The import posture is fixed and never taken from the document: ``status="candidate"`` (an outside
    document never carries its own approval into the canon), ``visibility="private"``,
    ``rights_class="RIGHTS_REVIEW_REQUIRED"``, and ``public_export_allowed=False``.
    """
    try:
        if not isinstance(document, Mapping):
            raise TypeError(f"the document must be a mapping, not {type(document).__name__}")
        as_dict = dict(document)
        _refuse_non_json_native(as_dict)
        encoded = json.dumps(as_dict)
    except (TypeError, ValueError) as error:
        raise ValueError(f"assertion document refused: {error}") from error
    try:
        # The document is JSON-shaped wire data (arrays, not tuples): validated in JSON mode so a real
        # list is accepted for a tuple field while a wrong-shaped value is still refused.
        parsed = AssertionDocument.model_validate_json(encoded)
    except ValidationError as error:
        raise ValueError(f"assertion document refused: {error}") from error
    if any(participant.entity_id == parsed.id for participant in participants):
        raise ValueError("a participant cannot reference the assertion it participates in")
    if parsed.recorded_at is not None:
        if recorded_at is not None and recorded_at != parsed.recorded_at:
            raise ValueError(
                "the document already carries a recording time; a different one cannot replace it"
            )
        recording_time = parsed.recorded_at
    elif recorded_at is not None:
        recording_time = recorded_at
    else:
        raise ValueError("the document carries no recording time and none was stated for this record")
    unresolved = [evidence_id for evidence_id in parsed.evidence if evidence_id not in citations]
    if unresolved:
        raise ValueError(f"unresolved evidence ids: {unresolved}")
    evidence = []
    for evidence_id in parsed.evidence:
        resolved = citations[evidence_id]
        if resolved.id != evidence_id:
            raise ValueError(
                f"resolved citation id {resolved.id!r} does not match the evidence id "
                f"{evidence_id!r} it was looked up by"
            )
        evidence.append(resolved)
    defaulted_at_import = tuple(
        field_name
        for field_name, value in (("reading_layer", parsed.reading_layer), ("temporal", parsed.temporal))
        if value is None
    )
    return Assertion(
        id=parsed.id,
        statement=parsed.statement,
        predicate=predicate,
        participants=participants,
        claim_type=parsed.claim_type,
        reading_layer=parsed.reading_layer if parsed.reading_layer is not None else "UNKNOWN",
        grounding_mode=parsed.grounding_mode,
        axes=parsed.epistemic_axes,
        noetic_facet=parsed.noetic_facet,
        evidence=tuple(evidence),
        provenance=provenance.model_copy(update={"defaulted_at_import": defaulted_at_import}),
        temporal=(
            Temporal(**parsed.temporal.model_dump())
            if parsed.temporal is not None
            else Temporal(temporal_answer="undetermined")
        ),
        recorded_at=recording_time,
        status="candidate",
        interpretation_boundary=parsed.interpretation_boundary,
        visibility="private",
        rights_class="RIGHTS_REVIEW_REQUIRED",
        public_export_allowed=False,
        supersedes=parsed.supersedes,
    )
