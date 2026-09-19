"""Application-layer typed shells; these records deliberately perform no computation."""

from __future__ import annotations

from typing import Literal

from ._base import CanonicalRecord
from .identity import CanonicalId, Sha256
from .vocabularies import EpistemicMode, ProjectId

# The one meta-topology every plan orients toward: a bare one-member vocabulary, named so the
# reflection manifest can pin it the same way every other Literal-typed field is pinned.
GLOBAL_META_TOPOLOGY: tuple[str, ...] = ("indra_huayan",)
GlobalMetaTopology = Literal["indra_huayan"]


class LensExecutionPlan(CanonicalRecord):
    """A computation-free shell standing for the runtime's own plan (see
    ``holomind.mathesis.lens_runtime.LensExecutionPlan``): it carries no execution logic of its own."""

    id: CanonicalId
    lens_ids: tuple[CanonicalId, ...]
    input_ids: tuple[CanonicalId, ...]
    mode: EpistemicMode
    global_meta_topology: GlobalMetaTopology = "indra_huayan"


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
