from __future__ import annotations

import hashlib

import pytest

from holomind.corpus.adapters import InternetArchiveAcquisition
from holomind.corpus.registry import ManifestationRecord, SourceRecord


def _admitted(content: bytes) -> tuple[SourceRecord, ManifestationRecord]:
    manifestation = ManifestationRecord(
        manifestation_id="hm.manifestation.ia-fixture", repository="internet_archive", repository_id="fixture-item",
        landing_page="archive-fixture-item", preferred_formats=("text/plain",), sha256=hashlib.sha256(content).hexdigest(),
        availability="AVAILABLE", rights_statement="Fixture public-domain text.", rights_evidence="fixture.ia.rights-v1",
        rights_class="PUBLIC_DOMAIN", public_export_allowed=False, asset_class="text",
    )
    return SourceRecord(source_id="hm.source.ia-fixture", work="Fixture", edition="v1", language="la", tier="TIER_0", status="ACTIVE", manifestations=(manifestation,)), manifestation


def test_internet_archive_accepts_only_the_manifest_bound_metadata_file() -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    acquired = InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content).acquire()
    assert acquired.content == content
    assert acquired.expected_sha256 == manifestation.sha256


def test_internet_archive_refuses_metadata_size_or_manifest_digest_mismatch() -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": "1"}]}
    with pytest.raises(ValueError, match="size"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content).acquire()
    manifestation = manifestation.model_copy(update={"sha256": "0" * 64})
    source = source.model_copy(update={"manifestations": (manifestation,)})
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    with pytest.raises(ValueError, match="digest"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content).acquire()


def test_internet_archive_refuses_an_unbound_identifier_or_ambiguous_named_file() -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    wrong_identifier = {"metadata": {"identifier": "another-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    with pytest.raises(ValueError, match="identifier"):
        InternetArchiveAcquisition(source, manifestation, wrong_identifier, "fixture_djvu.txt", content).acquire()
    duplicate = {"metadata": {"identifier": "fixture-item"}, "files": [
        {"name": "fixture_djvu.txt", "size": str(len(content))},
        {"name": "fixture_djvu.txt", "size": str(len(content))},
    ]}
    with pytest.raises(ValueError, match="exactly one"):
        InternetArchiveAcquisition(source, manifestation, duplicate, "fixture_djvu.txt", content).acquire()


def test_internet_archive_preserves_full_raw_content_and_carries_a_bounded_reviewed_range() -> None:
    content = b"preface\nLatin master\nfollowing work\n"
    source, manifestation = _admitted(content)
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    acquired = InternetArchiveAcquisition(
        source, manifestation, metadata, "fixture_djvu.txt", content,
        extract_start_byte=len(b"preface\n"),
        extract_end_byte=len(b"preface\nLatin master\n"),
        review_required=True,
        decision_reference="D-012",
    ).acquire()
    assert acquired.content == content
    assert acquired.content[acquired.extract_start_byte : acquired.extract_end_byte] == b"Latin master\n"
    assert acquired.review_required is True
    assert acquired.decision_reference == "D-012"


def test_internet_archive_refuses_a_decision_reference_without_a_review_interrupt() -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    with pytest.raises(ValueError, match="requires a review interrupt"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content, decision_reference="D-012")
    with pytest.raises(ValueError, match="extract_end_byte"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content, extract_end_byte=len(content) + 1)
