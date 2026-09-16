"""Content-addressed source storage with logical, relocatable locators."""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
from pathlib import Path
from typing import Any, Literal, Self, cast

from pydantic_core import core_schema

from ..domain.vocabularies import Availability
from ..persistence.database import resolve_env
from ..provenance.blob import STORAGE_URI_PATTERN

StorageClass = Literal["raw", "derived", "quarantine", "archive"]
_STORAGE_CLASSES = frozenset(("raw", "derived", "quarantine", "archive"))


class StorageUri(str):
    """A validated logical storage locator.

    The optional name is a display label only.  It never participates in resolving
    the content-addressed file.
    """

    def __new__(cls, value: str) -> Self:
        if not isinstance(value, str):
            raise TypeError("storage uri must be a string")
        match = STORAGE_URI_PATTERN.fullmatch(value)
        if match is None:
            raise ValueError("storage uri does not match the canonical storage-uri shape")
        if match["record_class"] not in _STORAGE_CLASSES:
            raise ValueError("storage uri class is not a supported storage class")
        return str.__new__(cls, value)

    @classmethod
    def parse(cls, value: str) -> StorageUri:
        return cls(value)

    @property
    def storage_class(self) -> StorageClass:
        match = STORAGE_URI_PATTERN.fullmatch(self)
        if match is None:  # pragma: no cover - construction is guarded by parse.
            raise ValueError("storage uri does not match the canonical storage-uri shape")
        return cast(StorageClass, match["record_class"])

    @property
    def sha256(self) -> str:
        match = STORAGE_URI_PATTERN.fullmatch(self)
        if match is None:  # pragma: no cover - construction is guarded by parse.
            raise ValueError("storage uri does not match the canonical storage-uri shape")
        return match["digest"]

    @property
    def name(self) -> str | None:
        match = STORAGE_URI_PATTERN.fullmatch(self)
        if match is None:  # pragma: no cover - construction is guarded by parse.
            raise ValueError("storage uri does not match the canonical storage-uri shape")
        return match["name"]

    @classmethod
    def format(cls, storage_class: StorageClass, sha256: str, name: str | None = None) -> StorageUri:
        suffix = f"/{name}" if name is not None else ""
        return cls.parse(f"holomind://{storage_class}/{sha256}{suffix}")

    @classmethod
    def __get_pydantic_core_schema__(cls, _source_type: Any, _handler: Any) -> core_schema.CoreSchema:
        return core_schema.no_info_after_validator_function(cls.parse, core_schema.str_schema(strict=True))


class StorageResolver:
    """Resolve logical locators beneath one configured data root."""

    def __init__(self, root: Path | None = None) -> None:
        value = str(root) if root is not None else resolve_env("HOLOMIND_DATA_ROOT")
        self.root = Path(value) if value else None

    def path(self, uri: StorageUri | str) -> Path:
        parsed = StorageUri.parse(str(uri))
        if self.root is None:
            raise ValueError("no data root is configured")
        return self.root / parsed.storage_class / parsed.sha256

    def availability(self, uri: StorageUri | str) -> Availability:
        parsed = StorageUri.parse(str(uri))
        if self.root is None:
            return "UNKNOWN"
        try:
            if not self.root.is_dir() or not os.access(self.root, os.R_OK | os.X_OK):
                return "SOURCE_BLOB_OFFLINE"
            class_root = self.root / parsed.storage_class
            if not class_root.is_dir() or not os.access(class_root, os.R_OK | os.X_OK):
                return "SOURCE_BLOB_OFFLINE"
            target = class_root / parsed.sha256
            if not target.exists():
                return "NOT_ACQUIRED"
            if not target.is_file() or not os.access(target, os.R_OK):
                return "SOURCE_BLOB_OFFLINE"
            return "AVAILABLE"
        except OSError:
            return "SOURCE_BLOB_OFFLINE"


class RawStore:
    """An immutable, content-addressed writer for the raw storage class."""

    def __init__(self, resolver: StorageResolver) -> None:
        self._resolver = resolver

    def put(self, content: bytes, name: str | None = None) -> StorageUri:
        if not isinstance(content, bytes):
            raise TypeError("raw content must be bytes")
        digest = hashlib.sha256(content).hexdigest()
        uri = StorageUri.format("raw", digest, name)
        target = self._resolver.path(uri)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                    raise ValueError("existing content-addressed object does not match its digest")
                return uri
            descriptor, temporary_name = tempfile.mkstemp(prefix=".incoming-", dir=target.parent)
            temporary = Path(temporary_name)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, target)
                if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                    raise ValueError("stored content-addressed object does not match its digest")
                temporary.unlink(missing_ok=True)
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        except OSError as error:
            raise OSError("raw storage object could not be written") from error
        return uri

    def open(self, uri: StorageUri | str):
        parsed = StorageUri.parse(str(uri))
        if parsed.storage_class != "raw":
            raise ValueError("raw store can open only raw storage uris")
        content = self._resolver.path(parsed).read_bytes()
        if hashlib.sha256(content).hexdigest() != parsed.sha256:
            raise ValueError("stored content-addressed object does not match its digest on read")
        return io.BytesIO(content)

    def digest_verified(self, uri: StorageUri | str) -> bool:
        parsed = StorageUri.parse(str(uri))
        if parsed.storage_class != "raw":
            return False
        try:
            with self.open(parsed):
                pass
        except (OSError, ValueError):
            return False
        return True
