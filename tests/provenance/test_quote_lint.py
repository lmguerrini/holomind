"""quote_lint verifies a citation's cited bytes against its manifestation, with explicit fault injection
into the stored blob rather than the citation."""

from __future__ import annotations

import hashlib
import os
import unicodedata
from pathlib import Path

import pytest
from pydantic import ValidationError

from holomind.domain.documentary import Citation
from holomind.provenance.blob import FilesystemBlobReader
from holomind.provenance.locator import Locator
from holomind.provenance.quote_lint import quote_lint

_TEXT = b"Synthetic witnesses use invented text only."


def _write_master(root: Path, content: bytes) -> str:
    digest = hashlib.sha256(content).hexdigest()
    manifestation_dir = root / "manifestation"
    manifestation_dir.mkdir(parents=True, exist_ok=True)
    (manifestation_dir / digest).write_bytes(content)
    return digest


def _citation(content_digest: str, start: int, end: int, quoted_text: str) -> Citation:
    return Citation(
        id="hm.citation.synthetic-quote-lint",
        manifestation_id="hm.manifestation.synthetic-quote-lint",
        content_digest=content_digest,
        start_byte=start,
        end_byte=end,
        quoted_text=quoted_text,
        language="en",
        temporal_answer="undetermined",
        recorded_at="2026-01-01T00:00:00Z",
        work="Synthetic work",
        edition="Synthetic edition",
    )


def test_green_when_digest_and_text_both_match(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOLOMIND_DATA_ROOT", str(tmp_path))
    digest = _write_master(tmp_path, _TEXT)
    citation = _citation(digest, 0, len(_TEXT), _TEXT.decode())
    result = quote_lint(citation, FilesystemBlobReader())
    assert result.status == "GREEN"


def test_green_when_the_stored_bytes_are_nfd_and_the_quoted_text_is_nfc_with_other_whitespace(
    tmp_path: Path,
) -> None:
    """The comparison is over NFC-normalised, whitespace-collapsed text on both sides: the blob holds
    the decomposed form with a tab and doubled spaces, the citation quotes the composed form with
    single spaces, and the digest is the stored bytes' own."""
    composed = "Le r\u00e9sum\u00e9 \u00e9tait  pr\u00eat.\tVoil\u00e0."
    decomposed = unicodedata.normalize("NFD", composed)
    assert decomposed != composed
    stored = decomposed.encode("utf-8")
    digest = _write_master(tmp_path, stored)
    quoted = unicodedata.normalize("NFC", " ".join(composed.split()))
    assert quoted != decomposed
    citation = _citation(digest, 0, len(stored), quoted)

    result = quote_lint(citation, FilesystemBlobReader(tmp_path))

    assert result.status == "GREEN"


def test_red_on_digest_mismatch_after_the_stored_bytes_are_altered(tmp_path: Path) -> None:
    digest = _write_master(tmp_path, _TEXT)
    citation = _citation(digest, 0, len(_TEXT), _TEXT.decode())
    altered = bytearray(_TEXT)
    altered[5] ^= 0xFF
    (tmp_path / "manifestation" / digest).write_bytes(bytes(altered))

    result = quote_lint(citation, FilesystemBlobReader(tmp_path))

    assert result.status == "RED"
    assert "digest" in result.detail


def test_red_on_text_mismatch_once_the_digest_is_recomputed_for_the_altered_file(tmp_path: Path) -> None:
    altered = bytearray(_TEXT)
    altered[5] = ord("X")  # stays valid utf-8 so the fault is isolated to the text comparison
    altered_digest = _write_master(tmp_path, bytes(altered))
    citation = _citation(altered_digest, 0, len(_TEXT), _TEXT.decode())

    result = quote_lint(citation, FilesystemBlobReader(tmp_path))

    assert result.status == "RED"
    assert "quoted_text" in result.detail


def test_red_when_the_cited_bytes_are_not_utf8_text(tmp_path: Path) -> None:
    """The digest matches -- the citation names the stored bytes as they are -- but the cited range is
    not valid utf-8, which is its own fault, named before any text comparison."""
    stored = _TEXT[:9] + b"\xff" + _TEXT[10:]
    digest = _write_master(tmp_path, stored)
    result = quote_lint(_citation(digest, 0, len(stored), _TEXT.decode()), FilesystemBlobReader(tmp_path))
    assert result.status == "RED"
    assert result.detail == "the cited bytes are not valid utf-8 text"


def test_red_when_the_cited_range_reaches_past_the_end_of_the_stored_bytes(tmp_path: Path) -> None:
    digest = _write_master(tmp_path, _TEXT)
    past_eof = len(_TEXT) + 50
    citation = _citation(digest, 0, past_eof, _TEXT.decode())

    result = quote_lint(citation, FilesystemBlobReader(tmp_path))

    assert result.status == "RED"
    assert str(len(_TEXT)) in result.detail


def test_source_blob_offline_when_the_root_is_absent(tmp_path: Path) -> None:
    digest = _write_master(tmp_path, _TEXT)
    citation = _citation(digest, 0, len(_TEXT), _TEXT.decode())
    missing_root = tmp_path / "does-not-exist"

    result = quote_lint(citation, FilesystemBlobReader(missing_root))

    assert result.status == "SOURCE_BLOB_OFFLINE"


def test_source_blob_offline_when_the_blob_itself_is_absent(tmp_path: Path) -> None:
    citation = _citation("0" * 64, 0, len(_TEXT), _TEXT.decode())
    result = quote_lint(citation, FilesystemBlobReader(tmp_path))
    assert result.status == "SOURCE_BLOB_OFFLINE"


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file regardless of its permissions")
def test_source_blob_offline_when_the_blob_cannot_be_read(tmp_path: Path) -> None:
    digest = _write_master(tmp_path, _TEXT)
    citation = _citation(digest, 0, len(_TEXT), _TEXT.decode())
    blob_path = tmp_path / "manifestation" / digest
    blob_path.chmod(0)

    try:
        result = quote_lint(citation, FilesystemBlobReader(tmp_path))
    finally:
        blob_path.chmod(0o644)

    assert result.status == "SOURCE_BLOB_OFFLINE"
    assert "could not read" in result.detail


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file regardless of its permissions")
def test_source_blob_offline_detail_never_names_the_data_root(tmp_path: Path) -> None:
    """``str()`` of the ``OSError`` renders its ``filename``, the physical path under the data root;
    the detail carries the operating system's reason and errno only."""
    digest = _write_master(tmp_path, _TEXT)
    citation = _citation(digest, 0, len(_TEXT), _TEXT.decode())
    blob_path = tmp_path / "manifestation" / digest
    blob_path.chmod(0)

    try:
        result = quote_lint(citation, FilesystemBlobReader(tmp_path))
    finally:
        blob_path.chmod(0o644)

    assert result.status == "SOURCE_BLOB_OFFLINE"
    # The storage uri itself (holomind://manifestation/<digest>) is named; the root, in either of its
    # spellings, and the physical file path under it are not.
    for root in (tmp_path, tmp_path.resolve()):
        assert str(root) not in result.detail
        assert str(root / "manifestation" / digest) not in result.detail
    assert "Permission denied" in result.detail
    assert "errno 13" in result.detail


def test_end_byte_not_after_start_byte_is_refused_by_the_domain() -> None:
    with pytest.raises(ValidationError):
        _citation("0" * 64, 10, 10, "x")


def test_locator_also_refuses_end_byte_not_after_start_byte() -> None:
    with pytest.raises(ValidationError):
        Locator(
            manifestation_id="hm.manifestation.synthetic",
            content_digest="0" * 64,
            start_byte=5,
            end_byte=5,
        )
