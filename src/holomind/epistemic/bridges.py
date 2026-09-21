"""Pure refusal predicates for proposed bridges between canonical assertions."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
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
    """Refuse a bridge whose only stated support is vector or semantic similarity. The clause reads a
    link's own ``basis``/``kind``/``similarity_only`` fields, which a canonical ``Assertion`` does not
    carry, so for an approved assertion it is a defence-in-depth guard that cannot fire and the
    historical and evidential refusals (B2, B4) are what do the work."""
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


def _tradition_of(entity_id: str) -> str | None:
    """The tradition segment of a registry-shaped entity id (``hm.primitive.pythagorean.ratios.octave``
    -> ``"pythagorean"``), or ``None`` for an id this shape does not resolve (never guessed at)."""
    parts = entity_id.split(".")
    if len(parts) >= 4 and parts[0] == "hm" and parts[1] in ("primitive", "operator"):
        return parts[2]
    return None


def traditions_of(entity_ids: Iterable[str]) -> frozenset[str]:
    """Every registry-id-shaped tradition named among ``entity_ids``; an id this shape does not resolve
    names no tradition and is silently absent from the result, never guessed at."""
    return frozenset(
        tradition for tradition in (_tradition_of(entity_id) for entity_id in entity_ids) if tradition is not None
    )


def grounds_correspondence(
    assertion: Assertion,
    traditions: frozenset[str],
    *,
    admitted_ids: frozenset[str],
    contexts_of: Callable[[Iterable[str]], frozenset[str]] = traditions_of,
) -> bool:
    """``assertion`` grounds a merge across ``traditions`` only when ``traditions`` itself names at least
    two traditions (a singleton or empty set is never a cross-tradition merge to ground), ``assertion``
    is itself an approved Correspondence -- ``predicate.relation_family == "corresponds_to"`` -- that the
    caller's mode admitted as evidence (``assertion.id in admitted_ids``; keyword-only and required, so a
    caller that bypasses the view can never pass this check by omission), refused by none of B1
    (``similarity_only``), B2 (``historical_without_evidence``), B4 (``evidence_not_preservable``) or B5
    (``research_support_only``), refused by B6 (``cross_tradition_identity_without_academic``) only when
    its own operator is identity-like, and whose own participants span at least two traditions and reach
    every named one. Any other relation family (an ``opposes`` assertion, most concretely) grounds
    nothing, however approved or admitted it otherwise is.

    ``contexts_of`` classifies a participant id into the context(s) it names for the span check;
    keyword-only, defaulting to ``traditions_of`` so this predicate's own default reading (registry-shaped
    ids only) is unchanged for every existing caller (``mathesis.lens_runtime`` among them). A caller may
    inject a wider resolver -- ``retrieval.facets`` does, so a ``Work`` or ``Tradition``-shaped id can name
    its own context too, never only a registry family.

    ``grounding_mode == "academic"`` is no longer required here: a noetic bridge (``mystical_perennial``,
    ``symbolic_analogical``) grounds exactly as a historical one does, once the caller's mode has admitted
    it. ACADEMIC_HISTORICAL's own requirement -- that only historically grounded material stands as its
    evidence -- is enforced by that mode's own view (M1) before an assertion ever reaches
    ``admitted_ids``, never by this predicate. B3 (``visibility_boundary``) is not applied here either:
    it holds between the bridge and each assertion it licenses, which only the caller can see."""
    if len(traditions) < 2:
        return False
    if assertion.status != "approved":
        return False
    if assertion.id not in admitted_ids:
        return False
    if assertion.predicate.relation_family != "corresponds_to":
        return False
    for refuses in (similarity_only, historical_without_evidence, evidence_not_preservable, research_support_only):
        if refuses(assertion) is not None:
            return False
    if cross_tradition_identity_without_academic(assertion) is not None:
        return False
    entity_traditions = contexts_of(participant.entity_id for participant in assertion.participants)
    if len(entity_traditions) < 2:
        return False
    return traditions <= entity_traditions
