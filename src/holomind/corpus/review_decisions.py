"""Governed registry of recorded human review decisions.

A ``review_decision_reference`` names one entry of the tracked fixture, never a
free-standing frozenset in code: every founder decision that resolves a
manifestation's rights review becomes nameable here, without touching the
validators that consult it. The fixture is read once per process and cached.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..domain.identity import CanonicalId, Rfc3339, Sha256

_REGISTRY_PATH = Path(__file__).resolve().parents[3] / "fixtures" / "registry" / "review_decisions.json"

ReviewDecisionKind = Literal["manifestation_ratification", "rights_review"]
ReviewDecisionPermit = Literal["ingestion", "private_local_copy", "distillation", "spec_records"]


class ReviewDecisionScope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

    source_ids: tuple[CanonicalId, ...] = Field(min_length=1)
    manifestation_ids: tuple[CanonicalId, ...] | None = None
    repository: tuple[str, str] | None = None
    sha256: tuple[Sha256, ...] | None = None
    page_anchors: tuple[str, str] | None = None
    rights_classes: tuple[str, ...] | None = None


class ReviewDecisionEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

    id: CanonicalId
    kind: ReviewDecisionKind
    authority: str = Field(min_length=1)
    scope: ReviewDecisionScope
    permits: tuple[ReviewDecisionPermit, ...] = Field(min_length=1)
    restrictions: tuple[str, ...] = ()
    recorded_at: Rfc3339

    def covers_manifestation(
        self,
        *,
        manifestation_id: str,
        page_anchor_start: str | None,
        page_anchor_end: str | None,
        rights_class: str | None,
    ) -> bool:
        """Check the fields a bare ``ManifestationRecord`` can see, source id aside."""
        scope = self.scope
        if scope.manifestation_ids is not None and manifestation_id not in scope.manifestation_ids:
            return False
        if scope.page_anchors is not None and (page_anchor_start, page_anchor_end) != scope.page_anchors:
            return False
        return scope.rights_classes is None or rights_class in scope.rights_classes

    def covers_source(
        self,
        *,
        source_id: str,
        repository: str | None,
        repository_id: str | None,
        sha256: str | None,
    ) -> bool:
        """Check the fields only available once a manifestation has a source identity."""
        scope = self.scope
        if source_id not in scope.source_ids:
            return False
        if scope.repository is not None and (repository, repository_id) != scope.repository:
            return False
        return scope.sha256 is None or sha256 in scope.sha256

    def covers_acquired_record(
        self,
        *,
        source_id: str,
        manifestation_id: str,
        sha256: str | None,
        page_anchor_start: str | None,
        page_anchor_end: str | None,
        rights_class: str | None,
    ) -> bool:
        """Check the identity fields the distiller runtime carries on an acquired record.

        The runtime never carries a manifestation's repository: that binding is
        enforced once, at corpus admission, before a record ever reaches it.
        """
        scope = self.scope
        if source_id not in scope.source_ids:
            return False
        if scope.manifestation_ids is not None and manifestation_id not in scope.manifestation_ids:
            return False
        if scope.sha256 is not None and sha256 not in scope.sha256:
            return False
        if scope.page_anchors is not None and (page_anchor_start, page_anchor_end) != scope.page_anchors:
            return False
        return scope.rights_classes is None or rights_class in scope.rights_classes


def _build_registry(raw: object) -> tuple[ReviewDecisionEntry, ...]:
    if not isinstance(raw, list):
        raise TypeError("review decision registry must be a JSON array")
    entries: list[ReviewDecisionEntry] = []
    seen: set[str] = set()
    for item in raw:
        try:
            entry = ReviewDecisionEntry.model_validate(item, strict=False)
        except ValidationError as error:
            raise ValueError(f"review decision registry entry is malformed: {error}") from error
        if entry.id in seen:
            raise ValueError(f"review decision registry has a duplicate id: {entry.id}")
        seen.add(entry.id)
        entries.append(entry)
    return tuple(entries)


@lru_cache(maxsize=1)
def _load_registry() -> tuple[ReviewDecisionEntry, ...]:
    try:
        raw = json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("review decision registry cannot be read") from error
    return _build_registry(raw)


def review_decisions() -> Mapping[str, ReviewDecisionEntry]:
    """Return the governed registry keyed by decision id, loaded once and cached."""
    return {entry.id: entry for entry in _load_registry()}


def review_decision(decision_id: str) -> ReviewDecisionEntry:
    """Look up one recorded human decision, refusing any reference the registry does not carry."""
    entry = review_decisions().get(decision_id)
    if entry is None:
        raise ValueError("review_decision_reference is not a recorded human decision")
    return entry
