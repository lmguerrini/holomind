"""Epistemic policy: reading modes, axes, and bridge-refusal rules."""

from .axes import AxisValue, RankingFeature, compare, is_canonical_record_type
from .bridges import (
    BridgeRefusal,
    cross_tradition_identity_without_academic,
    evidence_not_preservable,
    historical_without_evidence,
    research_support_only,
    similarity_only,
    visibility_boundary,
)
from .modes import DEFAULT_EPISTEMIC_MODE, ModeRefusal, ModeView, Synthesis, resolve_mode, view
from .synthesis import (
    RELATING_FAMILIES,
    HolisticSynthesis,
    SynthesisBridge,
    SynthesisConfiguration,
    SynthesisDifference,
    SynthesisLimit,
    SynthesisReading,
    compose_synthesis,
)

__all__ = [
    "DEFAULT_EPISTEMIC_MODE",
    "RELATING_FAMILIES",
    "AxisValue",
    "BridgeRefusal",
    "HolisticSynthesis",
    "ModeRefusal",
    "ModeView",
    "RankingFeature",
    "Synthesis",
    "SynthesisBridge",
    "SynthesisConfiguration",
    "SynthesisDifference",
    "SynthesisLimit",
    "SynthesisReading",
    "compare",
    "compose_synthesis",
    "cross_tradition_identity_without_academic",
    "evidence_not_preservable",
    "historical_without_evidence",
    "is_canonical_record_type",
    "research_support_only",
    "resolve_mode",
    "similarity_only",
    "view",
    "visibility_boundary",
]
