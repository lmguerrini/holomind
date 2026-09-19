"""Hybrid retrieval over admitted, byte-addressed corpus passages."""

from .embeddings import HashingBackend, OnnxSentenceTransformerBackend
from .facets import FacetBundle, compute_facet_bundle
from .ports import LexicalIndexPort, RetrievalFilters, SeedHit, VectorIndexPort

__all__ = (
    "FacetBundle",
    "HashingBackend",
    "LexicalIndexPort",
    "OnnxSentenceTransformerBackend",
    "RetrievalFilters",
    "SeedHit",
    "VectorIndexPort",
    "compute_facet_bundle",
)
