"""Manual inbox entries cross the same registry-shaped acquisition boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from holomind.corpus.adapters import ManualInboxAcquisition, rights_evidence_reference
from holomind.corpus.registry import ManifestationRecord, SourceRecord


def _admitted(content: bytes) -> tuple[SourceRecord, ManifestationRecord]:
    manifestation = ManifestationRecord(
        manifestation_id="hm.manifestation.manual-inbox",
        repository="gutenberg",
        repository_id="1572",
        landing_page="gutenberg-1572",
        preferred_formats=("text/plain",),
        sha256=hashlib.sha256(content).hexdigest(),
        availability="AVAILABLE",
        rights_statement="Test public-domain manifestation.",
        rights_evidence="fixture.manual-inbox.rights-v1",
        rights_class="PUBLIC_DOMAIN",
        public_export_allowed=False,
        asset_class="text",
    )
    source = SourceRecord(
        source_id="hm.source.manual-inbox",
        work="Manual inbox test source",
        edition="Fixture v1",
        language="en",
        tier="TIER_0",
        status="ACTIVE",
        manifestations=(manifestation,),
    )
    return source, manifestation


def _write_inbox(inbox: Path, content: bytes, *, file_name: str = "witness.txt") -> tuple[SourceRecord, ManifestationRecord]:
    inbox.mkdir()
    (inbox / file_name).write_bytes(content)
    source, manifestation = _admitted(content)
    sidecar = {
        "inbox": "quarantine/inbox",
        "records": [
            {
                "acquisition_id": "acq.fixture.manual-inbox",
                "source_id": source.source_id,
                "manifestation": {"repository": manifestation.repository, "repository_id": manifestation.repository_id},
                "file": file_name,
                "rights": {
                    "rights_statement": manifestation.rights_statement,
                    "rights_evidence": manifestation.rights_evidence,
                },
                "bytes": len(content),
                "sha256": manifestation.sha256,
                "status": "ACQUIRED_IN_INBOX — not admitted, not promoted; admission through the corpus pipeline (CAP-006) with validator, provenance and rights gates",
            }
        ],
    }
    (inbox / "ACQUISITION.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return source, manifestation


def test_manual_inbox_reads_only_the_matching_manifest_bound_file(tmp_path: Path) -> None:
    content = b"manual witness\r\n"
    source, manifestation = _write_inbox(tmp_path / "inbox", content)
    acquired = ManualInboxAcquisition(source, manifestation, tmp_path / "inbox", "acq.fixture.manual-inbox").acquire()
    assert acquired.content == content
    assert acquired.expected_sha256 == manifestation.sha256
    assert acquired.mime_type == "text/plain; charset=utf-8"
    assert "/" not in acquired.manifestation_id


def test_manual_inbox_refuses_a_file_changed_after_its_sidecar(tmp_path: Path) -> None:
    source, manifestation = _write_inbox(tmp_path / "inbox", b"recorded\n")
    # Same byte count: this selector proves the digest guard rather than only
    # the independent size guard.
    (tmp_path / "inbox" / "witness.txt").write_bytes(b"changed!\n")
    with pytest.raises(ValueError, match="digest and size"):
        ManualInboxAcquisition(source, manifestation, tmp_path / "inbox", "acq.fixture.manual-inbox").acquire()


def test_manual_inbox_refuses_a_sidecarless_entry(tmp_path: Path) -> None:
    source, manifestation = _write_inbox(tmp_path / "inbox", b"recorded\n")
    (tmp_path / "inbox" / "ACQUISITION.json").unlink()
    with pytest.raises(ValueError, match="sidecar"):
        ManualInboxAcquisition(source, manifestation, tmp_path / "inbox", "acq.fixture.manual-inbox").acquire()


def test_manual_inbox_refuses_a_path_shaped_entry(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    source, manifestation = _write_inbox(inbox, b"recorded\n")
    sidecar = json.loads((inbox / "ACQUISITION.json").read_text(encoding="utf-8"))
    sidecar["records"][0]["file"] = str(Path("nested") / "escape.txt")
    (inbox / "ACQUISITION.json").write_text(json.dumps(sidecar), encoding="utf-8")
    with pytest.raises(ValueError, match="single relative name"):
        ManualInboxAcquisition(source, manifestation, inbox, "acq.fixture.manual-inbox").acquire()


def test_manual_inbox_accepts_a_registry_safe_reference_to_its_immutable_sidecar(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    source, manifestation = _write_inbox(inbox, b"recorded\n")
    evidence = rights_evidence_reference("acq.fixture.manual-inbox")
    manifestation = manifestation.model_copy(update={"rights_evidence": evidence})
    source = source.model_copy(update={"manifestations": (manifestation,)})
    assert ManualInboxAcquisition(source, manifestation, inbox, "acq.fixture.manual-inbox").acquire().content == b"recorded\n"
