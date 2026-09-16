"""Pure comparison of interim source manifests with registry records."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import ConfigDict, TypeAdapter, ValidationError

from ..domain.identity import CanonicalId, SafeUrlOrId, Sha256
from .registry import SourceRecord

_VALIDATION_CONFIG = ConfigDict(regex_engine="python-re")
_CANONICAL_ID = TypeAdapter(CanonicalId, config=_VALIDATION_CONFIG)
_SAFE_URL_OR_ID = TypeAdapter(SafeUrlOrId, config=_VALIDATION_CONFIG)
_SHA256 = TypeAdapter(Sha256, config=_VALIDATION_CONFIG)


@dataclass(frozen=True)
class TransitionProposal:
    source_id: str
    digest: str | None
    proposed_authority: str
    matched_holomind_record: dict[str, str] | None = None
    disagreements: dict[str, tuple[object, object]] | None = None


@dataclass(frozen=True)
class MatchReport:
    matched: tuple[TransitionProposal, ...]
    unmatched: tuple[TransitionProposal, ...]
    conflicting: tuple[TransitionProposal, ...]


def _refuse_unsafe_proposal_value(value: object) -> None:
    if isinstance(value, str):
        if (
            chr(47) in value
            or chr(92) in value
            or value.startswith(chr(126))
            or (len(value) >= 2 and value[0].isalpha() and value[1] == ":")
            or value.lower().startswith("file:")
        ):
            raise ValueError("transition proposal contains a path-shaped value")
        return
    if value is None or isinstance(value, bool | int | float):
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            if not isinstance(key, str):
                raise TypeError("transition proposal contains a non-string field name")
            _refuse_unsafe_proposal_value(key)
            _refuse_unsafe_proposal_value(nested)
        return
    if isinstance(value, tuple | list):
        for nested in value:
            _refuse_unsafe_proposal_value(nested)
        return
    raise ValueError("transition proposal contains an unsupported value")


def _validate_report_values(report: MatchReport) -> None:
    for entries in (report.matched, report.unmatched, report.conflicting):
        for entry in entries:
            _validated_source_id(entry.source_id)
            if entry.digest is not None:
                try:
                    _SHA256.validate_python(entry.digest)
                except ValidationError as error:
                    raise ValueError("transition proposal digest is not a sha256") from error
            if entry.proposed_authority not in {"HOLOMIND", "PORTFOLIO_INTERIM"}:
                raise ValueError("transition proposal has an unknown authority")
            _refuse_unsafe_proposal_value(asdict(entry))


def _validate_interim_manifest(interim: dict) -> None:
    import holo_contracts

    errors = holo_contracts.validate(interim, "source_manifest_v1")
    if errors:
        raise ValueError(f"interim manifest fails source_manifest_v1 validation: {errors}")


def _validated_source_id(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("interim record source_id must be a string")  # noqa: TRY004
    try:
        return _SAFE_URL_OR_ID.validate_python(_CANONICAL_ID.validate_python(value))
    except ValidationError as error:
        raise ValueError("interim record source_id is not a safe canonical identifier") from error


def _interim_digest(item: Mapping[str, object]) -> str | None:
    locator = item.get("locator")
    if not isinstance(locator, Mapping):
        raise ValueError("interim record locator must be an object")  # noqa: TRY004
    digest = locator.get("content_digest")
    if digest is None:
        return None
    if not isinstance(digest, str):
        raise ValueError("interim record digest must be a string")  # noqa: TRY004
    try:
        return _SHA256.validate_python(digest)
    except ValidationError as error:
        raise ValueError("interim record digest is not a sha256") from error


def match_interim_manifest(interim: dict, registry: Sequence[SourceRecord]) -> MatchReport:
    """Classify interim records by identity, digest, and rights class without altering either side."""
    _validate_interim_manifest(interim)
    by_id = {record.source_id: record for record in registry}
    matched: list[TransitionProposal] = []
    unmatched: list[TransitionProposal] = []
    conflicting: list[TransitionProposal] = []
    sources = interim.get("sources")
    if not isinstance(sources, list):
        raise TypeError("interim manifest sources must be an array")
    for item in sources:
        if not isinstance(item, Mapping):
            raise ValueError("interim manifest entry must be an object")  # noqa: TRY004
        if item.get("authority_of_record") != "PORTFOLIO_INTERIM":
            raise ValueError("interim record authority_of_record is not PORTFOLIO_INTERIM")
        source_id = _validated_source_id(item.get("source_id"))
        digest = _interim_digest(item)
        record = by_id.get(source_id)
        if record is None:
            unmatched.append(TransitionProposal(source_id, digest, "PORTFOLIO_INTERIM"))
            continue
        manifestation = next(
            (m for m in record.manifestations if digest is not None and m.sha256 == digest), None
        )
        if manifestation is None:
            registry_manifestation = record.manifestations[0] if record.manifestations else None
            registry_digest = registry_manifestation.sha256 if registry_manifestation else None
            disagreements: dict[str, tuple[object, object]] = {"digest": (digest, registry_digest)}
            if (
                registry_manifestation is not None
                and item.get("rights_class") != registry_manifestation.rights_class
            ):
                disagreements["rights_class"] = (
                    item.get("rights_class"),
                    registry_manifestation.rights_class,
                )
            conflicting.append(
                TransitionProposal(
                    source_id,
                    digest,
                    "PORTFOLIO_INTERIM",
                    disagreements=disagreements,
                )
            )
            continue
        interim_rights = item.get("rights_class")
        if interim_rights != manifestation.rights_class:
            conflicting.append(
                TransitionProposal(
                    source_id,
                    digest,
                    "PORTFOLIO_INTERIM",
                    disagreements={"rights_class": (interim_rights, manifestation.rights_class)},
                )
            )
            continue
        matched.append(
            TransitionProposal(
                source_id,
                digest,
                "HOLOMIND",
                matched_holomind_record={
                    "source_id": record.source_id,
                    "manifestation_id": manifestation.manifestation_id,
                },
            )
        )
    report = MatchReport(tuple(matched), tuple(unmatched), tuple(conflicting))
    _validate_report_values(report)
    return report


def write_proposal(report: MatchReport, path: Path) -> None:
    """Write a public-safe, deterministic transition proposal."""
    _validate_report_values(report)
    document = {
        key: [asdict(entry) for entry in getattr(report, key)]
        for key in ("matched", "unmatched", "conflicting")
    }
    path.write_text(
        json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
