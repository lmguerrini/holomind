"""``FacetBundle``: a node's local relations and grounded cross-domain facets, read from the canonical
PostgreSQL tables and never written back.

``compute_facet_bundle`` walks the approved assertions naming ``node_id``, then their other
participants' approved assertions, up to ``budget.hops``, narrowing each round's own findings with
``epistemic.modes.view`` before any of them ever expands the pool or the next round's frontier -- a row a
mode excludes never contributes its other participants to a later hop, and is named in
``refusal_reasons`` as a mode exclusion. Cross-domain facets are grounded only by
``epistemic.bridges.grounds_correspondence`` -- the same Correspondence rule ``mathesis.lens_runtime``
applies -- so a similarity edge, an unapproved row or a non-academic ``corresponds_to`` claim can never
stand in for a bridge; when no facet is produced, ``refusal_reasons`` always names why (no other tradition
reachable within the budget, a reachable tradition with no grounded bridge, or the only bridge excluded by
the mode), never an empty tuple with nothing to say. Every budget cap that bites is a named
``refusal_reasons`` entry, never a silent truncation; a node whose id shape names no registry tradition is
refused the same way, with its local relations still computed on their own terms, and a registry-shaped id
no live approved assertion names is refused as unknown to the canon.

Every row this computation discovers is walked and reported in one canonical order regardless of how the
discovery query or a plain ``set``'s own iteration happened to return it: rows touching a hop are sorted
by id before they are read for mode exclusion or admission (``_approved_assertions_touching``), local
relations are sorted by hop then assertion id then the other node, cross-domain facets follow the sorted
tradition names they ground, and every evidence-id tuple is sorted -- two computations over one canon
produce byte-identical output in any process, with any hash seed. ``corpus_revision_digest`` covers not
only the admitted pool but every row a mode excluded along the way (tagged as excluded, by its own
content) -- exactly the rows ``refusal_reasons`` already names -- so a bundle whose named exclusions
differ from another's can never share that other bundle's digest or key.

``FacetBundle`` is derived and regenerable, never a ``CanonicalRecord`` and never accepted by a
repository (see the structural test); ``attach_lens_projections`` is the only way a lens's own reading
joins a bundle, keyed by lens id, and refuses outright rather than ever merging two lenses' facets.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from ..domain.application import NodeFacetBundle
from ..domain.epistemic import Assertion
from ..domain.identity import CanonicalId, Sha256, content_hash
from ..domain.vocabularies import EpistemicMode, GraphRelationFamily, NoeticFacet
from ..epistemic.bridges import _tradition_of, grounds_correspondence, traditions_of
from ..epistemic.modes import view
from ..mathesis.lens_runtime import LensProjection, _assertion_content_digest
from ..persistence.database import Database
from ..persistence.repositories import AssertionRepository, CitationRepository

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

# Bumped whenever the shape of a fact this computation reads from -- never its output alone -- changes,
# so a stored key can never be mistaken for one produced by a different rule.
_COMPUTATION_VERSION = "facet-bundle-v1"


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
    """One other tradition reached by a grounded Correspondence bridge, the bridge itself, and the
    admitted assertions on the other tradition that bridge licenses access to."""

    model_config = _MODEL_CONFIG

    tradition: str
    noetic_facet: NoeticFacet
    bridge_assertion_id: CanonicalId
    evidence_ids: tuple[CanonicalId, ...]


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


def _budget_reason(field: str, limit: int, omitted: int) -> str:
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


def compute_facet_bundle(
    database: Database,
    node_id: str,
    *,
    mode: EpistemicMode,
    budget: FacetBudget = FacetBudget(),  # noqa: B008 -- frozen, so the shared default is never mutated.
) -> FacetBundle:
    """Read-only: every branch below only ever selects from ``assertion``, through
    ``AssertionRepository`` and one parameterised jsonb-containment query -- nothing here writes."""
    refusal_reasons: list[str] = []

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
        refusal_reasons.append(_budget_reason("hops", budget.hops, len(next_frontier)))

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
        refusal_reasons.append(_budget_reason("max_relations", budget.max_relations, omitted))

    node_tradition = _tradition_of(node_id)
    facets: list[CrossDomainFacet] = []
    if node_tradition is None:
        refusal_reasons.append(f"node {node_id} does not resolve to a registry tradition")
    elif not node_has_any_live_assertion:
        refusal_reasons.append(f"node id unknown to the canon: no live approved assertion names {node_id}")
    else:
        admitted_assertions = tuple(pool.values())
        other_traditions = sorted(
            traditions_of(
                participant.entity_id for assertion in admitted_assertions for participant in assertion.participants
            )
            - {node_tradition}
        )
        if not other_traditions:
            refusal_reasons.append(f"no cross-domain context within hops={budget.hops}")
        else:
            for tradition in other_traditions:
                pair = frozenset({node_tradition, tradition})
                grounding = sorted(
                    (assertion for assertion in admitted_assertions if grounds_correspondence(assertion, pair)),
                    key=lambda assertion: assertion.id,
                )
                if not grounding:
                    refusal_reasons.append(
                        f"{tradition}: no approved academically grounded Correspondence bridge (B6)"
                    )
                    continue
                bridge = grounding[0]
                evidence_ids = tuple(
                    sorted(
                        assertion.id
                        for assertion in admitted_assertions
                        if assertion.id != bridge.id
                        and tradition in traditions_of(participant.entity_id for participant in assertion.participants)
                    )
                )
                facets.append(
                    CrossDomainFacet(
                        tradition=tradition,
                        noetic_facet=bridge.noetic_facet or "NOT_APPLICABLE",
                        bridge_assertion_id=bridge.id,
                        evidence_ids=evidence_ids,
                    )
                )
            if len(facets) > budget.max_facets:
                omitted = len(facets) - budget.max_facets
                facets = facets[: budget.max_facets]
                refusal_reasons.append(_budget_reason("max_facets", budget.max_facets, omitted))

    corpus_digest = corpus_revision_digest_of(
        pool.values(),
        excluded=tuple((assertion, "excluded_by_mode") for assertion in excluded_pool.values()),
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
    its facet ids are the grounding bridge assertions -- never an invented edge."""
    return NodeFacetBundle(
        id=bundle.derivation_key,
        node_id=bundle.node_id,
        facet_ids=tuple(sorted(facet.bridge_assertion_id for facet in bundle.cross_domain_facets)),
    )
