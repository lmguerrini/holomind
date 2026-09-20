"""``FacetBundle``: a node's local relations and grounded cross-domain facets, read from the canonical
PostgreSQL tables and never written back.

``compute_facet_bundle`` walks the approved assertions naming ``node_id``, then their other
participants' approved assertions, up to ``budget.hops``, narrowing each round's own findings with
``epistemic.modes.view`` before any of them ever expands the pool or the next round's frontier -- a row a
mode excludes never contributes its other participants to a later hop, and is named in
``refusal_reasons`` as a mode exclusion. Cross-domain facets are grounded only by
``epistemic.bridges.grounds_correspondence`` -- the gate is mode-aware, not academic-only: whatever the
caller's mode itself admitted as evidence stands, whether academic or noetic (``mathesis.lens_runtime``
keeps its own, separate academic-only rule for merged identities, never shared with this gate) -- so a
similarity edge, an unapproved row or a bridge the mode withheld can never stand in for one. A facet is
the *other* endpoint's own context, never the node's: for every admitted Correspondence naming
``node_id`` directly that grounds (its own participants span at least two identity contexts, registry
family or the id itself for a ``Work``/``Tradition``-shaped one -- ``retrieval.contexts.identity_contexts_of``,
never a registry family alone), every other participant contributes its own registry family (when it
carries one the node does not already carry), its own canonical ``Work``/``Tradition`` record (an
unregistered one is named in ``refusal_reasons``, never listed as a facet), and the sources cited by its
own admitted assertions that do not also name the node -- a Concept, Symbol or other non-registry node is
a portal exactly as a registry-shaped one is, through what it is actually related to, never through an
invented edge. When no facet is produced, ``refusal_reasons`` always names why (the bridge's own refusal
by name, an endpoint an admitted bridge reaches with no context of its own to expose, or -- only when no
admitted Correspondence names the node at all -- the generic reason), never an empty tuple with nothing
to say. Every budget cap that bites is a named ``refusal_reasons`` entry, never a silent truncation; a
registry-shaped id no live approved assertion names is refused as unknown to the canon.

Every row this computation discovers is walked and reported in one canonical order regardless of how the
discovery query or a plain ``set``'s own iteration happened to return it: rows touching a hop are sorted
by id before they are read for mode exclusion or admission (``_approved_assertions_touching``), local
relations are sorted by hop then assertion id then the other node, cross-domain facets follow the sorted
context kind and id they ground, and every evidence-id tuple is sorted -- two computations over one canon
produce byte-identical output in any process, with any hash seed. ``corpus_revision_digest`` covers not
only the admitted pool but every row a mode excluded along the way (tagged as excluded, by its own
content) -- exactly the rows ``refusal_reasons`` already names -- so a bundle whose named exclusions
differ from another's can never share that other bundle's digest or key.

``FacetBundle`` is derived and regenerable, never a ``CanonicalRecord`` and never accepted by a
repository (see the structural test); ``attach_lens_projections`` is the only way a lens's own reading
joins a bundle, keyed by lens id, and refuses outright rather than ever merging two lenses' facets.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from types import MappingProxyType
from typing import Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from ..domain.application import NodeFacetBundle
from ..domain.epistemic import Assertion, EpistemicAxes
from ..domain.identity import CanonicalId, Sha256, content_hash
from ..domain.vocabularies import EpistemicMode, GraphRelationFamily, GroundingMode, NoeticFacet
from ..epistemic.bridges import (
    BridgeRefusal,
    cross_tradition_identity_without_academic,
    evidence_not_preservable,
    grounds_correspondence,
    historical_without_evidence,
    research_support_only,
    similarity_only,
    traditions_of,
    visibility_boundary,
)
from ..epistemic.modes import view
from ..mathesis.lens_runtime import LensProjection, _assertion_content_digest
from ..mathesis.registry import Registries
from ..persistence.database import Database
from ..persistence.repositories import AssertionRepository, CitationRepository
from .contexts import (
    _approved_assertions_naming,
    _canonical_row_exists,
    _source_id_of,
    identity_contexts_of,
    resolve_contexts,
)

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

# Bumped whenever the shape of a fact this computation reads from -- never its output alone -- changes,
# so a stored key can never be mistaken for one produced by a different rule. Bumped to v3 for the
# other-endpoint-only cross-domain facet rule: the identity-context bridge gate, and folding a reached
# endpoint's own consulted/excluded rows into the corpus digest.
_COMPUTATION_VERSION = "facet-bundle-v3"


class FacetBudget(BaseModel):
    """How far and how much one facet computation may draw on; every cap is reported, never silent.
    Frozen defaults: two hops, 64 local relations, 8 cross-domain facets."""

    model_config = _MODEL_CONFIG

    hops: int = Field(default=2, ge=1)
    max_relations: int = Field(default=64, ge=1)
    max_facets: int = Field(default=8, ge=1)


class LocalRelation(BaseModel):
    """One relation an admitted assertion draws between the node reaching it and another node, at the
    hop distance it was first discovered from the queried node."""

    model_config = _MODEL_CONFIG

    assertion_id: CanonicalId
    relation_family: GraphRelationFamily
    other_node_id: CanonicalId
    hop: int = Field(ge=1)


class CrossDomainFacet(BaseModel):
    """One other context reached by a grounded Correspondence bridge, the bridge's own grounding, facet
    and axes (byte-identical to the bridge's own), its own interpretation boundary as ``bridge_limits``,
    and the admitted assertions on the other context that bridge licenses access to -- narrowed to those
    that do not themselves cross a visibility boundary with the bridge (B3)."""

    model_config = _MODEL_CONFIG

    tradition: str
    context_kind: Literal["family", "source", "work", "tradition"]
    noetic_facet: NoeticFacet
    grounding_mode: GroundingMode
    axes: EpistemicAxes
    bridge_limits: str
    bridge_assertion_id: CanonicalId
    evidence_ids: tuple[CanonicalId, ...]


class Expansion(BaseModel):
    """One incremental hop of a bundle's own walk, taken from a node already reached: the admitted
    relations it discovered, the newly reached nodes among them, every row the mode excluded, and every
    truncation (a cycle back to an already-visited node, or a budget cap) named rather than silently
    dropped. Every ``LocalRelation`` in ``relations`` here carries this very ``Expansion``'s own ordinal
    as its ``hop`` -- the expansion this row was discovered in, matching ``Expansion.hop`` itself -- never
    a graph distance from the bundle's originally queried node the way ``FacetBundle.local_context``'s own
    ``LocalRelation.hop`` values are."""

    model_config = _MODEL_CONFIG

    from_node_id: CanonicalId
    hop: int = Field(ge=1)
    relations: tuple[LocalRelation, ...]
    reached_node_ids: tuple[CanonicalId, ...]
    excluded: tuple[str, ...]
    truncation: tuple[str, ...]
    derivation_key: Sha256


class LensFacetEntry(BaseModel):
    """One lens's own reading of a bundle, kept apart from every other lens's -- never merged."""

    model_config = _MODEL_CONFIG

    derivation_key: Sha256
    preferred_entities: tuple[CanonicalId, ...]


class FacetBundle(BaseModel):
    """A derived, regenerable reading of one node's local context and cross-domain facets; never a
    ``CanonicalRecord`` and never persisted (no repository accepts one -- see the structural test)."""

    model_config = _MODEL_CONFIG

    node_id: CanonicalId
    mode: EpistemicMode
    budget: FacetBudget
    local_context: tuple[LocalRelation, ...]
    cross_domain_facets: tuple[CrossDomainFacet, ...]
    refusal_reasons: tuple[str, ...]
    corpus_revision_digest: Sha256
    derivation_key: Sha256
    computation_version: str
    expansions: tuple[Expansion, ...] = ()
    visited_node_ids: tuple[CanonicalId, ...] = ()
    lens_facets: Mapping[CanonicalId, LensFacetEntry] = Field(default_factory=dict, validate_default=True)

    @field_validator("lens_facets", mode="after")
    @classmethod
    def _lens_facets_is_immutable(
        cls, value: Mapping[str, LensFacetEntry]
    ) -> Mapping[str, LensFacetEntry]:
        return MappingProxyType(dict(value))

    @field_serializer("lens_facets")
    def _serialize_lens_facets(
        self, value: Mapping[str, LensFacetEntry], _info: object
    ) -> dict[str, LensFacetEntry]:
        return dict(value)


def corpus_revision_digest_of(
    assertions: Iterable[Assertion], *, excluded: Iterable[tuple[Assertion, str]] = ()
) -> str:
    """A sha256 over the canonical JSON of every row this computation actually consulted to produce its
    returned state, digested field for field by ``mathesis.lens_runtime._assertion_content_digest`` --
    id, statement, predicate, participants, axes, status, grounding mode, claim type, reading layer,
    noetic facet, visibility, and every citation's own locator fields. ``assertions`` are the admitted
    rows; ``excluded`` names every other row consulted but not admitted -- each paired with the status it
    was excluded under (a mode's own reading of an approved row, or the row's own non-approved status) --
    so two runs whose admitted pool is identical but whose excluded rows differ can never share one
    digest: those excluded rows are named in the caller's own explanation of what it refused, and a
    digest that ignored them would let that explanation change for free. Sorted by id on both sides, so
    input order is never a digest input; shared with ``retrieval.paths`` so both computations bind their
    keys to content the same way."""
    payload = {
        "consulted_assertions": [
            _assertion_content_digest(assertion) for assertion in sorted(assertions, key=lambda assertion: assertion.id)
        ],
        "excluded_assertions": [
            {"excluded_as": status, "content": _assertion_content_digest(assertion)}
            for assertion, status in sorted(excluded, key=lambda pair: pair[0].id)
        ],
    }
    return content_hash(payload)


def budget_reason(field: str, limit: int, omitted: int) -> str:
    """Shared with ``retrieval.paths``, so both computations name a budget cap that bites the same way."""
    return f"budget: {field} {limit} reached ({omitted} omitted)"


# What each mode admits as evidence, stated once per mode. ``view`` names some of the approved rows it
# withholds one by one (rules M1--M4) but narrows others by this general policy alone, without a
# row-level refusal -- ACADEMIC_HISTORICAL keeps out every non-historical claim that way -- and an
# explanation that only repeated the row's stored status back would say nothing about why.
_MODE_POLICY: Mapping[str, str] = MappingProxyType(
    {
        "NOETIC_PERENNIAL": "admits every approved assertion whose noetic facet is within the pinned vocabulary",
        "ACADEMIC_HISTORICAL": "admits only historical claims with primary-text or academic grounding as evidence",
        "COMPARATIVE": "admits every approved assertion whose noetic facet is within the pinned vocabulary",
        "SOURCE_LITERAL": "exposes literal textual readings only",
        "CREATIVE_GENERATIVE": "admits no historical claim as evidence",
    }
)


def mode_exclusion_reason(assertion: Assertion, mode: EpistemicMode, mode_messages: Mapping[str, str]) -> str:
    """The mode's own explanation for keeping an approved ``assertion`` out of a view: the row-level
    refusal message when ``view`` named the row, otherwise the mode's stated admission policy -- never
    the row's own status repeated back, and never a lookup that could miss. Shared with
    ``retrieval.paths`` so both computations explain a mode exclusion the same way."""
    message = mode_messages.get(assertion.id)
    if message is not None:
        return message
    return f"{mode} {_MODE_POLICY[mode]}"


def _approved_assertion_ids_touching(database: Database, node_ids: Iterable[str]) -> set[str]:
    """Every approved, live assertion id whose participants name at least one of ``node_ids``, read one
    parameterised jsonb-containment query per id -- never a query string built from an id. A row another
    row's own ``supersedes`` names is retired, whatever its own ``status`` still says, and is never
    admitted here."""
    seen_ids: set[str] = set()
    with database.transaction() as cursor:
        for node_id in sorted(set(node_ids)):
            cursor.execute(
                "select id from assertion where status = 'approved' and participants @> %(participant)s::jsonb "
                "and not exists (select 1 from assertion s where s.supersedes = assertion.id)",
                {"participant": Jsonb([{"entity_id": node_id}])},
            )
            for (assertion_id,) in cursor.fetchall():
                seen_ids.add(assertion_id)
    return seen_ids


def _approved_assertions_touching(database: Database, node_ids: Iterable[str]) -> tuple[Assertion, ...]:
    """Every approved assertion whose participants name at least one of ``node_ids``, resolved through
    ``AssertionRepository``'s own read path -- never a bespoke row parser. Returned sorted by id: the
    discovery query's own row order (and a plain ``set``'s iteration order over the ids it finds) is
    never a fact this computation may depend on, so every caller that walks this tuple to produce output
    -- local context, cross-domain facets, refusal reasons -- inherits one canonical order regardless of
    how the ids happened to be discovered."""
    repository = AssertionRepository(database, CitationRepository(database))
    found: dict[str, Assertion] = {}
    for assertion_id in _approved_assertion_ids_touching(database, node_ids):
        fetched = repository.get(assertion_id)
        if fetched is not None:
            found[assertion_id] = fetched
    return tuple(found[assertion_id] for assertion_id in sorted(found))


def _derivation_key(node_id: str, mode: str, budget: FacetBudget, corpus_digest: str) -> str:
    return content_hash(
        {
            "node_id": node_id,
            "mode": mode,
            "budget": budget.model_dump(mode="json"),
            "corpus_revision_digest": corpus_digest,
            "computation_version": _COMPUTATION_VERSION,
        }
    )


_GATE_RULES: tuple[tuple[Literal["B1", "B2", "B4", "B5"], Callable[[Assertion], BridgeRefusal | None]], ...] = (
    ("B1", similarity_only),
    ("B2", historical_without_evidence),
    ("B4", evidence_not_preservable),
    ("B5", research_support_only),
)


def _correspondence_refusal_reason(
    assertion: Assertion,
    traditions: frozenset[str],
    *,
    admitted_ids: frozenset[str],
    contexts_of: Callable[[Iterable[str]], frozenset[str]] = traditions_of,
) -> str:
    """Name the specific rule (or structural reason) ``grounds_correspondence`` refused ``assertion``
    under, mirroring its own checks in the same order -- never the opaque "every bridge rule" catch-all
    a caller would otherwise have to report when exactly one predicate actually fired. ``contexts_of``
    mirrors the resolver the caller passed to ``grounds_correspondence`` itself, so the two never
    disagree on what the assertion's own participants reach."""
    if len(traditions) < 2:
        return "fewer than two contexts named"
    if assertion.status != "approved":
        return f"status {assertion.status!r}, never an approved relation"
    if assertion.id not in admitted_ids:
        return "excluded from the walk by the mode"
    if assertion.predicate.relation_family != "corresponds_to":
        return "not a Correspondence assertion"
    for rule, predicate in _GATE_RULES:
        refusal = predicate(assertion)
        if refusal is not None:
            return f"{rule}: {refusal.message}"
    identity_refusal = cross_tradition_identity_without_academic(assertion)
    if identity_refusal is not None:
        return f"B6: {identity_refusal.message}"
    entity_traditions = contexts_of(participant.entity_id for participant in assertion.participants)
    if not (traditions <= entity_traditions):
        return "its participants do not reach every named context"
    return "grounds_correspondence disagrees with its own predicates"  # pragma: no cover -- structurally unreachable


def compute_facet_bundle(
    database: Database,
    node_id: str,
    *,
    mode: EpistemicMode,
    budget: FacetBudget = FacetBudget(),  # noqa: B008 -- frozen, so the shared default is never mutated.
    registries: Registries | None = None,
) -> FacetBundle:
    """Read-only: every branch below only ever selects from ``assertion``, through
    ``AssertionRepository`` and one parameterised jsonb-containment query -- nothing here writes.
    ``registries`` is forwarded to ``resolve_contexts`` unchanged (optional, as there)."""
    refusal_reasons: list[str] = []
    facet_consulted_extra: dict[str, Assertion] = {}
    facet_excluded_extra: dict[str, Assertion] = {}

    frontier = {node_id}
    visited_nodes = {node_id}
    pool: dict[str, Assertion] = {}
    discovered_hop: dict[str, int] = {}
    discovered_from: dict[str, str] = {}
    excluded_ids: set[str] = set()
    excluded_pool: dict[str, Assertion] = {}
    next_frontier: set[str] = set()
    reached_hop_limit = False
    node_has_any_live_assertion = False
    for hop in range(1, budget.hops + 1):
        found = _approved_assertions_touching(database, frontier)
        if hop == 1:
            node_has_any_live_assertion = bool(found)
        hop_view = view(found, mode)
        admitted_ids_this_hop = set(hop_view.evidence_ids)
        mode_messages = {
            refusal.assertion_id: refusal.message for refusal in hop_view.refusals if refusal.assertion_id is not None
        }
        next_frontier = set()
        for assertion in found:
            if assertion.id in pool or assertion.id in excluded_ids:
                continue
            participant_ids = {participant.entity_id for participant in assertion.participants}
            touching = frontier & participant_ids
            if not touching:
                continue
            if assertion.id not in admitted_ids_this_hop:
                excluded_ids.add(assertion.id)
                excluded_pool[assertion.id] = assertion
                reason = mode_exclusion_reason(assertion, mode, mode_messages)
                refusal_reasons.append(f"{assertion.id}: excluded from the walk by mode {mode!r} ({reason})")
                continue
            pool[assertion.id] = assertion
            discovered_hop[assertion.id] = hop
            discovered_from[assertion.id] = min(touching)
            for participant_id in participant_ids:
                if participant_id not in visited_nodes:
                    next_frontier.add(participant_id)
        visited_nodes |= next_frontier
        if hop == budget.hops and next_frontier:
            reached_hop_limit = True
        if not next_frontier:
            break
        frontier = next_frontier

    if reached_hop_limit:
        refusal_reasons.append(budget_reason("hops", budget.hops, len(next_frontier)))

    relations: list[LocalRelation] = []
    for assertion_id, assertion in pool.items():
        hop = discovered_hop[assertion_id]
        trigger = discovered_from[assertion_id]
        for participant in assertion.participants:
            if participant.entity_id == trigger:
                continue
            relations.append(
                LocalRelation(
                    assertion_id=assertion_id,
                    relation_family=assertion.predicate.relation_family,
                    other_node_id=participant.entity_id,
                    hop=hop,
                )
            )
    relations.sort(key=lambda relation: (relation.hop, relation.assertion_id, relation.other_node_id))
    if len(relations) > budget.max_relations:
        omitted = len(relations) - budget.max_relations
        relations = relations[: budget.max_relations]
        refusal_reasons.append(budget_reason("max_relations", budget.max_relations, omitted))

    facets: list[CrossDomainFacet] = []
    if not node_has_any_live_assertion:
        refusal_reasons.append(f"node id unknown to the canon: no live approved assertion names {node_id}")
    else:
        node_contexts = resolve_contexts(database, node_id, mode=mode, registries=registries)
        own_families = set(node_contexts.families)

        admitted_assertions = tuple(pool.values())
        admitted_ids = frozenset(pool)

        def _identity_contexts(entity_ids: Iterable[str]) -> frozenset[str]:
            return identity_contexts_of(entity_ids, registries)

        b3_narrowed_ids: set[str] = set()

        def _evidence_ids(bridge: Assertion, matches: Callable[[Assertion], bool]) -> tuple[str, ...]:
            kept: list[str] = []
            for assertion in admitted_assertions:
                if assertion.id == bridge.id or not matches(assertion):
                    continue
                if visibility_boundary(bridge, assertion) is not None:
                    b3_narrowed_ids.add(assertion.id)
                    continue
                kept.append(assertion.id)
            return tuple(sorted(kept))

        correspondences = tuple(
            assertion for assertion in admitted_assertions if assertion.predicate.relation_family == "corresponds_to"
        )
        grounded_bridges = tuple(
            assertion
            for assertion in correspondences
            if grounds_correspondence(
                assertion,
                _identity_contexts(participant.entity_id for participant in assertion.participants),
                admitted_ids=admitted_ids,
                contexts_of=_identity_contexts,
            )
        )

        # Every admitted Correspondence naming this node directly that the gate refused is named by its
        # own specific reason -- B6 on a Work-to-Work identity operator, most concretely -- never left for
        # the generic "no cross-domain context" reason to speak for it.
        correspondence_refusals_named = False
        correspondences_naming_node = tuple(
            assertion
            for assertion in correspondences
            if node_id in {participant.entity_id for participant in assertion.participants}
        )
        for assertion in sorted(
            (a for a in correspondences_naming_node if a not in grounded_bridges), key=lambda a: a.id
        ):
            reason = _correspondence_refusal_reason(
                assertion,
                _identity_contexts(p.entity_id for p in assertion.participants),
                admitted_ids=admitted_ids,
                contexts_of=_identity_contexts,
            )
            refusal_reasons.append(f"{assertion.id} refused ({reason})")
            correspondence_refusals_named = True

        # Every other participant of a grounded bridge that ends up contributing no facet at all -- no
        # family, no canonical work/tradition record, no independently cited source of its own -- is
        # named too, in the same reasons clause; ``explained`` marks a (bridge id, participant id) pair
        # the moment that participant actually accounts for a family, work/tradition or source facet (or,
        # for work/tradition, an unregistered notice of its own), so nothing here is named twice.
        explained: set[tuple[str, str]] = set()

        reached_families = sorted(
            traditions_of(
                participant.entity_id for assertion in admitted_assertions for participant in assertion.participants
            )
            - own_families
        )
        family_refusals: list[str] = []
        for family in reached_families:
            candidates = sorted(
                (
                    assertion
                    for assertion in correspondences
                    if family in traditions_of(p.entity_id for p in assertion.participants)
                ),
                key=lambda assertion: assertion.id,
            )
            grounding = [assertion for assertion in candidates if assertion in grounded_bridges]
            if not grounding:
                if not candidates:
                    family_refusals.append(
                        f"{family}: no approved, mode-admitted Correspondence bridge reaches this context"
                    )
                else:
                    lowest = candidates[0]
                    lowest_contexts = _identity_contexts(p.entity_id for p in lowest.participants)
                    reason = _correspondence_refusal_reason(
                        lowest, lowest_contexts, admitted_ids=admitted_ids, contexts_of=_identity_contexts
                    )
                    family_refusals.append(f"{family}: {lowest.id} refused ({reason})")
                continue
            bridge = grounding[0]
            # Every grounding bridge reaching this family explains its own family-bearing participants,
            # not only the lowest-id one the facet below is attributed to: a second grounded bridge
            # reaching the same family through another participant accounts for that participant exactly
            # as much, and leaving it unexplained would name it as exposing nothing of its own.
            for grounding_bridge in grounding:
                for participant in grounding_bridge.participants:
                    if family in traditions_of((participant.entity_id,)):
                        explained.add((grounding_bridge.id, participant.entity_id))
            evidence_ids = _evidence_ids(
                bridge, lambda assertion, family=family: family in traditions_of(p.entity_id for p in assertion.participants)
            )
            facets.append(
                CrossDomainFacet(
                    tradition=family,
                    context_kind="family",
                    noetic_facet=bridge.noetic_facet or "NOT_APPLICABLE",
                    grounding_mode=bridge.grounding_mode,
                    axes=bridge.axes,
                    bridge_limits=bridge.interpretation_boundary,
                    bridge_assertion_id=bridge.id,
                    evidence_ids=evidence_ids,
                )
            )

        # A ``work.*``/``tradition.*`` participant a grounded bridge reaches names its own context, never
        # subtracted merely for already being one of the node's own attested contexts too -- only a
        # canonical row backs it as a facet; a bridge reaching an unregistered id still names it in
        # ``refusal_reasons``, and only its own attested sources can stand as its source facets,
        # whatever the mode admits of them.
        for kind, table, prefix in (("tradition", "tradition", "tradition."), ("work", "work", "work.")):
            reached_by_id: dict[str, list[Assertion]] = {}
            for bridge in grounded_bridges:
                for participant in bridge.participants:
                    candidate_id = participant.entity_id
                    if candidate_id != node_id and candidate_id.startswith(prefix):
                        reached_by_id.setdefault(candidate_id, []).append(bridge)
            for context_id in sorted(reached_by_id):
                for bridge in reached_by_id[context_id]:
                    explained.add((bridge.id, context_id))
                if not _canonical_row_exists(database, table, context_id):
                    refusal_reasons.append(
                        f"{context_id}: unregistered, no canonical {table} record names it; "
                        "only its attested sources can stand as source facets"
                    )
                    continue
                bridge = min(reached_by_id[context_id], key=lambda assertion: assertion.id)
                evidence_ids = _evidence_ids(
                    bridge,
                    lambda assertion, context_id=context_id: any(
                        participant.entity_id == context_id for participant in assertion.participants
                    ),
                )
                facets.append(
                    CrossDomainFacet(
                        tradition=context_id,
                        context_kind=kind,
                        noetic_facet=bridge.noetic_facet or "NOT_APPLICABLE",
                        grounding_mode=bridge.grounding_mode,
                        axes=bridge.axes,
                        bridge_limits=bridge.interpretation_boundary,
                        bridge_assertion_id=bridge.id,
                        evidence_ids=evidence_ids,
                    )
                )

        # Sources reached through a grounded bridge's own OTHER participant: the sources cited by that
        # participant's own admitted assertions, other than the bridge itself and every other joint
        # assertion that also names ``node_id`` -- only the bridge's own and every joint assertion's own
        # citations are excluded; a source the other participant cites on its own still stands as a facet
        # even when the node's own assertions cite that very source too, never subtracted by its id alone.
        source_candidates: dict[str, list[Assertion]] = {}
        own_source_ids_by_participant: dict[str, set[str]] = {}
        seen_other_ids: set[str] = set()
        for bridge in grounded_bridges:
            for participant in bridge.participants:
                other_id = participant.entity_id
                if other_id == node_id:
                    continue
                if other_id not in seen_other_ids:
                    seen_other_ids.add(other_id)
                    other_touching = _approved_assertions_naming(database, other_id)
                    other_admitted_ids = set(view(other_touching, mode).evidence_ids)
                    own_source_ids: set[str] = set()
                    for assertion in other_touching:
                        names_node = node_id in {p.entity_id for p in assertion.participants}
                        if assertion.id in other_admitted_ids:
                            if not names_node:
                                facet_consulted_extra[assertion.id] = assertion
                                for citation in assertion.evidence:
                                    source_id = _source_id_of(database, citation.manifestation_id)
                                    if source_id is not None:
                                        own_source_ids.add(source_id)
                        else:
                            facet_excluded_extra[assertion.id] = assertion
                    own_source_ids_by_participant[other_id] = own_source_ids
                # Every grounded bridge reaching this participant stands as a candidate for the sources
                # that participant attests, never only the first one the pool happened to reach it
                # through: the lowest-id choice below is then taken over all of them, the same rule the
                # work/tradition branch already applies.
                for source_id in own_source_ids_by_participant.get(other_id, ()):
                    source_candidates.setdefault(source_id, []).append(bridge)
                if own_source_ids_by_participant.get(other_id):
                    explained.add((bridge.id, other_id))
        for source_id in sorted(source_candidates):
            bridge = min(source_candidates[source_id], key=lambda assertion: assertion.id)
            evidence_ids = _evidence_ids(
                bridge,
                lambda assertion, source_id=source_id: any(
                    _source_id_of(database, citation.manifestation_id) == source_id for citation in assertion.evidence
                ),
            )
            facets.append(
                CrossDomainFacet(
                    tradition=source_id,
                    context_kind="source",
                    noetic_facet=bridge.noetic_facet or "NOT_APPLICABLE",
                    grounding_mode=bridge.grounding_mode,
                    axes=bridge.axes,
                    bridge_limits=bridge.interpretation_boundary,
                    bridge_assertion_id=bridge.id,
                    evidence_ids=evidence_ids,
                )
            )

        participant_gap_reasons = sorted(
            {
                (participant.entity_id, bridge.id)
                for bridge in grounded_bridges
                for participant in bridge.participants
                if participant.entity_id != node_id and (bridge.id, participant.entity_id) not in explained
            }
        )
        for participant_id, bridge_id in participant_gap_reasons:
            refusal_reasons.append(
                f"{participant_id}: reached through {bridge_id}, no family, canonical record or "
                "independently cited source of its own to expose"
            )
        for narrowed_id in sorted(b3_narrowed_ids):
            refusal_reasons.append(f"{narrowed_id}: B3: a bridge may not cross a visibility boundary")

        facets.sort(key=lambda facet: (facet.context_kind, facet.tradition))
        # The generic reason speaks only for a node no admitted Correspondence names at all: a bridge
        # naming the node is always explained above -- by a facet, a family refusal, a named endpoint
        # gap, or an unregistered endpoint's own notice -- whatever that endpoint exposes, so the
        # generic sentence never stands beside one of those.
        if (
            not facets
            and not family_refusals
            and not correspondence_refusals_named
            and not participant_gap_reasons
            and not correspondences_naming_node
        ):
            refusal_reasons.append(f"no cross-domain context within hops={budget.hops}")
        else:
            refusal_reasons.extend(family_refusals)
        if len(facets) > budget.max_facets:
            omitted = len(facets) - budget.max_facets
            facets = facets[: budget.max_facets]
            refusal_reasons.append(budget_reason("max_facets", budget.max_facets, omitted))

    digest_pool = dict(pool)
    digest_pool.update(facet_consulted_extra)
    digest_excluded_pool = dict(excluded_pool)
    digest_excluded_pool.update(facet_excluded_extra)
    corpus_digest = corpus_revision_digest_of(
        digest_pool.values(),
        excluded=tuple((assertion, "excluded_by_mode") for assertion in digest_excluded_pool.values()),
    )
    derivation_key = _derivation_key(node_id, mode, budget, corpus_digest)

    return FacetBundle(
        node_id=node_id,
        mode=mode,
        budget=budget,
        local_context=tuple(relations),
        cross_domain_facets=tuple(facets),
        refusal_reasons=tuple(refusal_reasons),
        corpus_revision_digest=corpus_digest,
        derivation_key=derivation_key,
        computation_version=_COMPUTATION_VERSION,
        visited_node_ids=tuple(sorted(visited_nodes)),
    )


def _expansion_key(
    from_node_id: str,
    hop: int,
    relations: Sequence[LocalRelation],
    reached_node_ids: Sequence[str],
    excluded: Sequence[str],
    truncation: Sequence[str],
) -> str:
    return content_hash(
        {
            "from_node_id": from_node_id,
            "hop": hop,
            "relations": [relation.model_dump(mode="json") for relation in relations],
            "reached_node_ids": list(reached_node_ids),
            "excluded": list(excluded),
            "truncation": list(truncation),
            "computation_version": _COMPUTATION_VERSION,
        }
    )


def expand_bundle(database: Database, bundle: FacetBundle, node_id: str, *, budget: FacetBudget) -> FacetBundle:
    """Add one incremental expansion layer from ``node_id`` -- the bundle's own node, or a node an
    earlier expansion already reached -- to ``bundle``. Read-only: every branch below only ever selects
    from ``assertion``, through ``AssertionRepository`` and one parameterised jsonb-containment query.

    ``node_id`` must be the bundle's own node or already named in ``bundle.visited_node_ids``; a node
    this bundle has never reached is refused by name, before any SQL is sent, the same way
    ``attach_lens_projections`` refuses a lens id it cannot place. ``budget.hops`` bounds the total number
    of expansions a bundle may ever carry (this call would be the ``len(bundle.expansions) + 1``-th); an
    expansion beyond it is refused by name rather than silently taken. A relation reaching a node
    ``bundle.visited_node_ids`` already names is kept in ``Expansion.relations`` -- the edge is real -- but
    is marked ``cycle`` in ``Expansion.truncation`` and the node is never re-queued as newly reached.

    ``corpus_revision_digest`` and ``derivation_key`` cannot be recomputed from ``corpus_revision_digest_of``
    alone the way ``compute_facet_bundle`` computes them: a bundle carries no history of the assertions its
    earlier hops or expansions actually consulted, only their derived summary. Both are instead chained --
    folding the bundle's own prior digest/key together with this expansion's own newly consulted and
    excluded rows -- so the same uniqueness guarantee holds: a bundle whose expansions differ in any
    consulted or excluded row, in any order, can never share another bundle's digest or key."""
    if node_id != bundle.node_id and node_id not in bundle.visited_node_ids:
        raise ValueError(
            f"expand_bundle refuses {node_id!r}: neither the bundle's own node nor a node it has reached"
        )
    next_hop = len(bundle.expansions) + 1
    if next_hop > budget.hops:
        raise ValueError(
            f"expand_bundle refuses a {next_hop}th expansion: {budget_reason('hops', budget.hops, 1)}"
        )

    touching = _approved_assertions_touching(database, (node_id,))
    hop_view = view(touching, bundle.mode)
    admitted_ids = set(hop_view.evidence_ids)
    mode_messages = {
        refusal.assertion_id: refusal.message for refusal in hop_view.refusals if refusal.assertion_id is not None
    }

    relations: list[LocalRelation] = []
    reached: set[str] = set()
    excluded: list[str] = []
    truncation: list[str] = []
    consulted: list[Assertion] = []
    newly_excluded: list[Assertion] = []
    for assertion in touching:
        if node_id not in {participant.entity_id for participant in assertion.participants}:
            continue
        if assertion.id not in admitted_ids:
            reason = mode_exclusion_reason(assertion, bundle.mode, mode_messages)
            excluded.append(f"{assertion.id}: excluded from the walk by mode {bundle.mode!r} ({reason})")
            newly_excluded.append(assertion)
            continue
        consulted.append(assertion)
        for participant in assertion.participants:
            if participant.entity_id == node_id:
                continue
            relations.append(
                LocalRelation(
                    assertion_id=assertion.id,
                    relation_family=assertion.predicate.relation_family,
                    other_node_id=participant.entity_id,
                    hop=next_hop,
                )
            )
            if participant.entity_id in bundle.visited_node_ids:
                truncation.append(f"cycle: {participant.entity_id} already reached")
            else:
                reached.add(participant.entity_id)

    relations.sort(key=lambda relation: (relation.assertion_id, relation.other_node_id))
    if len(relations) > budget.max_relations:
        omitted = len(relations) - budget.max_relations
        relations = relations[: budget.max_relations]
        kept_other_nodes = {relation.other_node_id for relation in relations}
        reached &= kept_other_nodes
        truncation.append(budget_reason("max_relations", budget.max_relations, omitted))

    reached_node_ids = tuple(sorted(reached))
    excluded_tuple = tuple(sorted(excluded))
    truncation_tuple = tuple(sorted(set(truncation)))

    expansion = Expansion(
        from_node_id=node_id,
        hop=next_hop,
        relations=tuple(relations),
        reached_node_ids=reached_node_ids,
        excluded=excluded_tuple,
        truncation=truncation_tuple,
        derivation_key=_expansion_key(
            node_id, next_hop, relations, reached_node_ids, excluded_tuple, truncation_tuple
        ),
    )

    chained_digest = content_hash(
        {
            "previous_corpus_revision_digest": bundle.corpus_revision_digest,
            "expansion_consulted": [
                _assertion_content_digest(assertion) for assertion in sorted(consulted, key=lambda a: a.id)
            ],
            "expansion_excluded": [
                {"excluded_as": "excluded_by_mode", "content": _assertion_content_digest(assertion)}
                for assertion in sorted(newly_excluded, key=lambda a: a.id)
            ],
        }
    )
    chained_key = content_hash(
        {
            "previous_derivation_key": bundle.derivation_key,
            "expansion_derivation_key": expansion.derivation_key,
            "chained_corpus_revision_digest": chained_digest,
            "computation_version": _COMPUTATION_VERSION,
        }
    )

    return bundle.model_copy(
        update={
            "expansions": bundle.expansions + (expansion,),
            "visited_node_ids": tuple(sorted(set(bundle.visited_node_ids) | reached)),
            "corpus_revision_digest": chained_digest,
            "derivation_key": chained_key,
        }
    )


def attach_lens_projections(bundle: FacetBundle, projections: Sequence[LensProjection]) -> FacetBundle:
    """Attach one or more lens projections to ``bundle``, keyed by lens id; two projections sharing a
    lens id, or a lens id already attached, are refused by name rather than ever merged into one entry."""
    lens_ids = [projection.lens_id for projection in projections]
    duplicated = {lens_id for lens_id in lens_ids if lens_ids.count(lens_id) > 1}
    if duplicated:
        raise ValueError(f"lens facets are never merged: {min(duplicated)} is attached more than once")
    already_attached = set(lens_ids) & set(bundle.lens_facets)
    if already_attached:
        raise ValueError(f"lens facets are never merged: {min(already_attached)} is already attached")
    updated = dict(bundle.lens_facets)
    for projection in projections:
        updated[projection.lens_id] = LensFacetEntry(
            derivation_key=projection.derivation_key, preferred_entities=projection.preferred_entities
        )
    # ``model_copy`` never validates, so it would hand back a bundle whose ``lens_facets`` is a plain,
    # mutable ``dict`` again; rebuilding through ``model_validate`` re-runs the immutability validator
    # on the attached bundle exactly as it ran on the fresh one.
    return FacetBundle.model_validate({**bundle.model_dump(mode="python"), "lens_facets": updated})


def to_node_facet_bundle(bundle: FacetBundle) -> NodeFacetBundle:
    """Project a bundle to the computation-free domain shell: the derivation key names the record, and
    its facet ids are the grounding bridge assertions -- never an invented edge, and never repeated merely
    because one bridge grounded more than one facet."""
    return NodeFacetBundle(
        id=bundle.derivation_key,
        node_id=bundle.node_id,
        facet_ids=tuple(sorted({facet.bridge_assertion_id for facet in bundle.cross_domain_facets})),
    )
