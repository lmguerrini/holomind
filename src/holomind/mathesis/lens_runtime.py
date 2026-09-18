"""The lens runtime: a registered, versioned interpretive policy over the same canonical state, never a
second store and never an author of assertions.

``LensPlanner`` reads a seed (a heterogeneous sequence of admitted ``Assertion`` rows and/or bare concept
ids) and the mathesis registries, activates every registered lens whose primitive or operator sets the
seed touches -- or that an explicit ``user_override`` names -- and emits a deterministic
``LensExecutionPlan`` carrying one ``LensActivation`` per active lens. ``ExecutionEngine`` runs each
active lens as a pure function of ``(plan, admitted assertions, registries)`` and returns one
``LensProjection`` per lens, positionally aligned with ``plan.active_lenses`` (an entry the engine could
not produce -- an unregistered lens, a version mismatch -- is ``None`` at that position, never omitted).
``PolicyValidator`` refuses a plan or its projections against five rules (L1-L5): no activation reason,
an unregistered or version-mismatched lens, a canonical record standing in for a projection, a projection
that changed an assertion's epistemic axes, and a merged cross-tradition identity claim lacking an
approved, academically grounded Correspondence (the epistemic bridge layer's own cross-tradition-identity
refusal, reused). None of the three raises on a merely-invalid policy state; every refusal is a returned,
typed value.

The engine holds no database handle anywhere in this module: it reads registries and an in-memory
sequence of assertions and returns values, nothing more. A ``LensExecutionPlan`` here is a runtime model,
distinct from the computation-free domain shell of the same name in ``holomind.domain.application``
(left untouched); a ``LensProjection`` is derived, regenerable, and never a ``CanonicalRecord``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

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


class LensExecutionPlan(BaseModel):
    """The runtime execution plan: distinct from ``holomind.domain.application.LensExecutionPlan``,
    which is a canonical, computation-free shell left untouched. ``derivation_key`` is a sha256 over the
    canonical JSON of ``(seed, active lens ids and versions, corpus_revision_digest, mode, override)``."""

    model_config = _MODEL_CONFIG

    seed: tuple[CanonicalId, ...]
    active_lenses: tuple[LensActivation, ...]
    conflict_policy: Literal["keep_facets_separate_unless_explicit_correspondence"] = (
        "keep_facets_separate_unless_explicit_correspondence"
    )
    user_override: tuple[tuple[str, str], ...] | None = None
    corpus_revision_digest: Sha256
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

    ``provenance_axes`` carries a copy of the ``EpistemicAxes`` of every assertion in ``provenance``, as
    read at projection time: ``PolicyValidator`` compares this copy against the live assertion's own
    axes to refuse a projection that changed any of them (L4) -- the projection can only ever carry a
    copy, never a mutation.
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
    passage_locators: tuple[str, ...] = ()
    regenerable: Literal[True] = True
    basis: str = Field(min_length=1)


class LensRefusal(BaseModel):
    """A fixed lens-policy reason; a refusal never mutates the plan, the projection or an assertion."""

    model_config = _MODEL_CONFIG

    rule: LensRefusalRule
    message: str
    lens_id: CanonicalId | None = None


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


def relevant_operators(
    relation_families: Iterable[str], lens_record: LensRecord, registries: Registries
) -> tuple[str, ...]:
    """The operator registry ids of ``lens_record``'s own operator sets whose normalized relation family
    is one of ``relation_families``."""
    slugs = set(lens_record.operator_sets)
    families = set(relation_families)
    return tuple(
        sorted(
            entry.id
            for entry in registries.operators
            if entry.operator_set in slugs and entry.normalized_operator in families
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


def projection_derivation_key(
    activation: LensActivation,
    plan: LensExecutionPlan,
    lens_record: LensRecord,
    registries: Registries,
) -> str:
    """A sha256 over ``(lens id, version, plan derivation key, the parameters of every topology the
    lens names)``: unlike the plan's own key, this does not depend on the seed or the admitted
    assertions directly, only on the lens identity and the registry structure it draws its layout
    from -- so two runs of the same plan against the same registries reproduce it exactly (O2)."""
    parameters = {
        topology_id: registries.topologies.by_id(topology_id).parameters
        for topology_id in lens_record.topologies
    }
    return content_hash(
        {
            "lens_id": activation.lens_id,
            "version": activation.version,
            "plan_derivation_key": plan.derivation_key,
            "parameters": parameters,
        }
    )


def corpus_revision_digest_of(registries: Registries) -> str:
    """A sha256 over the canonical JSON of every registry's entries: the same registries always produce
    the same digest, so a plan computed against them is reproducible (O2)."""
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


def _is_identity_like(operator: str) -> bool:
    return _normalise_operator(operator) in IDENTITY_OPERATORS


def _grounds_correspondence(assertion: Assertion, traditions: frozenset[str]) -> bool:
    """``assertion`` grounds a merge across ``traditions`` only when it is itself approved, academically
    grounded, not itself refused by the epistemic bridge layer's own cross-tradition-identity check, and
    reaches every named tradition."""
    if assertion.status != "approved" or assertion.grounding_mode != "academic":
        return False
    if cross_tradition_identity_without_academic(assertion) is not None:
        return False
    entity_traditions = _traditions(participant.entity_id for participant in assertion.participants)
    return traditions <= entity_traditions


def _cross_tradition_identity_refusal(
    projection: LensProjection, assertions_by_id: Mapping[str, Assertion]
) -> LensRefusal | None:
    identity_operators = [operator for operator in projection.operators if _is_identity_like(operator)]
    if not identity_operators:
        return None
    traditions = _traditions(projection.preferred_entities)
    if len(traditions) < 2:
        return None
    grounded = any(
        _grounds_correspondence(assertions_by_id[assertion_id], traditions)
        for assertion_id in projection.provenance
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
        """Activate every registered lens whose primitive or operator sets ``seed`` touches, unless
        ``user_override`` suppresses it (``"-" + lens_id``) or forces a different lens on, recorded
        verbatim either way. ``seed`` may mix admitted ``Assertion`` rows and bare concept ids; the
        plan's own ``seed`` field carries only their ids, in the given order."""
        if mode not in EPISTEMIC_MODE:
            raise ValueError("mode is outside the pinned epistemic vocabulary")
        seed_items = tuple(seed)
        seed_ids = tuple(item.id if isinstance(item, Assertion) else item for item in seed_items)
        touched: list[str] = []
        for item in seed_items:
            touched.extend(assertion_touch_ids(item) if isinstance(item, Assertion) else (item,))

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
        corpus_revision_digest = corpus_revision_digest_of(registries)
        derivation_key = content_hash(
            {
                "seed": list(seed_ids),
                "active_lenses": [
                    {"lens_id": activation.lens_id, "version": activation.version} for activation in activations
                ],
                "corpus_revision_digest": corpus_revision_digest,
                "mode": mode,
                "override": [list(pair) for pair in overrides],
            }
        )
        return LensExecutionPlan(
            seed=seed_ids,
            active_lenses=activations,
            user_override=overrides or None,
            corpus_revision_digest=corpus_revision_digest,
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
        """One entry per ``plan.active_lenses``, in the same order. An entry is ``None`` when the
        activation names a lens the registry does not carry, or whose version does not match: the
        engine never crashes on it, and never silently drops the position either, so
        ``PolicyValidator`` can align plan and result one for one (L2)."""
        functions = dict(default_lens_functions() if lens_functions is None else lens_functions)
        admitted = view(assertions, plan.mode)
        admitted_ids = set(admitted.evidence_ids)
        pool = tuple(assertion for assertion in assertions if assertion.id in admitted_ids)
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


class PolicyValidator:
    """Refuses a plan or its projections against L1-L5. Every check returns typed refusals; none of
    them raises on a merely-invalid policy state (an already-malformed input is a defect for the
    caller who built it, not something this class hides by crashing on it either)."""

    @staticmethod
    def validate(
        plan: LensExecutionPlan,
        projections: Sequence[LensProjection | object | None],
        assertions: Sequence[Assertion],
    ) -> tuple[LensRefusal, ...]:
        if len(projections) != len(plan.active_lenses):
            raise ValueError("projections must carry exactly one entry per active lens, in the same order")
        assertions_by_id = {assertion.id: assertion for assertion in assertions}
        refusals: list[LensRefusal] = []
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
                        message="lens is not registered, or its version does not match a produced projection",
                    )
                )
                continue
            if isinstance(projection, CanonicalRecord) or not isinstance(projection, LensProjection):
                refusals.append(
                    LensRefusal(
                        rule="L3",
                        lens_id=activation.lens_id,
                        message="a lens must return a derived LensProjection, never a canonical record",
                    )
                )
                continue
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
            identity_refusal = _cross_tradition_identity_refusal(projection, assertions_by_id)
            if identity_refusal is not None:
                refusals.append(identity_refusal)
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
