"""Hybrid retrieval over admitted, byte-addressed corpus passages."""

from .embeddings import HashingBackend, OnnxSentenceTransformerBackend
from .facets import FacetBundle, compute_facet_bundle
from .paths import Path, PathRefused, build_path
from .ports import LexicalIndexPort, RetrievalFilters, SeedHit, VectorIndexPort

__all__ = (
    "FacetBundle",
    "HashingBackend",
    "LexicalIndexPort",
    "OnnxSentenceTransformerBackend",
    "Path",
    "PathRefused",
    "RetrievalFilters",
    "SeedHit",
    "VectorIndexPort",
    "build_path",
    "compute_facet_bundle",
)
