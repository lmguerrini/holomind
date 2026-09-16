"""Manifest-bound Internet Archive named-file acquisition."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from ...distiller.models import AcquiredBytes
from ..registry import ManifestationRecord, SourceRecord


class InternetArchiveAcquisition:
    """Verify one metadata-listed Internet Archive file against its manifestation."""

    def __init__(
        self,
        source: SourceRecord,
        manifestation: ManifestationRecord,
        metadata: Mapping[str, Any],
        file_name: str,
        content: bytes,
        *,
        extract_start_byte: int = 0,
        extract_end_byte: int | None = None,
        review_required: bool = False,
        decision_reference: str | None = None,
    ) -> None:
        if manifestation not in source.manifestations:
            raise ValueError("manifestation must be admitted on the supplied source record")
        if manifestation.repository != "internet_archive":
            raise ValueError("Internet Archive acquisition requires an internet_archive manifestation")
        if manifestation.sha256 is None or not manifestation.rights_statement or not manifestation.rights_evidence:
            raise ValueError("Internet Archive acquisition requires digest and rights evidence")
        if not isinstance(file_name, str) or not file_name or "/" in file_name or "\\" in file_name:
            raise ValueError("Internet Archive file_name must be a single name")
        if not isinstance(content, bytes):
            raise TypeError("Internet Archive content must be bytes")
        if not isinstance(extract_start_byte, int) or extract_start_byte < 0 or extract_start_byte > len(content):
            raise ValueError("Internet Archive extract_start_byte must be within the named file")
        if extract_end_byte is not None and (
            not isinstance(extract_end_byte, int)
            or extract_end_byte <= extract_start_byte
            or extract_end_byte > len(content)
        ):
            raise ValueError("Internet Archive extract_end_byte must follow extract_start_byte within the named file")
        if not isinstance(review_required, bool):
            raise TypeError("Internet Archive review_required must be boolean")
        if decision_reference is not None and not review_required:
            raise ValueError("Internet Archive decision_reference requires a review interrupt")
        self._source = source
        self._manifestation = manifestation
        self._metadata = metadata
        self._file_name = file_name
        self._content = content
        self._extract_start_byte = extract_start_byte
        self._extract_end_byte = extract_end_byte
        self._review_required = review_required
        self._decision_reference = decision_reference

    def acquire(self) -> AcquiredBytes:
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
        if int(declared_size) != len(self._content):
            raise ValueError("Internet Archive file size does not match metadata")
        observed = hashlib.sha256(self._content).hexdigest()
        if observed != self._manifestation.sha256:
            raise ValueError("Internet Archive file digest does not match the admitted manifestation")
        return AcquiredBytes(
            source_id=self._source.source_id,
            manifestation_id=self._manifestation.manifestation_id,
            expected_sha256=observed,
            rights_class=self._manifestation.rights_class,
            mime_type="text/plain; charset=utf-8" if self._file_name.endswith(".txt") else "application/pdf",
            content=self._content,
            extract_start_byte=self._extract_start_byte,
            extract_end_byte=self._extract_end_byte,
            review_required=self._review_required or self._manifestation.rights_class == "RIGHTS_REVIEW_REQUIRED",
            decision_reference=self._decision_reference,
        )
