"""Stable identifiers and deterministic digest helpers for canonical records."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints

from .internal_vocabularies import TRANSFORM_KIND, TransformKind
from .vocabularies import (
    IDENTIFIER_PATTERN,
    ISO_DATE_OR_DATETIME_PATTERN,
    RFC3339_DATETIME_PATTERN,
    SAFE_URL_OR_ID_PATTERN,
    SEMVER_PATTERN,
    SHA256_PATTERN,
)


def _refuse_calendar_invalid_instant(value: str) -> str:
    """Refuse a date- or datetime-shaped value ``datetime.fromisoformat`` cannot parse as a real
    calendar instant (29 February in a non-leap year, a day beyond its month's end, and similar
    defects the pinned pattern alone cannot catch), with a domain message rather than a bare
    Python one. A BCE value (the leading ``-``) is left unchecked, since ``datetime.fromisoformat``
    cannot represent one at all; a year- or year-month-only value is left unchecked too, since it is
    too coarse-grained to carry a calendar defect and ``datetime.fromisoformat`` cannot parse that
    granularity either.
    """
    if value.startswith("-"):
        return value
    if "T" not in value and len(value) != 10:
        return value
    candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        datetime.fromisoformat(candidate)
    except ValueError as error:
        raise ValueError(f"{value!r} is not a calendar-valid date or datetime") from error
    return value


CanonicalId = Annotated[str, StringConstraints(pattern=IDENTIFIER_PATTERN)]
Rfc3339 = Annotated[
    str, StringConstraints(pattern=RFC3339_DATETIME_PATTERN), AfterValidator(_refuse_calendar_invalid_instant)
]
Sha256 = Annotated[str, StringConstraints(pattern=SHA256_PATTERN)]
SafeUrlOrId = Annotated[str, StringConstraints(pattern=SAFE_URL_OR_ID_PATTERN)]
IsoDateOrDatetime = Annotated[
    str,
    StringConstraints(pattern=ISO_DATE_OR_DATETIME_PATTERN),
    AfterValidator(_refuse_calendar_invalid_instant),
]
Semver = Annotated[str, StringConstraints(pattern=SEMVER_PATTERN)]

# The largest (and, negated, the smallest) integer the pinned numeric profile admits as exact: beyond
# this, a JSON number can no longer be trusted to round-trip as the same integer in every consumer.
SAFE_INTEGER_MAX = 2**53 - 1
NonNegativeSafeInt = Annotated[int, Field(ge=0, le=SAFE_INTEGER_MAX)]


def mint_id() -> str:
    """Mint an RFC 9562 UUID version 7 without deriving identity from content."""
    timestamp = time.time_ns() // 1_000_000
    random_a = secrets.randbits(12)
    random_b = secrets.randbits(62)
    value = (timestamp << 80) | (0x7 << 76) | (random_a << 64) | (0b10 << 62) | random_b
    hexadecimal = f"{value:032x}"
    return (
        f"{hexadecimal[:8]}-{hexadecimal[8:12]}-{hexadecimal[12:16]}-{hexadecimal[16:20]}-{hexadecimal[20:]}"
    )


def _as_aware_datetime(value: str) -> datetime:
    """Parse an RFC 3339-ish instant, normalising a trailing ``Z`` to the equivalent UTC offset."""
    return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)


def iso_date_or_datetime_is_ordered(valid_from: str | None, valid_to: str | None) -> bool:
    """True unless both bounds are present, comparably shaped, and ``valid_to`` precedes ``valid_from``.

    A missing bound, a BCE value (the leading ``-``), or a pair of differently shaped values (one a
    year or date, the other a datetime) is left uncompared rather than misjudged. Two year- or
    date-shaped values of equal length are compared as plain strings, which sorts correctly for a
    fixed-width ISO prefix. Two datetime-shaped values are parsed with ``datetime.fromisoformat`` (a
    trailing ``Z`` normalised to ``+00:00``; the pinned pattern makes both tz-aware) and compared as
    real instants, since two values at different UTC offsets do not generally sort correctly as strings.
    """
    if valid_from is None or valid_to is None:
        return True
    if valid_from.startswith("-") or valid_to.startswith("-"):
        return True
    from_is_datetime = "T" in valid_from
    to_is_datetime = "T" in valid_to
    if from_is_datetime != to_is_datetime:
        return True
    if from_is_datetime:
        return _as_aware_datetime(valid_to) >= _as_aware_datetime(valid_from)
    if len(valid_from) != len(valid_to):
        return True
    return valid_to >= valid_from


def _canonical_digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def content_hash(payload: Mapping) -> str:
    """Hash canonical payload content; this never supplies a record identity."""
    return _canonical_digest(payload)


def derivation_key(
    inputs: Sequence[str],
    transform_kind: TransformKind,
    transform_version: str,
    parameters: Mapping[str, object],
    model_fingerprint: str | None = None,
    prompt_fingerprint: str | None = None,
    seed: int | None = None,
) -> str:
    """Hash every reproducibility input in a stable, whitespace-independent representation."""
    if isinstance(inputs, (str, bytes)):
        raise TypeError("inputs must be a sequence of strings, not a bare str or bytes")
    if transform_kind not in TRANSFORM_KIND:
        raise ValueError(f"transform_kind must be one of {TRANSFORM_KIND}")
    return _canonical_digest(
        {
            "inputs": list(inputs),
            "transform_kind": transform_kind,
            "transform_version": transform_version,
            "parameters": parameters,
            "model_fingerprint": model_fingerprint,
            "prompt_fingerprint": prompt_fingerprint,
            "seed": seed,
        }
    )
