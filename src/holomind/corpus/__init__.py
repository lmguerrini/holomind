"""Corpus admission, deterministic normalisation, segmentation, and derivatives."""

from .derivatives import (
    CorpusDerivatives,
    MasterBlobReader,
    PersistedCorpusDerivatives,
    derive_corpus,
    passage_citation,
    persist_corpus_derivatives,
)
from .figures import FigureDerivative, figures
from .normalise import NormalisationConfig, NormalisedMaster, normalise_master
from .segment import LanguageRecord, PassageDerivative, SegmentationRule, declared_language, segment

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
    "figures",
    "normalise_master",
    "passage_citation",
    "persist_corpus_derivatives",
    "segment",
)
