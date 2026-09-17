"""Deterministic paragraph segmentation whose text is checked against master bytes.

The validation makes a derivative passage a byte-range claim, not merely a
piece of similarly-looking copied text.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..domain.documentary import HumanAnchor
from ..domain.identity import derivation_key
from .normalise import NormalisedMaster
from .registry import ManifestationRecord, SourceRecord

SegmentationRule = Literal["paragraph_blocks_v1", "page_anchored_blocks_v1", "synthetic_witness_v1"]
_DECLARED_RULE = "declared-rule:registry-source-language-v1"
_SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$", re.ASCII)


def _refuse_path_shaped(value: str, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or any(character.isspace() for character in value)
        or value.startswith(("/", "~", "\\"))
        or "/" in value
        or "\\" in value
        or value.lower().startswith("file:")
        or re.match(r"^[A-Za-z]:", value) is not None
    ):
        raise ValueError(f"{field} must not be path-shaped")


def _require_tool_version(value: str) -> None:
    if not isinstance(value, str) or _SEMVER.fullmatch(value) is None:
        raise ValueError("tool_version must match major.minor.patch")


class LanguageRecord(BaseModel):
    """A reproducible declared-language result, including explicit uncertainty."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    code: str = Field(min_length=1)
    canonical_code: str | None = None
    method: str = Field(min_length=1)
    fingerprint: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def rule_is_explicit(self) -> LanguageRecord:
        if self.method == "undetermined":
            if self.code != "undetermined" or self.canonical_code is not None or self.confidence != 0.0:
                raise ValueError("undetermined language must be explicit with confidence 0.0")
            return self
        if self.method != _DECLARED_RULE or self.confidence != 1.0:
            raise ValueError("language must use the recorded declared rule, never a default")
        return self


def declared_language(source: SourceRecord) -> LanguageRecord:
    """Record the registry language rule or an explicit undetermined result."""
    if not isinstance(source, SourceRecord):
        raise TypeError("source must be a SourceRecord")
    payload = {"rule": _DECLARED_RULE, "source_id": source.source_id, "language": source.language}
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    ).hexdigest()
    if source.language is None:
        return LanguageRecord(
            code="undetermined",
            canonical_code=None,
            method="undetermined",
            fingerprint=fingerprint,
            confidence=0.0,
        )
    # English is operationally declared but never canonical in this corpus scope.
    primary_subtag = re.split(r"[-_]", source.language, maxsplit=1)[0].lower()
    return LanguageRecord(
        code=source.language,
        canonical_code=None if primary_subtag in {"en", "eng", "english"} else source.language,
        method=_DECLARED_RULE,
        fingerprint=fingerprint,
        confidence=1.0,
    )


class PassageDerivative(BaseModel):
    """A CDM-shaped passage plus its checked text and language provenance.

    ``master`` is intentionally excluded from serialisation: it exists only to
    make construction prove the byte-range invariant.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: str
    source_id: str
    manifestation_id: str
    extraction_revision: str
    content_digest: str
    start_byte: int = Field(ge=0)
    end_byte: int = Field(ge=0)
    human_anchor: HumanAnchor | None = None
    language: LanguageRecord
    aliases: tuple[str, ...] = ()
    text: str
    derivation_key: str
    master: bytes = Field(exclude=True, repr=False)

    @model_validator(mode="after")
    def text_is_exact_byte_range(self) -> PassageDerivative:
        if self.start_byte >= self.end_byte:
            raise ValueError("start_byte must precede end_byte")
        _refuse_path_shaped(self.source_id, "source_id")
        _refuse_path_shaped(self.manifestation_id, "manifestation_id")
        if self.language is None:
            raise ValueError("passage requires a language record")
        if self.end_byte > len(self.master):
            raise ValueError("passage end_byte must not exceed the master length")
        if self.content_digest != hashlib.sha256(self.master).hexdigest():
            raise ValueError("passage content_digest must equal the master digest")
        if self.human_anchor is None or not self.human_anchor.section or not self.human_anchor.line:
            raise ValueError("passage requires a human_anchor with section and line")
        try:
            expected = self.master[self.start_byte : self.end_byte].decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("passage range does not align to UTF-8 characters") from error
        if self.text != expected:
            raise ValueError("passage text must equal the decoded master byte range")
        return self

    @classmethod
    def from_master(cls, master: NormalisedMaster, **fields: object) -> PassageDerivative:
        """Construct with the normalised master attached for the invariant check."""
        if not isinstance(master, NormalisedMaster):
            raise TypeError("master must be a NormalisedMaster")
        return cls(master=master.content, content_digest=master.normalised_sha256, **fields)


def _ranges(content: bytes) -> tuple[tuple[int, int, int], ...]:
    """Maximal non-blank-line ranges, preserving all intra-paragraph whitespace."""
    starts: list[tuple[int, int, int]] = []
    offset = 0
    current_start: int | None = None
    current_line: int | None = None
    line_number = 1
    for part in content.splitlines(keepends=True):
        raw_line = part[:-1] if part.endswith(b"\n") else part
        if raw_line.decode("utf-8").strip():
            if current_start is None:
                current_start, current_line = offset, line_number
        elif current_start is not None:
            starts.append((current_start, offset, current_line or line_number))
            current_start = current_line = None
        offset += len(part)
        line_number += 1
    if current_start is not None:
        starts.append((current_start, len(content), current_line or line_number))
    return tuple(starts)


def _admitted_page_range(manifestation: ManifestationRecord) -> str:
    """Return the sole page label authorised by the admitted manifestation."""
    start, end = manifestation.page_anchor_start, manifestation.page_anchor_end
    if not start or not end:
        raise ValueError("page_anchored_blocks_v1 requires admitted page anchors")
    _refuse_path_shaped(start, "page_anchor_start")
    _refuse_path_shaped(end, "page_anchor_end")
    # CanonicalId permits any non-whitespace logical identifier.  The separator
    # is supplied here, never accepted from a caller-controlled label.
    if any(character.isspace() for character in start + end):
        raise ValueError("page anchors must satisfy the CanonicalId grammar")
    return f"{start}..{end}"


def segment(
    master: NormalisedMaster,
    rule: SegmentationRule,
    *,
    source: SourceRecord,
    manifestation: ManifestationRecord,
    tool_version: str,
) -> tuple[PassageDerivative, ...]:
    """Segment the normalised master by the frozen paragraph-block rules."""
    if not isinstance(master, NormalisedMaster):
        raise TypeError("master must be a NormalisedMaster")
    if rule not in ("paragraph_blocks_v1", "page_anchored_blocks_v1", "synthetic_witness_v1"):
        raise ValueError("unknown segmentation rule")
    _refuse_path_shaped(source.source_id, "source_id")
    _refuse_path_shaped(manifestation.manifestation_id, "manifestation_id")
    _require_tool_version(tool_version)
    language = declared_language(source)
    page = _admitted_page_range(manifestation) if rule == "page_anchored_blocks_v1" else None
    result: list[PassageDerivative] = []
    for ordinal, (start, end, line) in enumerate(_ranges(master.content), start=1):
        parameters = {
            "config_fingerprint": master.config_fingerprint,
            "rule": rule,
            "ordinal": ordinal,
            "source_id": source.source_id,
            "manifestation_id": manifestation.manifestation_id,
            "language_fingerprint": language.fingerprint,
            "page_range": page,
            "tool_version": tool_version,
        }
        key = derivation_key(
            [master.source_sha256, master.normalised_sha256], "segmentation", tool_version, parameters
        )
        passage_id = hashlib.sha256(
            json.dumps(
                {
                    "manifestation_id": manifestation.manifestation_id,
                    "normalised_digest": master.normalised_sha256,
                    "config_fingerprint": master.config_fingerprint,
                    "rule": rule,
                    "page_range": page,
                    "ordinal": ordinal,
                },
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")
        ).hexdigest()
        result.append(
            PassageDerivative.from_master(
                master,
                id=passage_id,
                source_id=source.source_id,
                manifestation_id=manifestation.manifestation_id,
                extraction_revision=master.config_fingerprint,
                start_byte=start,
                end_byte=end,
                human_anchor=HumanAnchor(page=page, section=f"¶{ordinal}", line=str(line)),
                language=language,
                text=master.content[start:end].decode("utf-8"),
                derivation_key=key,
            )
        )
    return tuple(result)
