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
