"""Pure refusal predicates for proposed bridges between canonical assertions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..distiller.policy_validator import IDENTITY_OPERATORS, _normalise_operator
from ..domain.epistemic import Assertion


class BridgeRefusal(BaseModel):
    """A fixed bridge-policy reason; a refusal never changes either assertion."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    rule: Literal["B1", "B2", "B3", "B4", "B5", "B6"]
    message: str


def _refusal(rule: Literal["B1", "B2", "B3", "B4", "B5", "B6"], message: str) -> BridgeRefusal:
    return BridgeRefusal(rule=rule, message=message)


def _field(value: object, name: str, default: object = None) -> object:
    return value.get(name, default) if isinstance(value, Mapping) else getattr(value, name, default)


def _preservable_support(support: object) -> bool:
    """Preservable support is a non-empty tuple or list of non-empty strings -- citation or evidence ids
    that could actually be looked up again. Anything else (``True``, ``1``, a mapping, an empty list) is
    not evidence at all and must not stand in for it."""
    return isinstance(support, (tuple, list)) and len(support) > 0 and all(
        isinstance(item, str) and item != "" for item in support
    )


def similarity_only(link: object) -> BridgeRefusal | None:
    """Refuse a bridge whose only stated support is vector or semantic similarity."""
    basis = str(_field(link, "basis", _field(link, "kind", ""))).casefold().replace("-", "_")
    explicit = _field(link, "similarity_only", False) is True
    similarity = "similar" in basis or "vector" in basis or "embedding" in basis
    support = _field(link, "evidence", _field(link, "evidence_ids", _field(link, "citations", ())))
    if explicit or (similarity and not _preservable_support(support)):
        return _refusal("B1", "similarity alone is not a preservable bridge basis")
    return None


def historical_without_evidence(assertion: Assertion) -> BridgeRefusal | None:
    """Refuse historical bridging without a primary-text or academic evidentiary basis."""
    if assertion.claim_type == "historical" and (
        not assertion.evidence or assertion.grounding_mode not in {"primary_text", "academic"}
    ):
        return _refusal("B2", "historical bridge claims require primary-text or academic evidence")
    return None


def visibility_boundary(a: Assertion, b: Assertion) -> BridgeRefusal | None:
    """Refuse a bridge when its endpoints cross canonical visibility classes."""
    if a.visibility != b.visibility:
        return _refusal("B3", "a bridge may not cross a visibility boundary")
    return None


def evidence_not_preservable(assertion: Assertion) -> BridgeRefusal | None:
    """Refuse a bridge when no locator-backed evidence remains to preserve."""
    if not assertion.evidence:
        return _refusal("B4", "bridge evidence is not preservable without a citation")
    return None


def research_support_only(assertion: Assertion) -> BridgeRefusal | None:
    """Refuse research-only material as constitutional bridge authority."""
    if assertion.rights_class == "PRIVATE_RESEARCH_ONLY":
        return _refusal("B5", "research-support-only material cannot supply constitutional authority")
    return None


def cross_tradition_identity_without_academic(assertion: Assertion) -> BridgeRefusal | None:
    """Refuse potentially cross-tradition identity operators unless academic grounding is present."""
    operator = _normalise_operator(assertion.predicate.normalized_operator)
    identity = operator in IDENTITY_OPERATORS or any(
        token in operator for token in ("identity", "identical", "same_as")
    )
    entities = {participant.entity_id for participant in assertion.participants}
    if identity and len(entities) > 1 and assertion.grounding_mode != "academic":
        return _refusal("B6", "cross-tradition identity claims require academic grounding")
    return None
