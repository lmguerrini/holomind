"""Deterministic Project Gutenberg text-master acquisition boundary."""

from __future__ import annotations

from collections.abc import Callable
from time import sleep as _sleep

from ...distiller.models import AcquiredBytes, AcquisitionMode
from ..acquisition import AcquisitionQuarantined, fetch_with_retry, quarantined_context
from ..registry import CanonicalRegistry, ManifestationRecord, SourceRecord

_START = b"*** START OF THE PROJECT GUTENBERG EBOOK"
_END = b"*** END OF THE PROJECT GUTENBERG EBOOK"


def text_master_range(content: bytes) -> tuple[int, int]:
    """Return the exact byte range between Project Gutenberg's marker lines."""
    start_marker = content.find(_START)
    end_marker = content.find(_END)
    if start_marker < 0 or end_marker < 0 or end_marker <= start_marker:
        raise ValueError("Project Gutenberg header/footer markers are required")
    start = content.find(b"\n", start_marker)
    if start < 0:
        raise ValueError("Project Gutenberg start marker has no terminating newline")
    start += 1
    while start < end_marker and content[start : start + 1] in (b"\r", b"\n"):
        start += 1
    end = end_marker
    while end > start and content[end - 1 : end] in (b"\r", b"\n"):
        end -= 1
    if end <= start:
        raise ValueError("Project Gutenberg text master is empty")
    return start, end


class GutenbergAcquisition:
    """Manifest-bound raw Gutenberg bytes with a separately recorded text range."""

    def __init__(
        self,
        source: SourceRecord,
        manifestation: ManifestationRecord,
        content: bytes | Callable[[], bytes],
        *,
        canonical_registry: CanonicalRegistry,
        acquisition_mode: AcquisitionMode = "AUTOMATED",
        retry_sleep: Callable[[float], None] = _sleep,
    ) -> None:
        if not isinstance(canonical_registry, CanonicalRegistry):
            raise TypeError("GutenbergAcquisition requires a CanonicalRegistry")
        source, manifestation = canonical_registry.admission(source.source_id, manifestation.manifestation_id)
        if manifestation.repository != "gutenberg":
            raise ValueError("Gutenberg acquisition requires a gutenberg manifestation")
        if manifestation.sha256 is None or not manifestation.rights_statement or not manifestation.rights_evidence:
            raise ValueError("Gutenberg acquisition requires digest and rights evidence")
        if not isinstance(content, bytes) and not callable(content):
            raise TypeError("Gutenberg content must be bytes or an automatic fetch callable")
        if acquisition_mode not in ("AUTOMATED", "MANUAL"):
            raise ValueError("Gutenberg acquisition_mode is not supported")
        self._source = source
        self._manifestation = manifestation
        self._canonical_registry = canonical_registry
        self._content = content
        self._acquisition_mode = acquisition_mode
        self._retry_sleep = retry_sleep

    def acquire(self) -> AcquiredBytes:
        try:
            content = (
                fetch_with_retry(self._source.source_id, self._manifestation.manifestation_id, self._canonical_registry, self._content, sleep=self._retry_sleep)
                if self._acquisition_mode == "AUTOMATED" and callable(self._content)
                else self._content
            )
            if self._acquisition_mode == "AUTOMATED" and not callable(self._content):
                # Already-received automatic bytes still pass the same policy
                # gate; a caller cannot label consultation-only bytes automatic.
                content = fetch_with_retry(self._source.source_id, self._manifestation.manifestation_id, self._canonical_registry, lambda: content, sleep=self._retry_sleep)
        except AcquisitionQuarantined as error:
            raise AcquisitionQuarantined(
                str(error),
                context=quarantined_context(
                    self._manifestation, self._source.source_id, mime_type="text/plain; charset=utf-8"
                ),
            ) from error
        if not isinstance(content, bytes):
            raise TypeError("Gutenberg automatic fetch must return bytes")
        start, end = text_master_range(content)
        return AcquiredBytes(
            source_id=self._source.source_id,
            manifestation_id=self._manifestation.manifestation_id,
            expected_sha256=str(self._manifestation.sha256),
            rights_class=self._manifestation.rights_class,
            mime_type="text/plain; charset=utf-8",
            content=content,
            public_export_allowed=self._manifestation.public_export_allowed,
            acquisition_mode=self._acquisition_mode,
            automated_download_allowed=self._manifestation.automated_download_allowed,
            extract_start_byte=start,
            extract_end_byte=end,
            review_required=self._manifestation.review_required,
            decision_reference=self._manifestation.review_decision_reference,
            page_anchor_start=self._manifestation.page_anchor_start,
            page_anchor_end=self._manifestation.page_anchor_end,
        )
