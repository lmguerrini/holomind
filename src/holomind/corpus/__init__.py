"""Corpus boundaries for admitted source bytes and their reproducible derivatives.

The package exposes immutable registry-facing records, normalisation and
derivative assembly APIs.  Segmentation and figure extraction remain available
from their own modules so package attributes never shadow those submodules.
"""

from .derivatives import (
    CorpusDerivatives,
    MasterBlobReader,
    PersistedCorpusDerivatives,
    derive_corpus,
    passage_citation,
    persist_corpus_derivatives,
    read_back,
    verify_passage_bytes,
)
from .figures import FigureDerivative
from .normalise import NormalisationConfig, NormalisedMaster, normalise_master
from .segment import LanguageRecord, PassageDerivative, SegmentationRule, declared_language

__all__ = (
    "CorpusDerivatives",
    "FigureDerivative",
    "LanguageRecord",
    "MasterBlobReader",
    "NormalisationConfig",
    "NormalisedMaster",
    "PassageDerivative",
    "PersistedCorpusDerivatives",
    "SegmentationRule",
    "declared_language",
    "derive_corpus",
    "normalise_master",
    "passage_citation",
    "persist_corpus_derivatives",
    "read_back",
    "verify_passage_bytes",
)
