"""Quote-lint: verify a citation's cited bytes against the manifestation it claims to quote.

The manifestation is addressed by the citation's own ``content_digest`` under the ``manifestation`` blob
class (``holomind://manifestation/<content_digest>``), the same content-addressed convention
``FilesystemBlobReader`` resolves; a citation never carries a separate storage locator of its own.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from ..domain.documentary import Citation
from ._base import ProvenanceValue
from .blob import BlobOffline, BlobReader

QuoteLintStatus = Literal["GREEN", "RED", "SOURCE_BLOB_OFFLINE"]

_WHITESPACE = re.compile(r"\s+")


def _normalise(text: str) -> str:
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", text)).strip()


def _manifestation_uri(citation: Citation) -> str:
    return f"holomind://manifestation/{citation.content_digest}"


class QuoteLintResult(ProvenanceValue):
    status: QuoteLintStatus
    detail: str


def quote_lint(citation: Citation, reader: BlobReader) -> QuoteLintResult:
    """GREEN when the manifestation's stored digest matches ``content_digest`` and the normalised bytes
    at ``[start_byte, end_byte)`` match ``quoted_text``; RED on either mismatch, with the specific fault
    in ``detail``; SOURCE_BLOB_OFFLINE when the manifestation cannot be reached at all."""
    storage_uri = _manifestation_uri(citation)
    try:
        actual_digest = reader.digest(storage_uri)
    except BlobOffline as error:
        return QuoteLintResult(status="SOURCE_BLOB_OFFLINE", detail=str(error))
    if actual_digest != citation.content_digest:
        return QuoteLintResult(
            status="RED",
            detail=f"stored digest {actual_digest} does not match content_digest {citation.content_digest}",
        )
    try:
        raw = reader.read(storage_uri, citation.start_byte, citation.end_byte)
    except BlobOffline as error:
        return QuoteLintResult(status="SOURCE_BLOB_OFFLINE", detail=str(error))
    expected_length = citation.end_byte - citation.start_byte
    if len(raw) < expected_length:
        return QuoteLintResult(
            status="RED",
            detail=f"only {len(raw)} byte(s) were read for a range of {expected_length}",
        )
    try:
        actual_text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return QuoteLintResult(status="RED", detail="the cited bytes are not valid utf-8 text")
    if _normalise(actual_text) != _normalise(citation.quoted_text):
        return QuoteLintResult(status="RED", detail="the cited bytes do not match quoted_text")
    return QuoteLintResult(status="GREEN", detail="digest and quoted text match the cited bytes")
