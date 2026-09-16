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
        self._source = source
        self._manifestation = manifestation
        self._metadata = metadata
        self._file_name = file_name
        self._content = content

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
            review_required=self._manifestation.rights_class == "RIGHTS_REVIEW_REQUIRED",
        )
