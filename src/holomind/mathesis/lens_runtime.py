"""The lens runtime: a registered, versioned interpretive policy over the same canonical state, never a
second store and never an author of assertions.

``LensPlanner`` reads a seed (a heterogeneous sequence of admitted ``Assertion`` rows and/or bare concept
ids) and the mathesis registries, narrows any seed assertion to what the chosen mode's own
``view`` admits as evidence (a bare concept id is never subject to this narrowing; the excluded ones are
recorded on the plan as ``excluded_seed_ids``, with why), activates every registered lens whose primitive
or operator sets the admitted seed touches -- or that an explicit ``user_override`` names -- and emits a
deterministic ``LensExecutionPlan`` carrying one ``LensActivation`` per active lens. ``ExecutionEngine``
first refuses the whole plan, before running anything, on any L1/L2 finding (``PolicyValidator.validate_plan``);
it then narrows the assertions it was handed the same way, refusing a duplicate id among them outright, and
runs each active lens as a pure function of ``(plan, admitted assertions, registries)``, returning one
``LensProjection`` per lens, positionally aligned with ``plan.active_lenses`` (an entry the engine could
not produce -- an unregistered lens, a version mismatch, or no registered project function -- is ``None``
at that position, never omitted). ``PolicyValidator`` refuses a plan or its projections against five rules
(L1-L5): no activation reason; an unregistered or version-mismatched lens; a canonical record standing in
for a projection; a projection whose carried axis copy or axis-named ranking feature diverges from an
assertion's own live axes, is incomplete, or names an id absent from the inputs; and a merged
cross-tradition identity claim lacking an approved, academically grounded Correspondence assertion
(``predicate.relation_family == "corresponds_to"``) among its provenance or its own ``correspondence_provenance``
-- or the same Correspondence duplicated into more than one projection's ordinary provenance instead of
that field. None of the two classes raises on a merely-invalid policy state; every refusal is a returned,
typed value.

The engine holds no database handle anywhere in this module: it reads registries and an in-memory
sequence of assertions and returns values, nothing more. A ``LensExecutionPlan`` here is a runtime model,
distinct from the computation-free domain shell of the same name in ``holomind.domain.application``
(left untouched); a ``LensProjection`` is derived, regenerable, and never a ``CanonicalRecord``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from types import MappingProxyType
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from ..domain._base import CanonicalRecord
from ..domain.epistemic import Assertion, EpistemicAxes
from ..domain.identity import CanonicalId, Sha256, content_hash
from ..domain.vocabularies import EPISTEMIC_MODE, EpistemicMode, GraphRelationFamily
from ..epistemic.axes import RankingFeature
from ..epistemic.bridges import (
    IDENTITY_OPERATORS,
    _normalise_operator,
    cross_tradition_identity_without_academic,
)
from ..epistemic.modes import view
from .interfaces import LensRecord, ParameterName, ParameterValue, VersionInt
from .registry import Registries
from .topologies import TOPOLOGY_CLASSES
from .vocabularies import TopologyKind

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

# The refusal rules a plan or its projections are checked against; see the module docstring.
LensRefusalRule = Literal["L1", "L2", "L3", "L4", "L5"]


class LensActivation(BaseModel):
    """One active lens named by a plan, and why. ``activation_reason`` is deliberately untyped beyond
    ``str`` (never ``min_length``-constrained): an activation with no stated reason must be
    constructible, so ``PolicyValidator`` can refuse it as L1 rather than a type ever forbidding it."""

    model_config = _MODEL_CONFIG

    lens_id: CanonicalId
    version: VersionInt
    activation_reason: str


class ExcludedSeedItem(BaseModel):
    """One seed assertion the planner examined but did not admit as evidence under the plan's own
    mode, and why -- a bare seed concept id is never subject to this exclusion, only an ``Assertion``."""

    model_config = _MODEL_CONFIG

    assertion_id: CanonicalId
    reason: str


class LensExecutionPlan(BaseModel):
    """The runtime execution plan: distinct from ``holomind.domain.application.LensExecutionPlan``,
    which is a canonical, computation-free shell left untouched. ``derivation_key`` is a sha256 over the
    canonical JSON of ``(seed, active lens ids and versions, corpus_revision_digest, registries_digest,
    mode, override)``. ``corpus_revision_digest`` covers the admitted seed assertions actually
    considered while planning (their ids, statements, predicates, participants, axes, status and
    evidence citation ids); ``registries_digest`` covers the registries themselves, kept as its own
    field so a change to either one is never lost inside the other."""

    model_config = _MODEL_CONFIG

    seed: tuple[CanonicalId, ...]
    active_lenses: tuple[LensActivation, ...]
    conflict_policy: Literal["keep_facets_separate_unless_explicit_correspondence"] = (
        "keep_facets_separate_unless_explicit_correspondence"
    )
    user_override: tuple[tuple[str, str], ...] | None = None
    excluded_seed_ids: tuple[ExcludedSeedItem, ...] = ()
    corpus_revision_digest: Sha256
    registries_digest: Sha256
    mode: EpistemicMode
    derivation_key: Sha256


class LensLayout(BaseModel):
    """A layout is a topology kind and its parameters, both read from the registry entry the lens
    names; it carries no coordinate, colour or size of its own (mathesis keeps a layout separate from a
    topology, see ADR-004)."""

    model_config = _MODEL_CONFIG

    topology_id: CanonicalId
    topology_kind: TopologyKind
    parameters: Mapping[ParameterName, ParameterValue]


class LensProjection(BaseModel):
    """A derived, regenerable reading of the admitted evidence under one lens; never a
    ``CanonicalRecord``, and never persisted (no repository accepts one -- see the structural test).

    ``provenance_axes`` carries a copy of the ``EpistemicAxes`` of every assertion in ``provenance``, one
    snapshot each, no more and no fewer, as read at projection time: ``PolicyValidator`` compares this
    copy against the live assertion's own axes to refuse a projection that changed any of them (L4) --
    the projection can only ever carry a copy, never a mutation. The mapping itself is a
    ``MappingProxyType`` once constructed, so it cannot be mutated in place either, only replaced by
    building a new projection.

    ``correspondence_provenance`` is separate from ``provenance``: it names the approved, academically
    grounded Correspondence assertion(s) that ground a merged cross-tradition reading this projection
    carries (L5). A Correspondence belongs here, never duplicated into the ordinary ``provenance`` of
    more than one projection -- ``PolicyValidator`` refuses that duplication by name.
    """

    model_config = _MODEL_CONFIG

    lens_id: CanonicalId
    version: VersionInt
    derivation_key: Sha256
    preferred_entities: tuple[CanonicalId, ...]
    relation_families: tuple[GraphRelationFamily, ...]
    operators: tuple[CanonicalId, ...]
    ranking_features: tuple[RankingFeature, ...]
    layout: tuple[LensLayout, ...]
    provenance: tuple[CanonicalId, ...]
    provenance_axes: Mapping[CanonicalId, EpistemicAxes] = Field(default_factory=dict)
    correspondence_provenance: tuple[CanonicalId, ...] = ()
    passage_locators: tuple[str, ...] = ()
    regenerable: Literal[True] = True
    basis: str = Field(min_length=1)

    @field_validator("provenance_axes", mode="after")
    @classmethod
    def _provenance_axes_is_immutable(
        cls, value: Mapping[str, EpistemicAxes]
    ) -> Mapping[str, EpistemicAxes]:
        return MappingProxyType(dict(value))

    @field_serializer("provenance_axes")
    def _serialize_provenance_axes(
        self, value: Mapping[str, EpistemicAxes], _info: object
    ) -> dict[str, EpistemicAxes]:
        return dict(value)


class LensRefusal(BaseModel):
    """A fixed lens-policy reason; a refusal never mutates the plan, the projection or an assertion."""

    model_config = _MODEL_CONFIG

    rule: LensRefusalRule
    message: str
    lens_id: CanonicalId | None = None


class LensRefused(Exception):
    """Raised by ``ExecutionEngine.execute`` when ``PolicyValidator.validate_plan`` finds an L1 or L2
    refusal before any lens function has run -- the planner -> validator -> engine order, so a blank
    activation reason or an unregistered lens is never handed to a lens function at all. Carries the
    refusals verbatim; nothing here re-derives or restates them."""

    def __init__(self, refusals: tuple[LensRefusal, ...]) -> None:
        super().__init__("plan refused before execution: " + ", ".join(refusal.rule for refusal in refusals))
        self.refusals = refusals


class LensFunction(Protocol):
    """The call shape every lens's ``project`` function carries."""

    def __call__(
        self,
        *,
        activation: LensActivation,
        plan: LensExecutionPlan,
        assertions: tuple[Assertion, ...],
        lens_record: LensRecord,
        registries: Registries,
    ) -> LensProjection: ...


def assertion_touch_ids(assertion: Assertion) -> tuple[str, ...]:
    """Every id an assertion touches for activation and projection matching alike: each participant's
    entity id, then the assertion's own relation family, first occurrence only."""
    seen: list[str] = []
    for participant in assertion.participants:
        if participant.entity_id not in seen:
            seen.append(participant.entity_id)
    if assertion.predicate.relation_family not in seen:
        seen.append(assertion.predicate.relation_family)
    return tuple(seen)


def matched_references(touched: Iterable[str], lens_record: LensRecord, registries: Registries) -> tuple[str, ...]:
    """The subset of ``touched`` ids that reference a member of ``lens_record``'s primitive sets or
    operator sets: a real primitive or operator registry id, or a set slug named directly.

    Deliberately never matched on the *value* of a normalized relation family alone: two lenses can, and
    here do, declare an operator that normalizes to the same family (``harmonize`` and ``concordantia``
    both normalize to ``harmonizes_with``), so matching on that shared value would activate a lens on an
    assertion that touches none of its own primitives or operators at all -- exactly the invented,
    cross-lens bridge the conflict policy exists to refuse. ``predicate.relation_family`` is
    still part of ``touched`` (assertion_touch_ids includes it), so it is checked here like any other
    touched value; it simply never matches a set slug or a registry id, which are shaped differently.
    """
    primitive_slugs = set(lens_record.primitive_sets)
    operator_slugs = set(lens_record.operator_sets)
    primitive_ids = {entry.id for entry in registries.primitives if entry.primitive_set in primitive_slugs}
    operator_ids = {entry.id for entry in registries.operators if entry.operator_set in operator_slugs}
    slug_pool = primitive_slugs | operator_slugs
    matches = {
        reference
        for reference in touched
        if reference in primitive_ids or reference in operator_ids or reference in slug_pool
    }
    return tuple(sorted(matches))


def lens_owns_assertion(assertion: Assertion, lens_record: LensRecord, registries: Registries) -> bool:
    """True when every participant of ``assertion`` is a member of ``lens_record``'s own primitive or
    operator sets: the rule each lens's ``project`` function uses to decide what it draws on.

    Deliberately stricter than ``matched_references`` (activation only needs one touch): a lens's own
    content is never built from an assertion that also names a participant outside its tradition, so a
    Correspondence spanning two traditions is never silently absorbed into either lens's own reading --
    a merge stays an explicit, later, projection-level relation, grounded by an approved Correspondence,
    never an accident of partial overlap.
    """
    primitive_slugs = set(lens_record.primitive_sets)
    operator_slugs = set(lens_record.operator_sets)
    members = {entry.id for entry in registries.primitives if entry.primitive_set in primitive_slugs}
    members |= {entry.id for entry in registries.operators if entry.operator_set in operator_slugs}
    entity_ids = {participant.entity_id for participant in assertion.participants}
    return bool(entity_ids) and entity_ids <= members


def _operator_declared_name(operator_id: str) -> str:
    """The trailing slug of an operator registry id (``hm.operator.lull.figure_t.concordantia`` ->
    ``"concordantia"``): the historical name a source assertion's own predicate can carry in place of
    the full registry id."""
    return operator_id.rsplit(".", 1)[-1]


def own_operator_ids(assertion: Assertion, lens_record: LensRecord, registries: Registries) -> tuple[str, ...]:
    """The operator registry ids of ``lens_record``'s own operator set that ``assertion``'s own operator
    names -- by the full registry id or by the operator's declared name -- checked against
    ``predicate.normalized_operator`` and ``predicate.historical_operator`` alike.

    Deliberately never inferred from ``predicate.relation_family`` (see ``matched_references``): two
    lenses can declare an operator that normalizes to the same family, so grounding a lens's own
    operator set in that shared value would let an assertion actually carrying a foreign tradition's
    operator borrow this lens's vocabulary -- a wheel projected for an operator that was never Figure-T
    at all, most concretely (the Lullian guardrail this function exists to hold)."""
    slugs = set(lens_record.operator_sets)
    named = {value for value in (assertion.predicate.normalized_operator, assertion.predicate.historical_operator) if value}
    if not named:
        return ()
    return tuple(
        sorted(
            entry.id
            for entry in registries.operators
            if entry.operator_set in slugs and (entry.id in named or _operator_declared_name(entry.id) in named)
        )
    )


def build_layout(lens_record: LensRecord, registries: Registries) -> tuple[LensLayout, ...]:
    """Build and check one ``LensLayout`` per topology ``lens_record`` names, re-running
    ``check_invariants`` at projection time rather than trusting the registry's own load-time check."""
    layouts: list[LensLayout] = []
    for topology_id in lens_record.topologies:
        record = registries.topologies.by_id(topology_id)
        topology_cls = TOPOLOGY_CLASSES[record.topology_kind]
        parameters = topology_cls.Parameters.model_validate(record.parameters)
        instance = topology_cls(**parameters.model_dump())
        topology_cls.check_invariants(instance, record.checks)
        layouts.append(
            LensLayout(topology_id=record.id, topology_kind=record.topology_kind, parameters=record.parameters)
        )
    return tuple(layouts)


def _assertion_content_digest(assertion: Assertion) -> dict[str, object]:
    """The fields of ``assertion`` a plan's corpus revision actually depends on: ids, statements,
    predicates, participants, axes, status and evidence citation ids -- everything a lens could read to
    build a projection from, nothing a plan never looks at (``recorded_at``, ``provenance``,
    ``temporal``, and the rest are free to change without moving this digest)."""
    return {
        "id": assertion.id,
        "statement": assertion.statement,
        "predicate": assertion.predicate.model_dump(mode="json"),
        "participants": [participant.model_dump(mode="json") for participant in assertion.participants],
        "axes": assertion.axes.model_dump(mode="json"),
        "status": assertion.status,
        "evidence_citation_ids": [citation.id for citation in assertion.evidence],
    }


def corpus_revision_digest_of(assertions: Iterable[Assertion]) -> str:
    """A sha256 over the canonical JSON of the admitted assertions actually considered: the corpus
    revision of the plan (or the content a lens actually drew on), never the registries (see
    ``registries_digest_of`` for that). Two revisions differing in even one participant, statement,
    predicate, axis, status or evidence citation id never share this digest."""
    payload = [_assertion_content_digest(assertion) for assertion in sorted(assertions, key=lambda assertion: assertion.id)]
    return content_hash({"admitted_assertions": payload})


def registries_digest_of(registries: Registries) -> str:
    """A sha256 over the canonical JSON of every registry's entries: the same registries always produce
    the same digest, so a plan computed against them is reproducible. Recorded on the plan as its own
    ``registries_digest`` field, kept separate from ``corpus_revision_digest``."""
    payload = {
        name: [entry.model_dump(mode="json") for entry in registry]
        for name, registry in (
            ("primitives", registries.primitives),
            ("operators", registries.operators),
            ("topologies", registries.topologies),
            ("lenses", registries.lenses),
            ("metrics", registries.metrics),
        )
    }
    return content_hash(payload)


def projection_derivation_key(
    activation: LensActivation,
    plan: LensExecutionPlan,
    lens_record: LensRecord,
    registries: Registries,
    drawn_assertions: Sequence[Assertion],
) -> str:
    """A sha256 over ``(lens id, version, plan derivation key, the parameters of every topology the
    lens names, the lens's own drawn assertion ids, and a content digest of those same assertions)``:
    two runs of the same plan against the same registries and the same drawn content reproduce it
    exactly, and two projections whose drawn content differs -- even under an unchanged plan key --
    never share one."""
    parameters = {
        topology_id: registries.topologies.by_id(topology_id).parameters
        for topology_id in lens_record.topologies
    }
    drawn_sorted = sorted(drawn_assertions, key=lambda assertion: assertion.id)
    return content_hash(
        {
            "lens_id": activation.lens_id,
            "version": activation.version,
            "plan_derivation_key": plan.derivation_key,
            "parameters": parameters,
            "drawn_assertion_ids": [assertion.id for assertion in drawn_sorted],
            "drawn_content_digest": corpus_revision_digest_of(drawn_sorted),
        }
    )


def _tradition_of(entity_id: str) -> str | None:
    """The tradition segment of a registry-shaped entity id (``hm.primitive.pythagorean.ratios.octave``
    -> ``"pythagorean"``), or ``None`` for an id this shape does not resolve (never guessed at)."""
    parts = entity_id.split(".")
    if len(parts) >= 4 and parts[0] == "hm" and parts[1] in ("primitive", "operator"):
        return parts[2]
    return None


def _traditions(entity_ids: Iterable[str]) -> frozenset[str]:
    return frozenset(
        tradition for tradition in (_tradition_of(entity_id) for entity_id in entity_ids) if tradition is not None
    )


def _is_identity_like(operator: str, registries: Registries) -> bool:
    """B6's own identity heuristic (the epistemic bridge layer's, reused verbatim: a normalised match
    against ``IDENTITY_OPERATORS`` or a substring hit on "identity", "identical" or "same_as"), tried
    against every string a registry-conformant lens operator can be checked under: the operator value
    itself (already catching a registry-id-shaped operator such as ``…identity_with``, since the id's own
    text carries the substring), and, when ``operator`` resolves to a registered operator id, that
    entry's own ``normalized_operator`` and ``historical_operator`` too -- so an operator a lens names
    only by its registry id is checked the same way a bare operator name already is."""
    candidates = [operator]
    for entry in registries.operators:
        if entry.id == operator:
            candidates.append(entry.normalized_operator)
            candidates.append(entry.historical_operator)
            break
    return any(
        _normalise_operator(candidate) in IDENTITY_OPERATORS
        or any(token in _normalise_operator(candidate) for token in ("identity", "identical", "same_as"))
        for candidate in candidates
    )


def _grounds_correspondence(assertion: Assertion, traditions: frozenset[str]) -> bool:
    """``assertion`` grounds a merge across ``traditions`` only when it is itself an approved,
    academically grounded Correspondence -- ``predicate.relation_family == "corresponds_to"`` -- not
    itself refused by the epistemic bridge layer's own cross-tradition-identity check, and reaching
    every named tradition. Any other relation family (an ``opposes`` assertion, most concretely) grounds
    nothing, however approved or academic it otherwise is."""
    if assertion.status != "approved" or assertion.grounding_mode != "academic":
        return False
    if assertion.predicate.relation_family != "corresponds_to":
        return False
    if cross_tradition_identity_without_academic(assertion) is not None:
        return False
    entity_traditions = _traditions(participant.entity_id for participant in assertion.participants)
    return traditions <= entity_traditions


def _cross_tradition_identity_refusal(
    projection: LensProjection, assertions_by_id: Mapping[str, Assertion], registries: Registries
) -> LensRefusal | None:
    identity_operators = [operator for operator in projection.operators if _is_identity_like(operator, registries)]
    if not identity_operators:
        return None
    traditions = _traditions(projection.preferred_entities)
    if len(traditions) < 2:
        return None
    candidate_ids = tuple(projection.provenance) + tuple(projection.correspondence_provenance)
    grounded = any(
        _grounds_correspondence(assertions_by_id[assertion_id], traditions)
        for assertion_id in candidate_ids
        if assertion_id in assertions_by_id
    )
    if grounded:
        return None
    return LensRefusal(
        rule="L5",
        lens_id=projection.lens_id,
        message="a merged cross-tradition identity requires an approved, academically grounded "
        "Correspondence among the inputs",
    )


def _cross_projection_provenance_refusals(projections: Sequence[LensProjection]) -> tuple[LensRefusal, ...]:
    """L5's cross-projection clause: an assertion id may stand in the ordinary ``provenance`` of at most
    one projection. A Correspondence assertion grounding a merged reading belongs in that projection's
    own ``correspondence_provenance`` instead (see ``_cross_tradition_identity_refusal``); finding the
    same id in two lenses' ordinary provenance is exactly the silent cross-tradition absorption the
    ownership rule and this check together exist to refuse."""
    owners: dict[str, list[str]] = {}
    for projection in projections:
        for assertion_id in projection.provenance:
            owners.setdefault(assertion_id, []).append(projection.lens_id)
    return tuple(
        LensRefusal(
            rule="L5",
            lens_id=None,
            message=f"assertion {assertion_id} appears in the ordinary provenance of more than one "
            f"projection: {sorted(set(lens_ids))}",
        )
        for assertion_id, lens_ids in sorted(owners.items())
        if len(lens_ids) > 1
    )


class LensPlanner:
    """A deterministic, rule-based planner over the mathesis registries; an LLM planner is a later,
    separate adapter."""

    @staticmethod
    def plan(
        seed: Sequence[Assertion | str],
        registries: Registries,
        mode: EpistemicMode,
        *,
        user_override: tuple[tuple[str, str], ...] | None = None,
    ) -> LensExecutionPlan:
        """Activate every registered lens whose primitive or operator sets the seed's *admitted*
        material touches, unless ``user_override`` suppresses it (``"-" + lens_id``) or forces a
        different lens on, recorded verbatim either way. ``seed`` may mix ``Assertion`` rows and bare
        concept ids; the plan's own ``seed`` field carries only their ids, in the given order. Every
        ``Assertion`` in ``seed`` is narrowed through CAP-014's own ``view(seed_assertions, mode)``
        first: only what the mode admits as evidence contributes to activation, and a non-admitted one
        is recorded on the plan as an ``excluded_seed_ids`` entry, with why -- a bare concept id is
        never subject to this narrowing, it carries no status of its own."""
        if mode not in EPISTEMIC_MODE:
            raise ValueError("mode is outside the pinned epistemic vocabulary")
        seed_items = tuple(seed)
        seed_ids = tuple(item.id if isinstance(item, Assertion) else item for item in seed_items)
        seed_assertions = tuple(item for item in seed_items if isinstance(item, Assertion))
        admitted_ids = set(view(seed_assertions, mode).evidence_ids) if seed_assertions else set()
        admitted_by_id: dict[str, Assertion] = {}
        for assertion in seed_assertions:
            if assertion.id in admitted_ids and assertion.id not in admitted_by_id:
                admitted_by_id[assertion.id] = assertion

        touched: list[str] = []
        excluded: list[ExcludedSeedItem] = []
        for item in seed_items:
            if isinstance(item, Assertion):
                if item.id not in admitted_ids:
                    excluded.append(
                        ExcludedSeedItem(
                            assertion_id=item.id,
                            reason=f"status {item.status!r} is not admitted as evidence under mode {mode!r}",
                        )
                    )
                    continue
                touched.extend(assertion_touch_ids(item))
            else:
                touched.append(item)

        overrides = tuple(user_override) if user_override else ()
        forced_off = {name[1:] for name, _reason in overrides if name.startswith("-")}
        forced_on = {name: reason for name, reason in overrides if not name.startswith("-")}

        activations: list[LensActivation] = []
        known_ids: set[str] = set()
        for lens in registries.lenses:
            known_ids.add(lens.id)
            if lens.id in forced_off:
                continue
            if lens.id in forced_on:
                activations.append(
                    LensActivation(lens_id=lens.id, version=lens.version, activation_reason=forced_on[lens.id])
                )
                continue
            matches = matched_references(touched, lens, registries)
            if matches:
                activations.append(
                    LensActivation(
                        lens_id=lens.id,
                        version=lens.version,
                        activation_reason="matched " + ", ".join(matches),
                    )
                )
        for name, reason in forced_on.items():
            if name not in known_ids:
                # A user override may name a lens the registry does not know; the version is a
                # placeholder (the registry has none to offer), and PolicyValidator flags L2 once the
                # engine cannot produce a matching projection for it.
                activations.append(LensActivation(lens_id=name, version=1, activation_reason=reason))

        activations = tuple(sorted(activations, key=lambda activation: activation.lens_id))
        corpus_revision_digest = corpus_revision_digest_of(admitted_by_id.values())
        registries_digest = registries_digest_of(registries)
        derivation_key = content_hash(
            {
                "seed": list(seed_ids),
                "active_lenses": [
                    {"lens_id": activation.lens_id, "version": activation.version} for activation in activations
                ],
                "corpus_revision_digest": corpus_revision_digest,
                "registries_digest": registries_digest,
                "mode": mode,
                "override": [list(pair) for pair in overrides],
            }
        )
        return LensExecutionPlan(
            seed=seed_ids,
            active_lenses=activations,
            user_override=overrides or None,
            excluded_seed_ids=tuple(excluded),
            corpus_revision_digest=corpus_revision_digest,
            registries_digest=registries_digest,
            mode=mode,
            derivation_key=derivation_key,
        )


def default_lens_functions() -> dict[str, LensFunction]:
    """The two registered lenses' ``project`` functions, imported lazily so this module never imports
    the ``lenses`` package at load time (``lenses/*`` import types from here)."""
    from .lenses.lullian import project as lullian_project
    from .lenses.pythagorean import project as pythagorean_project

    return {
        "hm.lens.pythagorean-harmony": pythagorean_project,
        "hm.lens.lullian-combinatory": lullian_project,
    }


def _admitted_pool(assertions: Sequence[Assertion], mode: EpistemicMode) -> tuple[Assertion, ...]:
    """The engine's own admitted pool: an assertion id is unique by construction in canon, so a
    duplicate id among ``assertions`` is a caller defect, refused by name before anything else runs --
    never silently resolved by picking one of the rows. Once every id is confirmed unique, the pool is
    drawn from the admitted view's own objects (looked up by id in the unique input map), never by a
    second, id-based re-scan of the raw input that a duplicate could exploit."""
    by_id: dict[str, Assertion] = {}
    for assertion in assertions:
        if assertion.id in by_id:
            raise ValueError(f"duplicate assertion id {assertion.id!r} among execution inputs")
        by_id[assertion.id] = assertion
    admitted = view(assertions, mode)
    return tuple(by_id[assertion_id] for assertion_id in admitted.evidence_ids)


class ExecutionEngine:
    """Runs each active lens as a pure function of ``(plan, admitted assertions, registries)``. No
    database handle is held or accepted anywhere in this class."""

    @staticmethod
    def execute(
        plan: LensExecutionPlan,
        assertions: Sequence[Assertion],
        registries: Registries,
        *,
        lens_functions: Mapping[str, LensFunction] | None = None,
    ) -> tuple[LensProjection | object | None, ...]:
        """The planner -> validator -> engine order: ``PolicyValidator.validate_plan`` runs first and
        refuses the whole plan (raising ``LensRefused``) on any L1/L2 finding, before a single lens
        function is ever called. Past that gate, one entry follows per ``plan.active_lenses``, in the
        same order. An entry is still ``None`` when the registry carries the lens and its version
        matches (so ``validate_plan`` let it through) but the engine has no registered ``project``
        function for it: the engine never crashes on it, and never silently drops the position either,
        so ``PolicyValidator.validate`` can align plan and result one for one (L2)."""
        plan_refusals = PolicyValidator.validate_plan(plan, registries)
        if plan_refusals:
            raise LensRefused(plan_refusals)
        functions = dict(default_lens_functions() if lens_functions is None else lens_functions)
        pool = _admitted_pool(assertions, plan.mode)
        lenses_by_id = {lens.id: lens for lens in registries.lenses}
        results: list[LensProjection | object | None] = []
        for activation in plan.active_lenses:
            lens_record = lenses_by_id.get(activation.lens_id)
            function: Callable[..., object] | None = functions.get(activation.lens_id)
            if lens_record is None or lens_record.version != activation.version or function is None:
                results.append(None)
                continue
            results.append(
                function(
                    activation=activation,
                    plan=plan,
                    assertions=pool,
                    lens_record=lens_record,
                    registries=registries,
                )
            )
        return tuple(results)


_AXIS_NAMES: frozenset[str] = frozenset(EpistemicAxes.model_fields)


def _ranking_feature_axis_refusal(feature: RankingFeature, assertions_by_id: Mapping[str, Assertion]) -> bool:
    """True when ``feature`` is named after one of the six epistemic axes and its own carried value
    diverges from that same axis on the live assertion its ``basis`` names -- the same "a carried copy
    must match the live value" rule L4 already applies to ``provenance_axes``, extended to a ranking
    feature that could otherwise smuggle an elevated (or lowered) axis value under a name the
    ``provenance_axes`` comparison never looks at. An unresolvable ``basis`` is refused the same way an
    unresolvable ``provenance`` id is: an axis claim with nothing live behind it is not a carried copy
    of anything."""
    if feature.name not in _AXIS_NAMES:
        return False
    live = assertions_by_id.get(feature.basis)
    if live is None:
        return True
    return getattr(live.axes, feature.name) != feature.value


class PolicyValidator:
    """Refuses a plan or its projections against L1-L5. Every check returns typed refusals; none of
    them raises on a merely-invalid policy state (an already-malformed input is a defect for the
    caller who built it, not something this class hides by crashing on it either)."""

    @staticmethod
    def validate_plan(plan: LensExecutionPlan, registries: Registries) -> tuple[LensRefusal, ...]:
        """L1 and L2, computable from the plan and the registries alone, before any lens ever runs: an
        activation with no stated reason, and a lens the registry does not carry or whose version does
        not match the plan's own activation. ``ExecutionEngine.execute`` calls this first and refuses
        the whole plan on any hit (raising ``LensRefused``), so neither ever reaches a lens function --
        the design's planner -> validator -> engine order."""
        lenses_by_id = {lens.id: lens for lens in registries.lenses}
        refusals: list[LensRefusal] = []
        for activation in plan.active_lenses:
            if not activation.activation_reason.strip():
                refusals.append(
                    LensRefusal(
                        rule="L1",
                        lens_id=activation.lens_id,
                        message="a plan may not activate a lens without a stated reason",
                    )
                )
            lens_record = lenses_by_id.get(activation.lens_id)
            if lens_record is None or lens_record.version != activation.version:
                refusals.append(
                    LensRefusal(
                        rule="L2",
                        lens_id=activation.lens_id,
                        message="lens is not registered, or its version does not match the plan's activation",
                    )
                )
        return tuple(refusals)

    @staticmethod
    def validate(
        plan: LensExecutionPlan,
        projections: Sequence[LensProjection | object | None],
        assertions: Sequence[Assertion],
        registries: Registries,
    ) -> tuple[LensRefusal, ...]:
        if len(projections) != len(plan.active_lenses):
            raise ValueError("projections must carry exactly one entry per active lens, in the same order")
        assertions_by_id = {assertion.id: assertion for assertion in assertions}
        refusals: list[LensRefusal] = []
        accepted: list[LensProjection] = []
        for activation, projection in zip(plan.active_lenses, projections, strict=True):
            if not activation.activation_reason.strip():
                refusals.append(
                    LensRefusal(
                        rule="L1",
                        lens_id=activation.lens_id,
                        message="a plan may not activate a lens without a stated reason",
                    )
                )
            if projection is None:
                refusals.append(
                    LensRefusal(
                        rule="L2",
                        lens_id=activation.lens_id,
                        message="lens is not registered, its version does not match, or the engine has "
                        "no registered project function for it",
                    )
                )
                continue
            # The first disjunct (a genuine CanonicalRecord) is subsumed by the second for every type
            # actually reachable here -- no CanonicalRecord subclass is also a LensProjection -- and is
            # kept only for a hypothetical dual subclass, and for the clearer, more specific message a
            # canonical record standing in for a projection deserves over the generic "not a projection".
            if isinstance(projection, CanonicalRecord) or not isinstance(projection, LensProjection):
                refusals.append(
                    LensRefusal(
                        rule="L3",
                        lens_id=activation.lens_id,
                        message="a lens must return a derived LensProjection, never a canonical record",
                    )
                )
                continue
            accepted.append(projection)
            provenance_ids = set(projection.provenance)
            axis_ids = set(projection.provenance_axes.keys())
            if provenance_ids != axis_ids:
                refusals.append(
                    LensRefusal(
                        rule="L4",
                        lens_id=activation.lens_id,
                        message="provenance_axes must carry exactly one snapshot per provenance id, "
                        "no more and no fewer",
                    )
                )
            for assertion_id in provenance_ids:
                if assertion_id not in assertions_by_id:
                    refusals.append(
                        LensRefusal(
                            rule="L4",
                            lens_id=activation.lens_id,
                            message=f"provenance names {assertion_id}, which is absent from the inputs",
                        )
                    )
            for assertion_id, snapshot in projection.provenance_axes.items():
                live = assertions_by_id.get(assertion_id)
                if live is not None and live.axes != snapshot:
                    refusals.append(
                        LensRefusal(
                            rule="L4",
                            lens_id=activation.lens_id,
                            message=f"projection axes for {assertion_id} diverge from the approved "
                            "assertion's own axes",
                        )
                    )
            for feature in projection.ranking_features:
                if _ranking_feature_axis_refusal(feature, assertions_by_id):
                    refusals.append(
                        LensRefusal(
                            rule="L4",
                            lens_id=activation.lens_id,
                            message=f"ranking feature {feature.name!r} diverges from the live "
                            "assertion axis it names",
                        )
                    )
            identity_refusal = _cross_tradition_identity_refusal(projection, assertions_by_id, registries)
            if identity_refusal is not None:
                refusals.append(identity_refusal)
        refusals.extend(_cross_projection_provenance_refusals(accepted))
        return tuple(refusals)


def to_lens_reference(activation: LensActivation, registry_ref: str) -> dict:
    """Project one activation into the closed ``lens_reference_v1`` document shape: ``version`` is
    stringified, since the pinned contract types it as a non-empty string, never an integer."""
    return {
        "lens_id": activation.lens_id,
        "version": str(activation.version),
        "activation_reason": activation.activation_reason,
        "lens_registry_ref": registry_ref,
    }
