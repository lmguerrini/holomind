"""Synthetic witness acquisition through the same registry shapes as real sources."""

from __future__ import annotations

from ...distiller.models import AcquiredBytes
from ..registry import CanonicalRegistry, ManifestationRecord, SourceRecord


class SyntheticWitnessAcquisition:
    """A deterministic TIER_0 adapter, deliberately unable to read a filesystem path."""

    def __init__(
        self, source: SourceRecord, manifestation: ManifestationRecord, content: bytes, *, canonical_registry: CanonicalRegistry
    ) -> None:
        if not isinstance(canonical_registry, CanonicalRegistry):
            raise TypeError("SyntheticWitnessAcquisition requires a CanonicalRegistry")
        source, manifestation = canonical_registry.admission(source.source_id, manifestation.manifestation_id)
        if source.tier != "TIER_0":
            raise ValueError("synthetic witness acquisition requires a TIER_0 source")
        if manifestation.sha256 is None:
            raise ValueError("synthetic witness manifestation requires its admitted sha256")
        if not manifestation.rights_statement or not manifestation.rights_evidence:
            raise ValueError("synthetic witness manifestation requires recorded rights evidence")
        if not isinstance(content, bytes):
            raise TypeError("synthetic witness content must be bytes")
        self._source = source
        self._manifestation = manifestation
        self._canonical_registry = canonical_registry
        self._content = content

    def acquire(self) -> AcquiredBytes:
        return AcquiredBytes(
            source_id=self._source.source_id,
            manifestation_id=self._manifestation.manifestation_id,
            expected_sha256=str(self._manifestation.sha256),
            rights_class=self._manifestation.rights_class,
            mime_type="text/plain; charset=utf-8",
            content=self._content,
            public_export_allowed=self._manifestation.public_export_allowed,
            automated_download_allowed=self._manifestation.automated_download_allowed,
            review_required=self._manifestation.review_required,
            decision_reference=self._manifestation.review_decision_reference,
            page_anchor_start=self._manifestation.page_anchor_start,
            page_anchor_end=self._manifestation.page_anchor_end,
        )
