"""Reading raw bytes back from content-addressed storage, and the offline state that stands in for a
missing root or a missing blob instead of a generic filesystem error."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Protocol

from ..persistence.database import resolve_env

# The one shape a storage uri ever has, holomind://<class>/<digest>[/<name>]: a class is a lowercase,
# hyphen/underscore identifier; a digest is exactly a sha256 hex string; an optional trailing name is a
# plain label, never a path, and a name made only of dots (which the character class alone would admit)
# names nothing beyond the digest directory itself. STORAGE_URI_PATTERN is matched against the whole
# string, so a query, a fragment, a parameter, an empty segment, a trailing slash or an upper-case scheme
# all fall outside it. It is the same shape the digital_manifestation.storage_uri check enforces in SQL
# (the 0004 allowlist together with 0005's refusal of a dots-only name); the two are proven equal over a
# probe list by the storage-uri allowlist tests.
_CLASS_SHAPE = r"[a-z][a-z0-9_-]*"
_DIGEST_SHAPE = r"[0-9a-f]{64}"
_NAME_SHAPE = r"(?!\.+\Z)[A-Za-z0-9._-]+"
STORAGE_URI_PATTERN = re.compile(
    rf"holomind://(?P<record_class>{_CLASS_SHAPE})/(?P<digest>{_DIGEST_SHAPE})(?:/(?P<name>{_NAME_SHAPE}))?"
)
_CLASS_PATTERN = re.compile(_CLASS_SHAPE)
_DIGEST_PATTERN = re.compile(_DIGEST_SHAPE)
_NAME_PATTERN = re.compile(_NAME_SHAPE)


class BlobOffline(Exception):
    """The configured data root, or the blob a storage uri names within it, could not be read. The
    message names the storage uri and the operating system's reason (``strerror`` and ``errno``), never
    the physical path: ``str()`` of an ``OSError`` renders its ``filename``, the location under the data
    root, which no message leaving this module carries."""


def _os_error_reason(error: OSError) -> str:
    reason = error.strerror or type(error).__name__
    return f"{reason} (errno {error.errno})" if error.errno is not None else reason


class BlobReader(Protocol):
    def read(self, storage_uri: str, start: int, end: int) -> bytes: ...

    def digest(self, storage_uri: str) -> str: ...


def _root_from_env() -> Path | None:
    value = resolve_env("HOLOMIND_DATA_ROOT")
    if not value:
        return None
    root = Path(value)
    return root if root.is_dir() else None


def _describe_refusal(storage_uri: str) -> str:
    """Name the clause of ``STORAGE_URI_PATTERN`` a refused uri fails; only ever called after the whole
    pattern has already refused the string, so it decides the message, never the outcome."""
    scheme, separator, remainder = storage_uri.partition("://")
    if not separator or scheme.lower() != "holomind":
        return f"{storage_uri!r} is not a holomind:// storage uri"
    if scheme != "holomind":
        return f"{storage_uri!r} spells the scheme in upper case; a storage uri scheme is exactly holomind"
    if any(marker in remainder for marker in ("?", "#", ";")):
        return f"{storage_uri!r} carries a query, fragment or parameter, which a storage uri never has"
    segments = remainder.split("/")
    if "" in segments[1:]:
        return f"{storage_uri!r} names an empty path segment (a doubled or trailing slash)"
    if not _CLASS_PATTERN.fullmatch(segments[0]):
        return f"{storage_uri!r} names a class outside the allowed shape"
    if len(segments) < 2:
        return f"{storage_uri!r} names no digest"
    if not _DIGEST_PATTERN.fullmatch(segments[1]):
        return f"{storage_uri!r} names a digest outside the allowed shape"
    if len(segments) > 3:
        return f"{storage_uri!r} names more path segments than class/digest/name allows"
    if len(segments) == 3 and not _NAME_PATTERN.fullmatch(segments[2]):
        return f"{storage_uri!r} names a trailing segment outside the allowed shape"
    return f"{storage_uri!r} is not a holomind://<class>/<digest>[/<name>] storage uri"


def _resolve(storage_uri: str) -> tuple[str, str]:
    """Split a ``holomind://<class>/<sha256>[/<name>]`` uri into its class and digest; the blob's
    physical location is content-addressed by the digest alone, so an optional trailing name is a
    human-readable label only. The whole string must match ``STORAGE_URI_PATTERN``; anything else --
    a relative-path escape disguised as a segment, a query, a fragment, a parameter, an empty or
    trailing segment, an upper-case scheme -- is refused with the failing clause named."""
    match = STORAGE_URI_PATTERN.fullmatch(storage_uri)
    if match is None:
        raise ValueError(_describe_refusal(storage_uri))
    return match["record_class"], match["digest"]


class FilesystemBlobReader:
    """A ``BlobReader`` over ``HOLOMIND_DATA_ROOT/<class>/<sha256>``.

    ``root`` wins when given; otherwise ``HOLOMIND_DATA_ROOT`` is resolved from the environment, else
    ``.env``. Nothing is checked until a blob is actually read. At that point the storage uri is
    validated first -- a malformed one is a ``ValueError`` naming the failing clause, whatever the root
    -- and availability second: an absent root, an absent file, and a file or directory the process is
    refused permission to read (``PermissionError`` and every other ``OSError``) all raise
    ``BlobOffline``, never a generic filesystem error. An offline message names the logical uri only.
    """

    def __init__(self, root: Path | None = None) -> None:
        self._root = root if root is not None else _root_from_env()

    def _path(self, storage_uri: str) -> Path:
        # The uri before the root: a string that is not a storage uri at all is a caller's error, not an
        # availability outcome, and is never echoed into an offline detail.
        record_class, digest = _resolve(storage_uri)
        if self._root is None:
            raise BlobOffline(f"no data root is configured; cannot resolve {storage_uri!r}")
        try:
            root = self._root.resolve()
            resolved = (self._root / record_class / digest).resolve()
            # A symlink planted inside the root (or a parent-directory reference reaching the same place
            # another way) can still point outside it; resolving both paths and checking containment
            # catches that even though _resolve() already refused every uri shape that could spell an
            # escape directly.
            if not resolved.is_relative_to(root):
                raise ValueError(f"refusing a blob path that escapes the data root: {storage_uri!r}")
            stored = resolved.is_file()
        except OSError as error:
            # `from None`: the OSError carries the physical path in its filename attribute, which a
            # chained cause would render in any full traceback; the reason and errno are kept above.
            raise BlobOffline(
                f"could not resolve {storage_uri!r} under the data root: {_os_error_reason(error)}"
            ) from None
        if not stored:
            raise BlobOffline(f"no blob is stored for {storage_uri!r}")
        return resolved

    def read(self, storage_uri: str, start: int, end: int) -> bytes:
        path = self._path(storage_uri)
        try:
            with path.open("rb") as stream:
                stream.seek(start)
                return stream.read(end - start)
        except OSError as error:
            # PermissionError is an OSError subclass; either way the blob under a configured, existing
            # root could not actually be read, the same offline outcome as a root or a blob that is
            # simply absent, not a generic filesystem error a caller would have to handle separately.
            raise BlobOffline(f"could not read {storage_uri!r}: {_os_error_reason(error)}") from None

    def digest(self, storage_uri: str) -> str:
        path = self._path(storage_uri)
        try:
            content = path.read_bytes()
        except OSError as error:
            raise BlobOffline(f"could not read {storage_uri!r}: {_os_error_reason(error)}") from None
        return hashlib.sha256(content).hexdigest()
