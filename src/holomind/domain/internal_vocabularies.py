"""HoloMind-only closed vocabularies.

Participant roles can be genuinely undetermined while review is in progress, so
``UNKNOWN`` is explicit. Candidate disposition and manifestation format likewise
retain an explicit third answer; lifecycle and selection vocabularies do not.
"""

from typing import Literal

ENTITY_LAYER: tuple[str, ...] = ("documentary", "semantic", "epistemic", "derived", "application")
EntityLayer = Literal["documentary", "semantic", "epistemic", "derived", "application"]
PARTICIPANT_ROLE: tuple[str, ...] = (
    "subject",
    "object",
    "agent",
    "patient",
    "instrument",
    "position",
    "term",
    "source",
    "target",
    "whole",
    "part",
    "UNKNOWN",
)
ParticipantRole = Literal[
    "subject",
    "object",
    "agent",
    "patient",
    "instrument",
    "position",
    "term",
    "source",
    "target",
    "whole",
    "part",
    "UNKNOWN",
]
CANDIDATE_DISPOSITION: tuple[str, ...] = ("proposed", "accepted", "rejected", "deferred", "UNDETERMINED")
CandidateDisposition = Literal["proposed", "accepted", "rejected", "deferred", "UNDETERMINED"]
TRANSLATION_SEGMENT_STATUS: tuple[str, ...] = (
    "reviewed_bridge",
    "presentation",
    "machine_assisted_human_review_pending",
)
TranslationSegmentStatus = Literal["reviewed_bridge", "presentation", "machine_assisted_human_review_pending"]
TRANSFORM_KIND: tuple[str, ...] = (
    "acquisition",
    "normalisation",
    "segmentation",
    "translation",
    "extraction",
    "embedding",
    "projection",
    "snapshot",
    "specification",
)
TransformKind = Literal[
    "acquisition",
    "normalisation",
    "segmentation",
    "translation",
    "extraction",
    "embedding",
    "projection",
    "snapshot",
    "specification",
]
VISIBILITY: tuple[str, ...] = ("private", "public_allowed", "quarantine")
Visibility = Literal["private", "public_allowed", "quarantine"]
MANIFESTATION_FORMAT: tuple[str, ...] = (
    "text",
    "html",
    "pdf",
    "image",
    "iiif",
    "audio",
    "video",
    "other",
    "UNKNOWN",
)
ManifestationFormat = Literal["text", "html", "pdf", "image", "iiif", "audio", "video", "other", "UNKNOWN"]
CONFIGURATION_KIND: tuple[str, ...] = ("ternary_chamber", "binary_chamber", "ratio_set", "sequence")
ConfigurationKind = Literal["ternary_chamber", "binary_chamber", "ratio_set", "sequence"]
PROJECTION_KIND: tuple[str, ...] = ("graph_snapshot", "fts_index", "vector_index", "lens_state")
ProjectionKind = Literal["graph_snapshot", "fts_index", "vector_index", "lens_state"]
TOPOLOGY_KIND: tuple[str, ...] = (
    "RotatingWheel",
    "RelationalWheel",
    "HierarchicalTree",
    "StateTransitionMatrix",
    "GenerativeAlphabet",
    "HarmonicRatio",
    "SymbolicMemory",
    "CorrespondenceNetwork",
    "MusicalTable",
    "HolographicNetwork",
    "SymbolicCompression",
)
TopologyKind = Literal[
    "RotatingWheel",
    "RelationalWheel",
    "HierarchicalTree",
    "StateTransitionMatrix",
    "GenerativeAlphabet",
    "HarmonicRatio",
    "SymbolicMemory",
    "CorrespondenceNetwork",
    "MusicalTable",
    "HolographicNetwork",
    "SymbolicCompression",
]
# Single-member closed vocabularies for two structural discriminator fields: every semantic-layer
# record carries the fixed layer tag "semantic", and a translation segment can never itself carry
# constitutional authority.
SEMANTIC_ENTITY_LAYER: tuple[str, ...] = ("semantic",)
TRANSLATION_SEGMENT_CONSTITUTIONAL_AUTHORITY: tuple[bool, ...] = (False,)
