"""Deterministic UTF-8 master normalisation with its configuration recorded in-band.

Offsets downstream always address the returned NFC bytes, rather than an
unrecorded view of a source object.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

_SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$", re.ASCII)


def require_semver(value: str, field: str = "tool_version") -> str:
    """Require the one frozen ASCII ``major.minor.patch`` spelling used by corpus transforms."""
    if not isinstance(value, str) or _SEMVER.fullmatch(value) is None:
        raise ValueError(f"{field} must match major.minor.patch")
    return value


class NormalisationConfig(BaseModel):
    """The small, frozen set of choices that defines a normalised master."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    unicode_form: Literal["NFC"] = "NFC"
    line_endings: Literal["LF"] = "LF"
    strip_bom: bool = True
    version: str = "1.0.0"

    @field_validator("version")
    @classmethod
    def version_is_semver(cls, value: str) -> str:
        return require_semver(value, "version")

    @property
    def fingerprint(self) -> str:
        encoded = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class NormalisedMaster(BaseModel):
    """The byte-addressable NFC master and the transforms actually applied."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    source_sha256: str
    normalised_sha256: str
    content: bytes
    transforms: tuple[str, ...]
    config_fingerprint: str


def normalise_master(content: bytes, config: NormalisationConfig) -> NormalisedMaster:
    """Apply the frozen transform sequence, refusing malformed UTF-8 rather than replacing it."""
    if not isinstance(content, bytes):
        raise TypeError("content must be bytes")
    if not isinstance(config, NormalisationConfig):
        raise TypeError("config must be a NormalisationConfig")
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("master content is not valid UTF-8") from error

    transformed = content
    transforms: list[str] = []
    if config.strip_bom and transformed.startswith(b"\xef\xbb\xbf"):
        # A repeated UTF-8 signature is still leading transport noise.  Record
        # this frozen transform once, irrespective of how many signatures it
        # removed, so a second pass is observably idle.
        while transformed.startswith(b"\xef\xbb\xbf"):
            transformed = transformed[3:]
        transforms.append("strip_utf8_bom")
    if b"\r\n" in transformed:
        transformed = transformed.replace(b"\r\n", b"\n")
        transforms.append("crlf_to_lf")
    if b"\r" in transformed:
        transformed = transformed.replace(b"\r", b"\n")
        transforms.append("cr_to_lf")
    # Decode after byte-level line-ending transforms.  The first decode above is
    # deliberately retained so an invalid input is refused before any output.
    normalised_text = unicodedata.normalize(config.unicode_form, transformed.decode("utf-8"))
    normalised = normalised_text.encode("utf-8")
    if normalised != transformed:
        transforms.append("nfc")
    return NormalisedMaster(
        source_sha256=hashlib.sha256(content).hexdigest(),
        normalised_sha256=hashlib.sha256(normalised).hexdigest(),
        content=normalised,
        transforms=tuple(transforms),
        config_fingerprint=config.fingerprint,
    )
