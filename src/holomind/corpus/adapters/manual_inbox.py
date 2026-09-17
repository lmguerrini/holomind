"""Private Manual Acquisition Inbox adapter for already-authorised source bytes.

The inbox is a staging boundary, never a source of canonical facts.  Its
sidecar is checked against the already-admitted registry records before bytes
leave the private data root, and neither an inbox path nor its filename enters
the workflow record.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ...distiller.models import AcquiredBytes
from ..registry import CanonicalRegistry, ManifestationRecord, SourceRecord

_SIDECAR_NAME = "ACQUISITION.json"
_MIME_BY_SUFFIX = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
}


def _required(mapping: dict[str, Any], field: str) -> Any:
    if field not in mapping:
        raise ValueError(f"manual inbox sidecar is missing {field}")
    return mapping[field]


def _safe_file_name(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("manual inbox sidecar file must be a non-empty name")
    candidate = Path(value)
    if candidate.is_absolute() or candidate.name != value or len(candidate.parts) != 1:
        raise ValueError("manual inbox sidecar file must be a single relative name")
    return value


def rights_evidence_reference(acquisition_id: str) -> str:
    """Return the registry-safe identifier for immutable sidecar rights evidence."""
    if not isinstance(acquisition_id, str) or not acquisition_id or any(character.isspace() for character in acquisition_id):
        raise ValueError("manual inbox acquisition_id must be a non-whitespace identifier")
    return f"inbox.{acquisition_id}.rights"


class ManualInboxAcquisition:
    """Read one manifest-bound file from the private manual inbox."""

    def __init__(
        self,
        source: SourceRecord,
        manifestation: ManifestationRecord,
        inbox: Path,
        acquisition_id: str,
        *,
        canonical_registry: CanonicalRegistry,
    ) -> None:
        if not isinstance(canonical_registry, CanonicalRegistry):
            raise TypeError("ManualInboxAcquisition requires a CanonicalRegistry")
        source, manifestation = canonical_registry.admission(source.source_id, manifestation.manifestation_id)
        if manifestation.sha256 is None:
            raise ValueError("manual inbox manifestation requires an admitted sha256")
        if not manifestation.rights_statement or not manifestation.rights_evidence:
            raise ValueError("manual inbox manifestation requires recorded rights evidence")
        rights_evidence_reference(acquisition_id)
        self._source = source
        self._manifestation = manifestation
        self._canonical_registry = canonical_registry
        self._inbox = inbox
        self._acquisition_id = acquisition_id

    def acquire(self) -> AcquiredBytes:
        record = self._record()
        file_name = _safe_file_name(_required(record, "file"))
        expected = str(_required(record, "sha256"))
        declared_size = _required(record, "bytes")
        if not isinstance(declared_size, int) or declared_size < 0:
            raise ValueError("manual inbox sidecar bytes must be a non-negative integer")
        if expected != self._manifestation.sha256:
            raise ValueError("manual inbox digest does not match the admitted manifestation")
        target = self._contained_file(file_name)
        content = target.read_bytes()
        observed = hashlib.sha256(content).hexdigest()
        if observed != expected or len(content) != declared_size:
            raise ValueError("manual inbox file does not match its recorded digest and size")
        suffix = target.suffix.lower()
        if suffix not in _MIME_BY_SUFFIX:
            raise ValueError("manual inbox file format is not supported by the bootstrap adapter")
        return AcquiredBytes(
            source_id=self._source.source_id,
            manifestation_id=self._manifestation.manifestation_id,
            expected_sha256=expected,
            rights_class=self._manifestation.rights_class,
            mime_type=_MIME_BY_SUFFIX[suffix],
            content=content,
            public_export_allowed=self._manifestation.public_export_allowed,
            acquisition_mode="MANUAL",
            automated_download_allowed=self._manifestation.automated_download_allowed,
            review_required=self._manifestation.review_required,
            decision_reference=self._manifestation.review_decision_reference,
            page_anchor_start=self._manifestation.page_anchor_start,
            page_anchor_end=self._manifestation.page_anchor_end,
        )

    def _record(self) -> dict[str, Any]:
        try:
            sidecar = self._contained_file(_SIDECAR_NAME)
            document = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, TypeError, UnicodeDecodeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError("manual inbox sidecar cannot be read") from error
        if not isinstance(document, dict) or document.get("inbox") != "quarantine/inbox":
            raise ValueError("manual inbox sidecar has an invalid inbox declaration")
        records = document.get("records")
        if not isinstance(records, list):
            raise TypeError("manual inbox sidecar records must be an array")
        matches = [item for item in records if isinstance(item, dict) and item.get("acquisition_id") == self._acquisition_id]
        if len(matches) != 1:
            raise ValueError("manual inbox sidecar must contain exactly one matching acquisition")
        record = matches[0]
        if record.get("source_id") != self._source.source_id:
            raise ValueError("manual inbox acquisition source does not match the admitted source")
        manifestation = record.get("manifestation")
        if not isinstance(manifestation, dict):
            raise TypeError("manual inbox acquisition manifestation must be an object")
        if manifestation.get("repository") != self._manifestation.repository or manifestation.get(
            "repository_id"
        ) != self._manifestation.repository_id:
            raise ValueError("manual inbox acquisition manifestation does not match the admitted manifestation")
        rights = record.get("rights")
        evidence = rights.get("rights_evidence") if isinstance(rights, dict) else None
        if not isinstance(rights, dict) or not isinstance(evidence, str):
            raise TypeError("manual inbox acquisition rights evidence must be a string")
        if rights.get("rights_statement") != self._manifestation.rights_statement or (
            self._manifestation.rights_evidence != rights_evidence_reference(self._acquisition_id)
            and evidence != self._manifestation.rights_evidence
        ):
            raise ValueError("manual inbox acquisition rights evidence does not match the admitted manifestation")
        if record.get("status") != "ACQUIRED_IN_INBOX — not admitted, not promoted; admission through the corpus pipeline (CAP-006) with validator, provenance and rights gates":
            raise ValueError("manual inbox acquisition is not in the authorised staging state")
        return record

    def _contained_file(self, name: str) -> Path:
        root = self._inbox.resolve(strict=True)
        target = (root / name).resolve(strict=True)
        try:
            target.relative_to(root)
        except ValueError as error:
            raise ValueError("manual inbox file resolves outside the private inbox") from error
        if not target.is_file():
            raise ValueError("manual inbox entry is not a regular file")
        return target
