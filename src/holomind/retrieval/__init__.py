"""Hybrid retrieval over admitted, byte-addressed corpus passages."""

from .contexts import NodeContexts, resolve_contexts
from .embeddings import HashingBackend, OnnxSentenceTransformerBackend
from .facets import FacetBundle, compute_facet_bundle, expand_bundle
from .paths import Path, PathRefused, build_path, derive_path
from .ports import LexicalIndexPort, RetrievalFilters, SeedHit, VectorIndexPort

__all__ = (
    "FacetBundle",
    "HashingBackend",
    "LexicalIndexPort",
    "NodeContexts",
    "OnnxSentenceTransformerBackend",
    "Path",
    "PathRefused",
    "RetrievalFilters",
    "SeedHit",
    "VectorIndexPort",
    "build_path",
    "compute_facet_bundle",
    "derive_path",
    "expand_bundle",
    "resolve_contexts",
)
