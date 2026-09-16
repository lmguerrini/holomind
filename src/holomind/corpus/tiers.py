"""Load the ratified corpus tiers through their checked JSON conversion."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..domain.vocabularies import RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST, SAFE_URL_OR_ID_PATTERN
from .registry import ManifestationRecord, SourceRecord

_TIER_KEYS = {
    "TIER_0_BOOTSTRAP_FIXTURES": "TIER_0",
    "TIER_1_PORTFOLIO_CORE": "TIER_1",
    "TIER_2_LENS_AND_GRAPH_COVERAGE": "TIER_2",
    "TIER_3_PRE_APPLICATION_IF_TIME": "TIER_3",
    "POST_APPLICATION_EXPANSION": "POST",
}
_RIGHTS = {
    "GREEN": ("PUBLIC_DOMAIN", "rights status GREEN"),
    "YELLOW": ("RIGHTS_REVIEW_REQUIRED", "rights status YELLOW"),
    "RED": ("PRIVATE_RESEARCH_ONLY", "rights status RED"),
    "CONDITIONAL": ("RIGHTS_REVIEW_REQUIRED", "rights status CONDITIONAL"),
    "RIGHTS_REVIEW_REQUIRED": ("RIGHTS_REVIEW_REQUIRED", "rights status RIGHTS_REVIEW_REQUIRED"),
    "SYNTHETIC": ("ORIGINAL", "rights status SYNTHETIC"),
}
_SAFE_URL_OR_ID = re.compile(SAFE_URL_OR_ID_PATTERN)


def _rights_for_status(rights_status: object, scope: str) -> tuple[str, str]:
    if not isinstance(rights_status, str) or rights_status not in _RIGHTS:
        raise ValueError(f"{scope} has an unknown rights status")
    return _RIGHTS[rights_status]


def _checked_json(path: Path) -> dict:
    converted = path.with_suffix(".json")
    checksum = path.parent / "CORPUS_FIXTURES.sha256"
    if not converted.is_file() or not checksum.is_file():
        raise ValueError("tiers conversion or checksum manifest is unavailable")
    expected = {
        relative: digest
        for line in checksum.read_text(encoding="utf-8").splitlines()
        if (parts := line.split(maxsplit=1)) and len(parts) == 2
        for digest, relative in [parts]
    }
    snapshots = {candidate.name: candidate.read_bytes() for candidate in (path, converted)}
    for candidate in (path, converted):
        relative = f"fixtures/corpus/{candidate.name}"
        if relative not in expected:
            raise ValueError("tiers checksum is unavailable")
        if hashlib.sha256(snapshots[candidate.name]).hexdigest() != expected[relative]:
            raise ValueError("tiers fixture digest does not match the checksum manifest")
    try:
        converted_bytes = snapshots[converted.name]
        loaded = json.loads(converted_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("tiers JSON conversion cannot be read") from error
    if not isinstance(loaded, dict):
        raise TypeError("tiers JSON conversion must be an object")
    return loaded


def _post_entry(entry: object, ordinal: int) -> str:
    if isinstance(entry, str):
        token = entry.split(maxsplit=1)[0].rstrip(";")
        return token
    if isinstance(entry, dict) and entry:
        source_id = next(iter(entry))
        return source_id
    return f"post.entry.{ordinal}"


def _manifestation(
    source_id: str, ordinal: int, item: dict, source_rights_status: str
) -> ManifestationRecord:
    manifestation_rights_status = item.get("rights_status")
    rights_class, rights_note = _rights_for_status(
        source_rights_status if manifestation_rights_status is None else manifestation_rights_status,
        "manifestation",
    )
    repository_id = item.get("repository_id")
    safe_repository_id = (
        repository_id
        if isinstance(repository_id, str) and _SAFE_URL_OR_ID.fullmatch(repository_id) is not None
        else f"{source_id}.repository.{ordinal}"
    )
    formats = tuple(item.get("formats", ()))
    rights_statement = item.get("rights_statement")
    rights_evidence = item.get("rights_evidence")
    return ManifestationRecord(
        manifestation_id=f"{source_id}.manifestation.{ordinal}",
        repository=item.get("repository", "unspecified"),
        repository_id=safe_repository_id,
        landing_page=f"{source_id}.landing.{ordinal}",
        preferred_formats=formats or ("unspecified",),
        availability="NOT_ACQUIRED",
        rights_statement=rights_statement,
        rights_evidence=rights_evidence,
        rights_class=rights_class,
        public_export_allowed=bool(rights_statement and rights_evidence)
        and rights_class in RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST,
        asset_class="source",
        note=rights_note,
    )


def load_tiers(path: Path) -> tuple[SourceRecord, ...]:
    """Load every listed tier entry while retaining its stated acquisition posture."""
    source = _checked_json(path)
    records: list[SourceRecord] = []
    for tier_key, tier in _TIER_KEYS.items():
        block = source.get(tier_key)
        if not isinstance(block, dict) or not isinstance(block.get("entries"), list):
            raise TypeError("tiers conversion has an invalid tier entry list")
        for ordinal, entry in enumerate(block["entries"]):
            if tier == "POST":
                source_id = _post_entry(entry, ordinal)
                records.append(
                    SourceRecord(source_id=source_id, tier=tier, status="BACKLOG", micro_audit=None)
                )
                continue
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                raise TypeError("tier entry has no source identifier")
            source_id = entry["id"]
            rights_status = entry.get("rights_status", "RIGHTS_REVIEW_REQUIRED")
            rights_class, rights_note = _rights_for_status(rights_status, "tier entry")
            status = "PRIVATE_RESEARCH" if rights_class == "PRIVATE_RESEARCH_ONLY" else "ACTIVE"
            if tier == "TIER_3":
                status = "BACKLOG"
            requirement = entry.get("requirement", "OPTIONAL")
            manifestations = tuple(
                _manifestation(source_id, index, item, rights_status)
                for index, item in enumerate(entry.get("manifestations", ()))
                if isinstance(item, dict)
            )
            records.append(
                SourceRecord(
                    source_id=source_id,
                    tier=tier,
                    status=status,
                    requirement=requirement,
                    micro_audit=entry.get("micro_audit"),
                    rights_note=rights_note,
                    artifacts_served=tuple(entry.get("artifacts_served", ())),
                    manifestations=manifestations,
                )
            )
    return tuple(records)
