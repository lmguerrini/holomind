from __future__ import annotations

import hashlib

import pytest

from holomind.corpus.adapters import InternetArchiveAcquisition
from holomind.corpus.registry import ManifestationRecord, SourceRecord


def _admitted(
    content: bytes, *, review_required: bool = False, page_anchors: tuple[str, str] | None = None
) -> tuple[SourceRecord, ManifestationRecord]:
    manifestation = ManifestationRecord(
        manifestation_id="hm.manifestation.ia-fixture", repository="internet_archive", repository_id="fixture-item",
        landing_page="archive-fixture-item", preferred_formats=("text/plain",), sha256=hashlib.sha256(content).hexdigest(),
        availability="AVAILABLE", rights_statement="Fixture public-domain text.", rights_evidence="fixture.ia.rights-v1",
        rights_class="PUBLIC_DOMAIN", public_export_allowed=False, automated_download_allowed=True, review_required=review_required,
        review_decision_reference=None,
        page_anchor_start=page_anchors[0] if page_anchors else None,
        page_anchor_end=page_anchors[1] if page_anchors else None, asset_class="text",
    )
    return SourceRecord(source_id="hm.source.ia-fixture", work="Fixture", edition="v1", language="la", tier="TIER_0", status="ACTIVE", manifestations=(manifestation,)), manifestation


def test_internet_archive_accepts_only_the_manifest_bound_metadata_file(canonical_registry_factory) -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    acquired = InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content, canonical_registry=registry).acquire()
    assert acquired.content == content
    assert acquired.expected_sha256 == manifestation.sha256


def test_internet_archive_refuses_metadata_size_mismatch(canonical_registry_factory) -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": "1"}]}
    with pytest.raises(ValueError, match="size"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content, canonical_registry=registry).acquire()


def test_internet_archive_refuses_content_with_a_digest_that_differs_from_persisted_admission(
    canonical_registry_factory,
) -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    tampered = b"archive text?"
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(tampered))}]}
    with pytest.raises(ValueError, match="Internet Archive file digest does not match the admitted manifestation"):
        InternetArchiveAcquisition(
            source, manifestation, metadata, "fixture_djvu.txt", tampered, canonical_registry=registry
        ).acquire()


def test_internet_archive_ignores_a_caller_copied_sha256_in_favor_of_persisted_admission(
    canonical_registry_factory,
) -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    manifestation = manifestation.model_copy(update={"sha256": "0" * 64})
    source = source.model_copy(update={"manifestations": (manifestation,)})
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    acquired = InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content, canonical_registry=registry).acquire()
    assert acquired.expected_sha256 == hashlib.sha256(content).hexdigest()


def test_internet_archive_refuses_an_unbound_identifier_or_ambiguous_named_file(canonical_registry_factory) -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    wrong_identifier = {"metadata": {"identifier": "another-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    with pytest.raises(ValueError, match="identifier"):
        InternetArchiveAcquisition(source, manifestation, wrong_identifier, "fixture_djvu.txt", content, canonical_registry=registry).acquire()
    duplicate = {"metadata": {"identifier": "fixture-item"}, "files": [
        {"name": "fixture_djvu.txt", "size": str(len(content))},
        {"name": "fixture_djvu.txt", "size": str(len(content))},
    ]}
    with pytest.raises(ValueError, match="exactly one"):
        InternetArchiveAcquisition(source, manifestation, duplicate, "fixture_djvu.txt", content, canonical_registry=registry).acquire()


def test_internet_archive_preserves_full_raw_content_and_carries_a_bounded_reviewed_range(canonical_registry_factory) -> None:
    content = b"preface\nLatin master\nfollowing work\n"
    source, manifestation = _admitted(content, review_required=True, page_anchors=("synthetic-anchor-a", "synthetic-anchor-b"))
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    acquired = InternetArchiveAcquisition(
        source, manifestation, metadata, "fixture_djvu.txt", content,
        extract_start_byte=len(b"preface\n"),
        extract_end_byte=len(b"preface\nLatin master\n"),
        canonical_registry=registry,
    ).acquire()
    assert acquired.content == content
    assert acquired.content[acquired.extract_start_byte : acquired.extract_end_byte] == b"Latin master\n"
    assert acquired.review_required is True
    assert acquired.decision_reference is None
    assert (acquired.page_anchor_start, acquired.page_anchor_end) == ("synthetic-anchor-a", "synthetic-anchor-b")


def test_internet_archive_refuses_out_of_range_extraction(canonical_registry_factory) -> None:
    content = b"archive text\n"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture_djvu.txt", "size": str(len(content))}]}
    with pytest.raises(ValueError, match="extract_end_byte"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture_djvu.txt", content, extract_end_byte=len(content) + 1, canonical_registry=registry)


def test_internet_archive_refuses_payload_that_does_not_match_named_pdf_mime(canonical_registry_factory) -> None:
    content = b"not a pdf"
    source, manifestation = _admitted(content)
    source, registry = canonical_registry_factory(source)
    manifestation = source.manifestations[0]
    metadata = {"metadata": {"identifier": "fixture-item"}, "files": [{"name": "fixture.pdf", "size": str(len(content))}]}
    with pytest.raises(ValueError, match="do not match application/pdf"):
        InternetArchiveAcquisition(source, manifestation, metadata, "fixture.pdf", content, canonical_registry=registry).acquire()
