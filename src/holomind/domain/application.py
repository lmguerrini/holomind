"""Application-layer typed shells; these records deliberately perform no computation."""

from __future__ import annotations

from ._base import CanonicalRecord
from .identity import CanonicalId, Sha256
from .vocabularies import ProjectId


class LensExecutionPlan(CanonicalRecord):
    id: CanonicalId
    lens_id: CanonicalId
    input_ids: tuple[CanonicalId, ...]


class HolographicPath(CanonicalRecord):
    id: CanonicalId
    node_ids: tuple[CanonicalId, ...]


class NodeFacetBundle(CanonicalRecord):
    id: CanonicalId
    node_id: CanonicalId
    facet_ids: tuple[CanonicalId, ...]


class LearningPath(CanonicalRecord):
    id: CanonicalId
    step_ids: tuple[CanonicalId, ...]


class CreativeMapping(CanonicalRecord):
    id: CanonicalId
    source_id: CanonicalId
    target_id: CanonicalId


class ArtifactSpecification(CanonicalRecord):
    spec_id: CanonicalId
    project_id: ProjectId
    document_digest: Sha256
    derivation_key: Sha256


class GraphSnapshot(CanonicalRecord):
    id: CanonicalId
    document_digest: Sha256
    derivation_key: Sha256
