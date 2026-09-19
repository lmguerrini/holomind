"""Strict, storage-independent source registry records and contract projection."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..domain.identity import CanonicalId, Rfc3339, SafeUrlOrId, Sha256
from ..domain.vocabularies import (
    RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST,
    Availability,
    LicenceId,
    RightsClass,
    Tier,
)
from .review_decisions import review_decision
from .storage import StorageUri

SourceStatus = Literal["ACTIVE", "BACKLOG", "REFERENCE_ONLY", "PRIVATE_RESEARCH"]
SourceRequirement = Literal["MUST", "SHOULD", "OPTIONAL", "REFERENCE_ONLY", "PRIVATE_RESEARCH_SUPPORT"]
_D012_SOURCE = "synthetic.source.d012"
_CONSTITUTIONAL_SOURCES: frozenset[str] = frozenset({_D012_SOURCE})


def _review_decision_scope_refusal(decision_id: str, level: Literal["manifestation", "source"]) -> ValueError:
    """Keep D-012's two established refusal messages byte-identical; name every other decision."""
    if decision_id == "D-012":
        if level == "manifestation":
            return ValueError("D-012 is limited to the ratified authorized manifestation")
        return ValueError("D-012 is limited to the ratified authorized manifestation")
    return ValueError(f"{decision_id} does not cover this {level}")


_BINARY_OBJECT_EXTENSIONS = (
    ".7z",
    ".avi",
    ".bmp",
    ".csv",
    ".djvu",
    ".doc",
    ".docx",
    ".epub",
    ".flac",
    ".gif",
    ".gz",
    ".jpeg",
    ".jpg",
    ".mobi",
    ".mov",
    ".mp3",
    ".mp4",
    ".odt",
    ".ogg",
    ".pdf",
    ".png",
    ".rar",
    ".rtf",
    ".tar",
    ".tif",
    ".tiff",
    ".txt",
    ".wav",
    ".webm",
    ".xml",
    ".zip",
)


def _refuse_path_shaped(value: object) -> object:
    if isinstance(value, str) and (
        value.startswith((chr(47), chr(126), chr(92)))
        or (len(value) >= 2 and value[0].isalpha() and value[1] == ":")
        or value.lower().startswith("file:")
    ):
        raise ValueError("path-shaped strings are not admitted in source registry records")
    return value


def _refuse_binary_object_url(value: str, field: str) -> None:
    if urlsplit(value).path.lower().endswith(_BINARY_OBJECT_EXTENSIONS):
        raise ValueError(f"{field} must not name a binary object")


class _RegistryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

    @model_validator(mode="before")
    @classmethod
    def refuse_path_shaped_strings(cls, value: object) -> object:
        def walk(item: object) -> None:
            _refuse_path_shaped(item)
            if isinstance(item, Mapping):
                for nested in item.values():
                    walk(nested)
            elif isinstance(item, (tuple, list)):
                for nested in item:
                    walk(nested)

        walk(value)
        return value


class ManifestationRecord(_RegistryRecord):
    manifestation_id: CanonicalId
    repository: str = Field(min_length=1)
    repository_id: SafeUrlOrId
    landing_page: SafeUrlOrId
    preferred_formats: tuple[str, ...] = Field(min_length=1)
    sha256: Sha256 | None = None
    storage_uri: StorageUri | None = None
    availability: Availability
    rights_statement: str | None = None
    rights_evidence: SafeUrlOrId | None = None
    rights_class: RightsClass
    licence_id: LicenceId | None = None
    public_export_allowed: bool
    automated_download_allowed: bool = False
    review_required: bool = False
    review_decision_reference: SafeUrlOrId | None = None
    page_anchor_start: str | None = None
    page_anchor_end: str | None = None
    asset_class: str = Field(min_length=1)
    note: str | None = None

    @model_validator(mode="after")
    def bytes_require_rights_evidence(self) -> ManifestationRecord:
        _refuse_binary_object_url(self.repository, "repository")
        _refuse_binary_object_url(self.repository_id, "repository_id")
        _refuse_binary_object_url(self.landing_page, "landing_page")
        if self.availability == "AVAILABLE" and self.sha256 is None:
            raise ValueError("AVAILABLE requires sha256")
        if self.sha256 is not None and (not self.rights_statement or not self.rights_evidence):
            raise ValueError("sha256 requires non-empty rights_statement and rights_evidence")
        if self.public_export_allowed and (not self.rights_statement or not self.rights_evidence):
            raise ValueError("public_export_allowed requires non-empty rights_statement and rights_evidence")
        if self.public_export_allowed and self.rights_class not in RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST:
            raise ValueError("public_export_allowed requires a public-safe rights_class")
        if not self.review_required and self.review_decision_reference is not None:
            raise ValueError("review_decision_reference requires review_required")
        if self.review_decision_reference is not None:
            entry = review_decision(self.review_decision_reference)
            if not entry.covers_manifestation(
                manifestation_id=self.manifestation_id,
                page_anchor_start=self.page_anchor_start,
                page_anchor_end=self.page_anchor_end,
                rights_class=self.rights_class,
            ):
                raise _review_decision_scope_refusal(entry.id, "manifestation")
        if (self.page_anchor_start is None) != (self.page_anchor_end is None):
            raise ValueError("page anchors require both a start and an end")
        if (
            self.storage_uri is not None
            and self.sha256 is not None
            and self.storage_uri.sha256 != self.sha256
        ):
            raise ValueError("storage_uri digest must equal sha256")
        return self


def validate_scoped_review_decision(source_id: str, manifestation: ManifestationRecord) -> None:
    """Bind a recorded review decision wherever a manifestation acquires its source identity."""
    reference = manifestation.review_decision_reference
    if reference is None:
        return
    entry = review_decision(reference)
    if not entry.covers_source(
        source_id=source_id,
        repository=manifestation.repository,
        repository_id=manifestation.repository_id,
        sha256=manifestation.sha256,
    ):
        raise _review_decision_scope_refusal(entry.id, "source")


def is_constitutional_source(source_id: str) -> bool:
    """Return whether recorded CAP-006 classification requires review for every manifestation."""
    return source_id in _CONSTITUTIONAL_SOURCES


def validate_constitutional_admission(source_id: str, manifestation: ManifestationRecord) -> None:
    """Refuse a constitutional source manifestation that bypasses its human-review invariant."""
    if is_constitutional_source(source_id) and not manifestation.review_required:
        raise ValueError(
            "a constitutional source admits only review-required manifestations: "
            f"{source_id}/{manifestation.manifestation_id}"
        )


class SourceRecord(_RegistryRecord):
    source_id: CanonicalId
    work: str | None = Field(default=None, min_length=1)
    author: str | None = None
    edition: str | None = Field(default=None, min_length=1)
    language: str | None = Field(default=None, min_length=1)
    tier: Tier
    status: SourceStatus
    requirement: SourceRequirement = "OPTIONAL"
    micro_audit: str | None = None
    rights_note: str | None = None
    artifacts_served: tuple[str, ...] = ()
    manifestations: tuple[ManifestationRecord, ...] = ()

    @model_validator(mode="after")
    def bind_scoped_review_decisions(self) -> SourceRecord:
        for manifestation in self.manifestations:
            validate_scoped_review_decision(self.source_id, manifestation)
            validate_constitutional_admission(self.source_id, manifestation)
        return self


class CanonicalRegistry:
    """Repository-bound authority for CAP-006 admission and public projection.

    This boundary deliberately accepts repositories, never caller-supplied
    ``SourceRecord`` or ``ManifestationRecord`` objects. A Pydantic instance is
    transport data, not proof of authority: callers can create a schema-valid
    ``model_copy`` or ``model_construct`` with changed policy and rights facts.
    Each lookup consequently rebuilds from append-only registry rows and joins
    source to manifestation before authorising side effects or public output.
    """

    def __init__(self, sources: object, manifestations: object) -> None:
        # Import lazily because persistence imports these record types.
        from .persistence import ManifestationRegistryRepository, SourceRegistryRepository

        if not isinstance(sources, SourceRegistryRepository) or not isinstance(
            manifestations, ManifestationRegistryRepository
        ):
            raise TypeError("canonical registry requires source and manifestation repositories")
        self._sources = sources
        self._manifestations = manifestations

    def source(self, source_id: str) -> SourceRecord:
        stored = self._sources.get(source_id)
        if stored is None:
            raise ValueError(f"source is not admitted in the canonical registry: {source_id}")
        if self._sources.is_superseded(source_id):
            raise ValueError(f"source admission has been retired by supersession: {source_id}")
        manifestations = self._manifestations.for_source(source_id)
        payload = stored.model_dump(mode="python", exclude={"manifestations"})
        payload["manifestations"] = tuple(
            item.model_dump(mode="python", exclude={"source_id"}) for item in manifestations
        )
        return SourceRecord.model_validate(deepcopy(payload))

    def admission(self, source_id: str, manifestation_id: str) -> tuple[SourceRecord, ManifestationRecord]:
        source_stored = self._sources.get(source_id)
        if source_stored is None:
            raise ValueError(f"source is not admitted in the canonical registry: {source_id}")
        if self._sources.is_superseded(source_id):
            raise ValueError(f"source admission has been retired by supersession: {source_id}")
        stored = self._manifestations.get(manifestation_id)
        if stored is None or stored.source_id != source_id:
            raise ValueError(
                f"manifestation is not admitted on canonical source {source_id}: {manifestation_id}"
            )
        if self._manifestations.is_superseded(manifestation_id):
            raise ValueError(f"manifestation admission has been retired by supersession: {manifestation_id}")
        source = self.source(source_id)
        manifestation = ManifestationRecord.model_validate(
            deepcopy(stored.model_dump(mode="python", exclude={"source_id"}))
        )
        validate_constitutional_admission(source_id, manifestation)
        return source, manifestation


def _manifest_digest(document: dict) -> str:
    unsigned = {key: value for key, value in document.items() if key != "digest"}
    encoded = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _project_source(
    source: SourceRecord,
    manifestation: ManifestationRecord | None,
    authority: Literal["PORTFOLIO_INTERIM", "HOLOMIND"],
    generated_at: Rfc3339,
) -> dict:
    if not source.work or not source.edition:
        raise ValueError("contract projection requires stated work and edition")
    projected: dict[str, object] = {
        "source_id": source.source_id,
        "id": source.source_id,
        "work": source.work,
        "edition": source.edition,
        "locator": {
            "kind": "passage",
            **({"content_digest": manifestation.sha256} if manifestation and manifestation.sha256 else {}),
        },
        "rights_class": manifestation.rights_class if manifestation else "RIGHTS_REVIEW_REQUIRED",
        "public_export_allowed": manifestation.public_export_allowed if manifestation else False,
        "authority_of_record": authority,
        "availability": manifestation.availability if manifestation else "UNKNOWN",
        "tier": source.tier,
    }
    if source.author:
        projected["author"] = source.author
    if source.language:
        projected["language"] = source.language
    if manifestation:
        projected["manifestation_id"] = manifestation.manifestation_id
        if manifestation.repository_id is not None:
            projected["repository_id"] = manifestation.repository_id
        if manifestation.landing_page is not None:
            projected["landing_page"] = manifestation.landing_page
        projected["preferred_formats"] = list(manifestation.preferred_formats)
        if manifestation.licence_id is not None:
            projected["licence_id"] = manifestation.licence_id
        if manifestation.rights_statement is not None:
            projected["rights_statement"] = manifestation.rights_statement
        if manifestation.rights_evidence is not None:
            projected["rights_evidence"] = manifestation.rights_evidence
    if authority == "HOLOMIND":
        projected["matched_holomind_record"] = {
            "source_id": source.source_id,
            "manifestation_id": manifestation.manifestation_id if manifestation else source.source_id,
            "matched_at": generated_at,
        }
    return projected


def to_contract_manifest(
    records: Sequence[SourceRecord],
    manifest_id: CanonicalId,
    authority: Literal["PORTFOLIO_INTERIM", "HOLOMIND"],
    generated_at: Rfc3339,
    *,
    registry: CanonicalRegistry,
) -> dict:
    """Project only canonical registry state into the pinned ``source_manifest_v1`` shape."""
    if not isinstance(registry, CanonicalRegistry):
        raise TypeError("to_contract_manifest requires a CanonicalRegistry")
    sources: list[dict] = []
    for source in records:
        source = registry.source(source.source_id)
        manifestations = tuple(
            manifestation
            for manifestation in source.manifestations
            if manifestation.storage_uri is None or manifestation.storage_uri.storage_class != "quarantine"
        )
        if not manifestations and not source.manifestations:
            manifestations = (None,)
        sources.extend(
            _project_source(source, manifestation, authority, generated_at)
            for manifestation in manifestations
        )
    document: dict = {
        "manifest_id": manifest_id,
        "schema_version": "1.0",
        "manifest_authority": authority,
        "generated_at": generated_at,
        "generator_version": "1.0.0",
        "sources": sources,
    }
    document["digest"] = _manifest_digest(document)
    import holo_contracts

    errors = holo_contracts.validate(document, "source_manifest_v1")
    if errors:
        raise ValueError(f"contract manifest projection is invalid: {errors}")
    return document


def from_contract_manifest(document: Mapping[str, object]) -> tuple[SourceRecord, ...]:
    """Read a contract manifest without supplying unstated registry facts."""
    import holo_contracts

    errors = holo_contracts.validate(document, "source_manifest_v1")
    if errors:
        raise ValueError(f"contract manifest is invalid: {errors}")
    sources = document.get("sources")
    if not isinstance(sources, list):
        raise TypeError("contract manifest sources must be an array")
    records: list[SourceRecord] = []
    for item in sources:
        if not isinstance(item, Mapping):
            raise TypeError("contract manifest source must be an object")
        source_id = item.get("source_id")
        if not isinstance(source_id, str):
            raise TypeError("contract manifest source_id must be a string")
        locator = item.get("locator")
        digest = locator.get("content_digest") if isinstance(locator, Mapping) else None
        manifestation_id = item.get("manifestation_id")
        manifestations: tuple[ManifestationRecord, ...] = ()
        has_required_rights = isinstance(item.get("rights_statement"), str) and isinstance(
            item.get("rights_evidence"), str
        )
        has_manifestation_location = all(
            isinstance(item.get(field), str) for field in ("repository_id", "landing_page")
        ) and bool(item.get("preferred_formats"))
        if (
            isinstance(manifestation_id, str)
            and has_manifestation_location
            and (not isinstance(digest, str) or has_required_rights)
        ):
            manifestations = (
                ManifestationRecord(
                    manifestation_id=manifestation_id,
                    repository=str(item.get("repository", "contract_manifest")),
                    repository_id=item["repository_id"],
                    landing_page=item["landing_page"],
                    preferred_formats=tuple(item.get("preferred_formats", [])),
                    sha256=digest if isinstance(digest, str) else None,
                    availability=item.get("availability", "UNKNOWN"),
                    rights_statement=item.get("rights_statement"),
                    rights_evidence=item.get("rights_evidence"),
                    rights_class=item.get("rights_class", "RIGHTS_REVIEW_REQUIRED"),
                    licence_id=item.get("licence_id"),
                    public_export_allowed=item.get("public_export_allowed", False),
                    asset_class="source",
                    note=None,
                ),
            )
        records.append(
            SourceRecord(
                source_id=source_id,
                work=item.get("work") if isinstance(item.get("work"), str) else None,
                author=item.get("author") if isinstance(item.get("author"), str) else None,
                edition=item.get("edition") if isinstance(item.get("edition"), str) else None,
                language=item.get("language") if isinstance(item.get("language"), str) else None,
                tier=item.get("tier", "TIER_0"),
                status="ACTIVE",
                rights_note=None,
                manifestations=manifestations,
            )
        )
    return tuple(records)
