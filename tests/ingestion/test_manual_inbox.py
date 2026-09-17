"""Manual inbox entries cross the same registry-shaped acquisition boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from holomind.corpus.adapters import ManualInboxAcquisition, rights_evidence_reference
from holomind.corpus.registry import ManifestationRecord, SourceRecord


def _admitted(
    content: bytes, *, rights_evidence: str = "fixture.manual-inbox.rights-v1"
) -> tuple[SourceRecord, ManifestationRecord]:
    manifestation = ManifestationRecord(
        manifestation_id="hm.manifestation.manual-inbox",
        repository="gutenberg",
        repository_id="1572",
        landing_page="gutenberg-1572",
        preferred_formats=("text/plain",),
        sha256=hashlib.sha256(content).hexdigest(),
        availability="AVAILABLE",
        rights_statement="Test public-domain manifestation.",
        rights_evidence=rights_evidence,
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


def _write_inbox(
    inbox: Path,
    content: bytes,
    canonical_registry_factory,
    *,
    file_name: str = "witness.txt",
    rights_evidence: str = "fixture.manual-inbox.rights-v1",
    sidecar_rights_statement: str | None = None,
    sidecar_rights_evidence: str | None = None,
) -> tuple[SourceRecord, ManifestationRecord, object]:
    inbox.mkdir()
    (inbox / file_name).write_bytes(content)
    source, manifestation = _admitted(content, rights_evidence=rights_evidence)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    sidecar = {
        "inbox": "quarantine/inbox",
        "records": [
            {
                "acquisition_id": "acq.fixture.manual-inbox",
                "source_id": source.source_id,
                "manifestation": {"repository": manifestation.repository, "repository_id": manifestation.repository_id},
                "file": file_name,
                "rights": {
                    "rights_statement": sidecar_rights_statement or manifestation.rights_statement,
                    "rights_evidence": sidecar_rights_evidence or manifestation.rights_evidence,
                },
                "bytes": len(content),
                "sha256": manifestation.sha256,
                "status": "ACQUIRED_IN_INBOX — not admitted, not promoted; admission through the corpus pipeline (CAP-006) with validator, provenance and rights gates",
            }
        ],
    }
    (inbox / "ACQUISITION.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return source, manifestation, registry


def test_manual_inbox_reads_only_the_matching_manifest_bound_file(tmp_path: Path, canonical_registry_factory) -> None:
    content = b"manual witness\r\n"
    source, manifestation, registry = _write_inbox(tmp_path / "inbox", content, canonical_registry_factory)
    acquired = ManualInboxAcquisition(source, manifestation, tmp_path / "inbox", "acq.fixture.manual-inbox", canonical_registry=registry).acquire()
    assert acquired.content == content
    assert acquired.expected_sha256 == manifestation.sha256
    assert acquired.mime_type == "text/plain; charset=utf-8"
    assert "/" not in acquired.manifestation_id


def test_manual_inbox_refuses_a_file_changed_after_its_sidecar(tmp_path: Path, canonical_registry_factory) -> None:
    source, manifestation, registry = _write_inbox(tmp_path / "inbox", b"recorded\n", canonical_registry_factory)
    # Same byte count: this selector proves the digest guard rather than only
    # the independent size guard.
    (tmp_path / "inbox" / "witness.txt").write_bytes(b"changed!\n")
    with pytest.raises(ValueError, match="digest and size"):
        ManualInboxAcquisition(source, manifestation, tmp_path / "inbox", "acq.fixture.manual-inbox", canonical_registry=registry).acquire()


def test_manual_inbox_refuses_a_sidecarless_entry(tmp_path: Path, canonical_registry_factory) -> None:
    source, manifestation, registry = _write_inbox(tmp_path / "inbox", b"recorded\n", canonical_registry_factory)
    (tmp_path / "inbox" / "ACQUISITION.json").unlink()
    with pytest.raises(ValueError, match="sidecar"):
        ManualInboxAcquisition(source, manifestation, tmp_path / "inbox", "acq.fixture.manual-inbox", canonical_registry=registry).acquire()


def test_manual_inbox_refuses_a_path_shaped_entry(tmp_path: Path, canonical_registry_factory) -> None:
    inbox = tmp_path / "inbox"
    source, manifestation, registry = _write_inbox(inbox, b"recorded\n", canonical_registry_factory)
    sidecar = json.loads((inbox / "ACQUISITION.json").read_text(encoding="utf-8"))
    sidecar["records"][0]["file"] = str(Path("nested") / "escape.txt")
    (inbox / "ACQUISITION.json").write_text(json.dumps(sidecar), encoding="utf-8")
    with pytest.raises(ValueError, match="single relative name"):
        ManualInboxAcquisition(source, manifestation, inbox, "acq.fixture.manual-inbox", canonical_registry=registry).acquire()


def test_manual_inbox_accepts_a_registry_safe_reference_to_its_immutable_sidecar(tmp_path: Path, canonical_registry_factory) -> None:
    inbox = tmp_path / "inbox"
    evidence = rights_evidence_reference("acq.fixture.manual-inbox")
    source, manifestation, registry = _write_inbox(
        inbox,
        b"recorded\n",
        canonical_registry_factory,
        rights_evidence=evidence,
        sidecar_rights_evidence="sidecar.rights.prose-v1",
    )
    assert ManualInboxAcquisition(source, manifestation, inbox, "acq.fixture.manual-inbox", canonical_registry=registry).acquire().content == b"recorded\n"


def test_manual_inbox_refuses_a_sidecar_reference_for_a_different_acquisition_id(
    tmp_path: Path, canonical_registry_factory
) -> None:
    inbox = tmp_path / "inbox"
    source, manifestation, registry = _write_inbox(
        inbox,
        b"recorded\n",
        canonical_registry_factory,
        rights_evidence=rights_evidence_reference("acq.fixture.manual-inbox"),
    )
    sidecar = json.loads((inbox / "ACQUISITION.json").read_text(encoding="utf-8"))
    sidecar["records"][0]["acquisition_id"] = "acq.fixture.other"
    (inbox / "ACQUISITION.json").write_text(json.dumps(sidecar), encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one matching acquisition"):
        ManualInboxAcquisition(
            source, manifestation, inbox, "acq.fixture.manual-inbox", canonical_registry=registry
        ).acquire()


def test_manual_inbox_reference_branch_still_refuses_a_mismatched_rights_statement(
    tmp_path: Path, canonical_registry_factory
) -> None:
    inbox = tmp_path / "inbox"
    source, manifestation, registry = _write_inbox(
        inbox,
        b"recorded\n",
        canonical_registry_factory,
        rights_evidence=rights_evidence_reference("acq.fixture.manual-inbox"),
        sidecar_rights_statement="A different private rights statement.",
        sidecar_rights_evidence="sidecar.rights.prose-v1",
    )
    with pytest.raises(ValueError, match="rights evidence does not match the admitted manifestation"):
        ManualInboxAcquisition(
            source, manifestation, inbox, "acq.fixture.manual-inbox", canonical_registry=registry
        ).acquire()


def test_manual_inbox_recomputes_copied_policy_from_persisted_admission(tmp_path: Path, canonical_registry_factory) -> None:
    inbox = tmp_path / "inbox"
    source, manifestation, registry = _write_inbox(inbox, b"recorded\n", canonical_registry_factory)
    copied = manifestation.model_copy(update={"rights_class": "PUBLIC_DOMAIN", "public_export_allowed": True})
    supplied = source.model_copy(update={"manifestations": (copied,)})
    acquired = ManualInboxAcquisition(
        supplied, copied, inbox, "acq.fixture.manual-inbox", canonical_registry=registry
    ).acquire()
    assert acquired.rights_class == manifestation.rights_class
    assert acquired.public_export_allowed is False
