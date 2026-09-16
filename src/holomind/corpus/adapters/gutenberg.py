"""Deterministic Project Gutenberg text-master acquisition boundary."""

from __future__ import annotations

from ...distiller.models import AcquiredBytes
from ..registry import ManifestationRecord, SourceRecord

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

    def __init__(self, source: SourceRecord, manifestation: ManifestationRecord, content: bytes) -> None:
        if manifestation not in source.manifestations:
            raise ValueError("manifestation must be admitted on the supplied source record")
        if manifestation.repository != "gutenberg":
            raise ValueError("Gutenberg acquisition requires a gutenberg manifestation")
        if manifestation.sha256 is None or not manifestation.rights_statement or not manifestation.rights_evidence:
            raise ValueError("Gutenberg acquisition requires digest and rights evidence")
        if not isinstance(content, bytes):
            raise TypeError("Gutenberg content must be bytes")
        self._source = source
        self._manifestation = manifestation
        self._content = content

    def acquire(self) -> AcquiredBytes:
        start, end = text_master_range(self._content)
        return AcquiredBytes(
            source_id=self._source.source_id,
            manifestation_id=self._manifestation.manifestation_id,
            expected_sha256=str(self._manifestation.sha256),
            rights_class=self._manifestation.rights_class,
            mime_type="text/plain; charset=utf-8",
            content=self._content,
            extract_start_byte=start,
            extract_end_byte=end,
            review_required=self._manifestation.rights_class == "RIGHTS_REVIEW_REQUIRED",
        )
