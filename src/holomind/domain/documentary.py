"""Documentary-layer records for works and locator-backed source material."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from ._base import CanonicalRecord
from .identity import (
    SAFE_INTEGER_MAX,
    CanonicalId,
    IsoDateOrDatetime,
    NonNegativeSafeInt,
    Rfc3339,
    SafeUrlOrId,
    Sha256,
    iso_date_or_datetime_is_ordered,
)
from .internal_vocabularies import ManifestationFormat, TranslationSegmentStatus
from .vocabularies import Availability, LicenceId, RightsClass, TemporalAnswer


class HumanAnchor(CanonicalRecord):
    """A human-readable location retained alongside byte offsets."""

    page: str | None = None
    folio: str | None = None
    section: str | None = None
    line: str | None = None


class Work(CanonicalRecord):
    id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None


class Author(CanonicalRecord):
    id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None


class Tradition(CanonicalRecord):
    id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None


class Edition(CanonicalRecord):
    id: CanonicalId
    work_id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None


class DigitalManifestation(CanonicalRecord):
    id: CanonicalId
    edition_id: CanonicalId
    sha256: Sha256
    storage_uri: SafeUrlOrId
    availability: Availability
    rights_statement: str
    rights_evidence: SafeUrlOrId
    public_export_allowed: bool
    rights_class: RightsClass
    licence_id: LicenceId | None = None
    format: ManifestationFormat
    aliases: tuple[str, ...] = ()


class Passage(CanonicalRecord):
    id: CanonicalId
    manifestation_id: CanonicalId
    extraction_revision: str
    content_digest: Sha256
    start_byte: NonNegativeSafeInt
    end_byte: NonNegativeSafeInt
    human_anchor: HumanAnchor | None = None
    language: str = Field(min_length=1)
    aliases: tuple[str, ...] = ()

    @model_validator(mode="after")
    def ordered_range(self) -> Passage:
        if self.start_byte >= self.end_byte:
            raise ValueError("start_byte must precede end_byte")
        return self


class Translation(CanonicalRecord):
    id: CanonicalId
    passage_id: CanonicalId
    language: str = Field(min_length=1)
    aliases: tuple[str, ...] = ()


class TranslationSegment(CanonicalRecord):
    id: CanonicalId
    translation_id: CanonicalId
    revision: int = Field(ge=1, le=SAFE_INTEGER_MAX)
    text: str
    status: TranslationSegmentStatus
    constitutional_authority_translation: Literal[False] = False
    aliases: tuple[str, ...] = ()


class Figure(CanonicalRecord):
    id: CanonicalId
    manifestation_id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None


class Diagram(CanonicalRecord):
    id: CanonicalId
    manifestation_id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None


class Source(CanonicalRecord):
    id: CanonicalId
    work_id: CanonicalId
    edition_id: CanonicalId
    aliases: tuple[str, ...] = ()
    description: str | None = None


class Citation(CanonicalRecord):
    id: CanonicalId
    manifestation_id: CanonicalId
    content_digest: Sha256
    start_byte: NonNegativeSafeInt
    end_byte: NonNegativeSafeInt
    human_anchor: HumanAnchor | None = None
    quoted_text: str = Field(min_length=1)
    language: str = Field(min_length=1)
    translation_segment_id: CanonicalId | None = None
    valid_from: IsoDateOrDatetime | None = None
    valid_to: IsoDateOrDatetime | None = None
    temporal_answer: TemporalAnswer
    recorded_at: Rfc3339
    work: str = Field(min_length=1)
    edition: str = Field(min_length=1)
    rights_class: RightsClass = "RIGHTS_REVIEW_REQUIRED"
    public_export_allowed: bool = False
    licence_id: LicenceId | None = None
    rights_statement: str | None = Field(default=None, min_length=1)
    rights_evidence: SafeUrlOrId | None = None
    aliases: tuple[str, ...] = ()

    @model_validator(mode="after")
    def ordered_range(self) -> Citation:
        if self.start_byte >= self.end_byte:
            raise ValueError("start_byte must precede end_byte")
        return self

    @model_validator(mode="after")
    def validity_is_ordered(self) -> Citation:
        if not iso_date_or_datetime_is_ordered(self.valid_from, self.valid_to):
            raise ValueError("valid_to must not precede valid_from")
        return self
