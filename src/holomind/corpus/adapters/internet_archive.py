"""Manifest-bound Internet Archive named-file acquisition."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from time import sleep as _sleep
from typing import Any

from ...distiller.models import AcquiredBytes, AcquisitionMode
from ..acquisition import AcquisitionQuarantined, fetch_with_retry, quarantined_context
from ..registry import CanonicalRegistry, ManifestationRecord, SourceRecord


class InternetArchiveAcquisition:
    """Verify one metadata-listed Internet Archive file against its manifestation."""

    def __init__(
        self,
        source: SourceRecord,
        manifestation: ManifestationRecord,
        metadata: Mapping[str, Any],
        file_name: str,
        content: bytes | Callable[[], bytes],
        *,
        canonical_registry: CanonicalRegistry,
        extract_start_byte: int = 0,
        extract_end_byte: int | None = None,
        acquisition_mode: AcquisitionMode = "AUTOMATED",
        retry_sleep: Callable[[float], None] = _sleep,
    ) -> None:
        if not isinstance(canonical_registry, CanonicalRegistry):
            raise TypeError("InternetArchiveAcquisition requires a CanonicalRegistry")
        source, manifestation = canonical_registry.admission(source.source_id, manifestation.manifestation_id)
        if manifestation.repository != "internet_archive":
            raise ValueError("Internet Archive acquisition requires an internet_archive manifestation")
        if manifestation.sha256 is None or not manifestation.rights_statement or not manifestation.rights_evidence:
            raise ValueError("Internet Archive acquisition requires digest and rights evidence")
        if not isinstance(file_name, str) or not file_name or "/" in file_name or "\\" in file_name:
            raise ValueError("Internet Archive file_name must be a single name")
        if not isinstance(content, bytes) and not callable(content):
            raise TypeError("Internet Archive content must be bytes or an automatic fetch callable")
        if acquisition_mode not in ("AUTOMATED", "MANUAL"):
            raise ValueError("Internet Archive acquisition_mode is not supported")
        if not isinstance(extract_start_byte, int) or extract_start_byte < 0:
            raise ValueError("Internet Archive extract_start_byte must be non-negative")
        if extract_end_byte is not None and (not isinstance(extract_end_byte, int) or extract_end_byte <= extract_start_byte):
            raise ValueError("Internet Archive extract_end_byte must follow extract_start_byte")
        if isinstance(content, bytes) and extract_start_byte > len(content):
            raise ValueError("Internet Archive extract_start_byte must be within the named file")
        if isinstance(content, bytes) and extract_end_byte is not None and extract_end_byte > len(content):
            raise ValueError("Internet Archive extract_end_byte must be within the named file")
        self._source = source
        self._manifestation = manifestation
        self._canonical_registry = canonical_registry
        self._metadata = metadata
        self._file_name = file_name
        self._content = content
        self._extract_start_byte = extract_start_byte
        self._extract_end_byte = extract_end_byte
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
                content = fetch_with_retry(self._source.source_id, self._manifestation.manifestation_id, self._canonical_registry, lambda: content, sleep=self._retry_sleep)
        except AcquisitionQuarantined as error:
            raise AcquisitionQuarantined(
                str(error),
                context=quarantined_context(
                    self._manifestation,
                    self._source.source_id,
                    mime_type=_mime_type(self._file_name),
                    extract_start_byte=self._extract_start_byte,
                    extract_end_byte=self._extract_end_byte,
                ),
            ) from error
        if not isinstance(content, bytes):
            raise TypeError("Internet Archive automatic fetch must return bytes")
        if self._extract_start_byte > len(content):
            raise ValueError("Internet Archive extract_start_byte must be within the named file")
        if self._extract_end_byte is not None and self._extract_end_byte > len(content):
            raise ValueError("Internet Archive extract_end_byte must be within the named file")
        metadata = self._metadata.get("metadata")
        if not isinstance(metadata, Mapping) or metadata.get("identifier") != self._manifestation.repository_id:
            raise ValueError("Internet Archive metadata identifier does not match the admitted manifestation")
        files = self._metadata.get("files")
        if not isinstance(files, list):
            raise TypeError("Internet Archive metadata files must be an array")
        matches = [entry for entry in files if isinstance(entry, Mapping) and entry.get("name") == self._file_name]
        if len(matches) != 1:
            raise ValueError("Internet Archive metadata must contain exactly one named file")
        declared_size = matches[0].get("size")
        if not isinstance(declared_size, str) or not declared_size.isascii() or not declared_size.isdecimal():
            raise ValueError("Internet Archive metadata file size must be decimal")
        if int(declared_size) != len(content):
            raise ValueError("Internet Archive file size does not match metadata")
        observed = hashlib.sha256(content).hexdigest()
        if observed != self._manifestation.sha256:
            raise ValueError("Internet Archive file digest does not match the admitted manifestation")
        mime_type = _mime_type(self._file_name)
        _validate_mime(content, mime_type)
        return AcquiredBytes(
            source_id=self._source.source_id,
            manifestation_id=self._manifestation.manifestation_id,
            expected_sha256=observed,
            rights_class=self._manifestation.rights_class,
            mime_type=mime_type,
            content=content,
            public_export_allowed=self._manifestation.public_export_allowed,
            acquisition_mode=self._acquisition_mode,
            automated_download_allowed=self._manifestation.automated_download_allowed,
            extract_start_byte=self._extract_start_byte,
            extract_end_byte=self._extract_end_byte,
            review_required=self._manifestation.review_required,
            decision_reference=self._manifestation.review_decision_reference,
            page_anchor_start=self._manifestation.page_anchor_start,
            page_anchor_end=self._manifestation.page_anchor_end,
        )


def _mime_type(file_name: str) -> str:
    if file_name.lower().endswith(".txt"):
        return "text/plain; charset=utf-8"
    if file_name.lower().endswith(".pdf"):
        return "application/pdf"
    raise ValueError("Internet Archive named file must be a text or PDF master")


def _validate_mime(content: bytes, mime_type: str) -> None:
    if mime_type == "application/pdf":
        if not content.startswith(b"%PDF-"):
            raise ValueError("Internet Archive PDF bytes do not match application/pdf")
        return
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("Internet Archive text bytes must be UTF-8") from error
