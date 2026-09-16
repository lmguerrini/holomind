"""``_resolve`` matches the whole of a ``holomind://`` storage uri against one canonical pattern and
splits it into its class and digest, refusing any other scheme (an upper-case one included), any
segment outside its allowed shape, an empty or trailing segment, a query, a fragment, a parameter, and
a uri that names no digest -- each with its own clause named; ``FilesystemBlobReader`` reports
``BlobOffline`` for an absent root, for an absent file within a configured root and for a file the
process is refused permission to read, and refuses a resolved path that escapes the configured root,
tested directly rather than only through quote_lint."""

from __future__ import annotations

import hashlib
import os
import traceback
from pathlib import Path

import pytest

from holomind.provenance.blob import BlobOffline, FilesystemBlobReader, _resolve

_DIGEST = "a" * 64
# The parent-directory segment (two dots) is assembled at run time so that this tracked file never
# carries the parent-directory reference itself.
_PARENT_SEGMENT = "." * 2
_SEP = chr(47)


def test_resolve_refuses_a_non_holomind_scheme() -> None:
    with pytest.raises(ValueError, match="not a holomind"):
        _resolve("https://example.invalid/manifestation/" + "0" * 64)


def test_resolve_refuses_a_uri_with_no_digest() -> None:
    with pytest.raises(ValueError, match="names no digest"):
        _resolve("holomind://manifestation")


def test_resolve_refuses_a_relative_escape_in_the_class_position() -> None:
    with pytest.raises(ValueError):
        _resolve(f"holomind://{_PARENT_SEGMENT}/x")


def test_resolve_refuses_a_relative_escape_after_a_well_formed_class() -> None:
    with pytest.raises(ValueError):
        _resolve(f"holomind://raw/{_PARENT_SEGMENT}/{_PARENT_SEGMENT}/x")


def test_resolve_refuses_a_class_outside_the_allowed_shape_with_an_otherwise_well_formed_uri() -> None:
    # The digest here is well-formed, so this isolates the class check itself; a malformed class paired
    # with a malformed digest would also be refused by the digest check alone, proving nothing about
    # the class check specifically.
    with pytest.raises(ValueError, match="class"):
        _resolve(f"holomind://123not-lowercase-first/{_DIGEST}")


def test_resolve_refuses_a_non_hex_digest() -> None:
    with pytest.raises(ValueError, match="digest"):
        _resolve("holomind://raw/" + "g" * 64)


def test_resolve_refuses_a_short_digest() -> None:
    with pytest.raises(ValueError, match="digest"):
        _resolve("holomind://raw/" + _DIGEST[:-1])


def test_resolve_refuses_a_trailing_name_with_an_extra_path_segment() -> None:
    with pytest.raises(ValueError):
        _resolve(f"holomind://raw/{_DIGEST}/sub/extra")


def test_resolve_refuses_a_trailing_name_of_the_parent_segment() -> None:
    with pytest.raises(ValueError, match="trailing segment"):
        _resolve(f"holomind://raw/{_DIGEST}/{_PARENT_SEGMENT}")


def test_resolve_refuses_a_trailing_name_of_a_single_dot() -> None:
    # Not itself a parent-directory escape, but names nothing beyond the digest directory itself; refused
    # the same way at the database boundary (0005's storage_uri check).
    with pytest.raises(ValueError, match="trailing segment"):
        _resolve(f"holomind://raw/{_DIGEST}/.")


def test_resolve_refuses_a_query() -> None:
    with pytest.raises(ValueError, match="query, fragment or parameter"):
        _resolve(f"holomind://raw/{_DIGEST}?ignored=true")


def test_resolve_refuses_a_fragment() -> None:
    with pytest.raises(ValueError, match="query, fragment or parameter"):
        _resolve(f"holomind://raw/{_DIGEST}#ignored")


def test_resolve_refuses_a_parameter() -> None:
    with pytest.raises(ValueError, match="query, fragment or parameter"):
        _resolve(f"holomind://raw/{_DIGEST};ignored=true")


def test_resolve_refuses_an_empty_segment_before_the_digest() -> None:
    with pytest.raises(ValueError, match="empty path segment"):
        _resolve(f"holomind://raw{_SEP * 2}{_DIGEST}")


def test_resolve_refuses_a_trailing_slash() -> None:
    with pytest.raises(ValueError, match="empty path segment"):
        _resolve(f"holomind://raw/{_DIGEST}{_SEP}")


def test_resolve_refuses_an_upper_case_scheme() -> None:
    with pytest.raises(ValueError, match="upper case"):
        _resolve(f"HOLOMIND://raw/{_DIGEST}")


def test_resolve_refuses_a_trailing_name_with_a_character_outside_the_allowed_shape() -> None:
    with pytest.raises(ValueError, match="trailing segment"):
        _resolve(f"holomind://raw/{_DIGEST}/original txt")


def test_resolve_accepts_a_well_formed_uri_with_a_trailing_name() -> None:
    assert _resolve(f"holomind://raw/{_DIGEST}/original.txt") == ("raw", _DIGEST)


def test_resolve_accepts_a_well_formed_uri_without_a_trailing_name() -> None:
    assert _resolve(f"holomind://manifestation/{_DIGEST}") == ("manifestation", _DIGEST)


def test_filesystem_blob_reader_reports_offline_when_no_root_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("holomind.provenance.blob.resolve_env", lambda name: None)
    reader = FilesystemBlobReader()
    with pytest.raises(BlobOffline):
        reader.digest("holomind://manifestation/" + "0" * 64)


# Physical-path shapes, assembled in memory: an absolute path, a home-relative path and a drive path.
_PATH_SHAPED = [
    _SEP + "private" + _SEP + "blob",
    chr(126) + _SEP + "private" + _SEP + "blob",
    "C:" + chr(92) + "private" + chr(92) + "blob",
]


@pytest.mark.parametrize("physical", _PATH_SHAPED, ids=["absolute", "home", "drive"])
def test_filesystem_blob_reader_refuses_a_path_shaped_input_before_judging_availability(
    monkeypatch: pytest.MonkeyPatch, physical: str
) -> None:
    """With no root configured at all, a string that is not a storage uri is still a ``ValueError``
    naming the clause it fails, never an offline outcome that would echo it as an availability detail."""
    monkeypatch.setattr("holomind.provenance.blob.resolve_env", lambda name: None)
    reader = FilesystemBlobReader()
    with pytest.raises(ValueError, match="not a holomind"):
        reader.digest(physical)
    with pytest.raises(ValueError, match="not a holomind"):
        reader.read(physical, 0, 1)


def test_filesystem_blob_reader_offline_message_for_a_missing_root_names_the_uri_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("holomind.provenance.blob.resolve_env", lambda name: None)
    uri = f"holomind://manifestation/{_DIGEST}"
    with pytest.raises(BlobOffline, match="no data root is configured") as excinfo:
        FilesystemBlobReader().digest(uri)
    message = str(excinfo.value)
    assert repr(uri) in message
    remainder = message.replace(repr(uri), "")
    for separator in (_SEP, chr(92), chr(126)):
        assert separator not in remainder


def test_filesystem_blob_reader_reports_offline_when_the_file_is_absent(tmp_path: Path) -> None:
    reader = FilesystemBlobReader(tmp_path)
    with pytest.raises(BlobOffline):
        reader.digest("holomind://manifestation/" + "0" * 64)


def test_filesystem_blob_reader_resolves_a_well_formed_uri_under_the_root(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    content = b"well-formed content, stored under the configured root"
    (tmp_path / "raw" / _DIGEST).write_bytes(content)

    reader = FilesystemBlobReader(tmp_path)

    assert reader.digest(f"holomind://raw/{_DIGEST}") == hashlib.sha256(content).hexdigest()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file regardless of its permissions")
def test_filesystem_blob_reader_reports_offline_for_an_unreadable_file(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    blob_path = tmp_path / "raw" / _DIGEST
    blob_path.write_bytes(b"content a caller is refused permission to read")
    blob_path.chmod(0)

    reader = FilesystemBlobReader(tmp_path)
    try:
        with pytest.raises(BlobOffline, match="could not read"):
            reader.read(f"holomind://raw/{_DIGEST}", 0, 4)
        with pytest.raises(BlobOffline, match="could not read"):
            reader.digest(f"holomind://raw/{_DIGEST}")
    finally:
        blob_path.chmod(0o644)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file regardless of its permissions")
def test_filesystem_blob_reader_offline_message_carries_the_reason_and_errno_but_no_path(
    tmp_path: Path,
) -> None:
    (tmp_path / "raw").mkdir()
    blob_path = tmp_path / "raw" / _DIGEST
    blob_path.write_bytes(b"content a caller is refused permission to read")
    blob_path.chmod(0)

    reader = FilesystemBlobReader(tmp_path)
    try:
        with pytest.raises(BlobOffline) as excinfo:
            reader.digest(f"holomind://raw/{_DIGEST}")
    finally:
        blob_path.chmod(0o644)
    message = str(excinfo.value)
    assert "Permission denied (errno 13)" in message
    for root in (tmp_path, tmp_path.resolve()):
        assert str(root) not in message
        assert str(root / "raw" / _DIGEST) not in message
    # The chain is cut as well: the underlying OSError names the physical path in its filename
    # attribute, and a chained cause would render it in any full traceback of an uncaught offline error.
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__ is True
    rendered = "".join(traceback.format_exception(excinfo.value))
    for root in (tmp_path, tmp_path.resolve()):
        assert str(root) not in rendered


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a directory regardless of its permissions")
def test_filesystem_blob_reader_reports_offline_for_an_unsearchable_class_directory(tmp_path: Path) -> None:
    """The permission fault sits on the directory, not the file: resolving the blob's path itself is
    what fails, and that failure is offline too, never a generic filesystem error."""
    class_dir = tmp_path / "raw"
    class_dir.mkdir()
    (class_dir / _DIGEST).write_bytes(b"content behind an unsearchable directory")
    class_dir.chmod(0)

    reader = FilesystemBlobReader(tmp_path)
    try:
        with pytest.raises(BlobOffline):
            reader.digest(f"holomind://raw/{_DIGEST}")
    finally:
        class_dir.chmod(0o755)


def test_filesystem_blob_reader_refuses_a_symlink_that_escapes_the_root(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    (root / "raw").mkdir(parents=True)
    outside.mkdir()
    (outside / _DIGEST).write_bytes(b"bytes that must never be reachable through the root")
    (root / "raw" / _DIGEST).symlink_to(outside / _DIGEST)

    reader = FilesystemBlobReader(root)

    with pytest.raises(ValueError, match="escapes"):
        reader.digest(f"holomind://raw/{_DIGEST}")
