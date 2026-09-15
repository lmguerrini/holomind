"""Derived-layer records retain reproducibility metadata without storage behavior."""

from __future__ import annotations

from ._base import CanonicalRecord
from .identity import CanonicalId, NonNegativeSafeInt, Rfc3339, Semver, Sha256
from .internal_vocabularies import ProjectionKind, TransformKind


class EmbeddingRecord(CanonicalRecord):
    id: CanonicalId
    subject_id: CanonicalId
    model_fingerprint: str
    dimension: NonNegativeSafeInt
    derivation_key: Sha256


class CommunitySummary(CanonicalRecord):
    id: CanonicalId
    member_ids: tuple[CanonicalId, ...]
    summary: str
    derivation_key: Sha256


class HierarchicalSummary(CanonicalRecord):
    id: CanonicalId
    parent_id: CanonicalId | None = None
    child_ids: tuple[CanonicalId, ...] = ()
    summary: str
    derivation_key: Sha256


class TopicCandidate(CanonicalRecord):
    id: CanonicalId
    label: str
    member_ids: tuple[CanonicalId, ...]
    derivation_key: Sha256


class DerivedArtifact(CanonicalRecord):
    id: CanonicalId
    parent_digests: tuple[Sha256, ...]
    transform_kind: TransformKind
    transform_version: Semver
    derivation_key: Sha256
    artifact_content_hash: Sha256


class CorpusRevision(CanonicalRecord):
    id: CanonicalId
    parent_revision_id: CanonicalId | None = None
    content_digest: Sha256
    recorded_at: Rfc3339


class DistillationRun(CanonicalRecord):
    id: CanonicalId
    model_fingerprint: str | None = None
    prompt_fingerprint: str | None = None
    derivation_key: Sha256
    recorded_at: Rfc3339


class ProjectionEvent(CanonicalRecord):
    id: CanonicalId
    source_id: CanonicalId
    projection_kind: ProjectionKind
    derivation_key: Sha256
    recorded_at: Rfc3339
