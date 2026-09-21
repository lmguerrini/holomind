"""``Path``: an ordered walk over canonical nodes, joined only by approved relations under one mode.

``build_path`` refuses ``ordered_node_ids`` naming fewer than two nodes, or any consecutive pair of
identical node ids, by name and before any SQL is sent -- there is no walk to take and no relation could
ever join a node to itself without inventing one. Every remaining consecutive pair is then verified
through an approved assertion admitted by ``epistemic.modes.view`` under the caller's mode; a pair joined
by no such assertion -- whether none exists at all, or only a non-approved or mode-excluded row does --
is refused by name (``PathRefused``), never bridged by similarity or by an unapproved relation. A row
whose own stored status is ``approved`` but that the mode itself kept out is never named by the bare
status word alone -- ``PathRefused`` and ``RefusedExpansion`` both carry the mode's own reason, since
repeating ``'approved'`` back would say the row should have been a relation. When several admitted
assertions join one pair, the lowest assertion id is chosen (frozen decision), and every other row that
joined the pair but was not admitted is recorded on ``limits.refused_expansions``, named with its own
status -- transparency, never a silent drop. Citations and evidence nodes come from the chosen
assertions' own evidence alone; no citation id is ever invented. ``corpus_revision_digest`` covers both
the chosen relations and every refused expansion (by its own content and the status it carried), so a
path whose only difference from another is a candidate, superseded or mode-excluded row joining one of
its pairs can never share that other path's digest or key.

``Path`` is derived and regenerable, never a ``CanonicalRecord`` and never persisted (see the structural
test); ``to_holographic_path_reference`` projects it to the pinned ``holographic_path_reference_v1``
contract shape, and ``to_holographic_path`` to the untouched domain shell.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from ..domain.application import HolographicPath
from ..domain.epistemic import Assertion
from ..domain.identity import CanonicalId, Sha256, content_hash
from ..domain.vocabularies import AssertionStatus, EpistemicMode, GraphRelationFamily
from ..epistemic.modes import view
from ..persistence.database import Database
from ..persistence.repositories import AssertionRepository, CitationRepository
from ..provenance.locator import Locator
from .facets import budget_reason, corpus_revision_digest_of, mode_exclusion_reason

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

_COMPUTATION_VERSION = "path-v2"


class PathRelation(BaseModel):
    """One consecutive pair's chosen approved relation."""

    model_config = _MODEL_CONFIG

    from_node: CanonicalId
    to_node: CanonicalId
    assertion_id: CanonicalId
    relation_family: GraphRelationFamily


class RefusedExpansion(BaseModel):
    """A row joining a consecutive pair that was not admitted as the pair's relation, named with the
    status it actually carried -- never silently dropped. ``reason`` names the mode and its own message
    when the row's own stored status is ``approved`` and it was the mode, not the row's status, that kept
    it out -- an ``approved`` row that never became a relation is otherwise self-contradictory; a
    non-approved status (``candidate``, ``superseded``) already explains itself and carries no reason."""

    model_config = _MODEL_CONFIG

    from_node: CanonicalId
    to_node: CanonicalId
    status: AssertionStatus
    reason: str | None = None


class PathLimits(BaseModel):
    """A path's own declared limits: the mode it was built under, its hop budget (fixed at one for
    ``build_path`` -- consecutive pairs only, never a multi-hop bridge between named nodes; a search bound
    for ``derive_path``), an optional cap on the number of nodes a search may visit, and every refused
    expansion encountered while choosing each pair's relation."""

    model_config = _MODEL_CONFIG

    mode: EpistemicMode
    hops: int = 1
    max_nodes: int | None = Field(default=None, ge=1)
    refused_expansions: tuple[RefusedExpansion, ...] = ()


class Path(BaseModel):
    """A derived, regenerable ordered walk; never a ``CanonicalRecord`` and never persisted (no
    repository accepts one -- see the structural test).

    ``limits`` keeps its original meaning unchanged: the mode, the fixed one-hop-per-pair rule, and the
    refused rows for the pairs this path's own relations actually join, exactly as ``build_path`` has
    always produced it. ``search_limits`` is new: for ``derive_path`` it is the caller's own search
    bound (mode, hop and node caps) together with every mode-excluded or non-admitted row the search
    consulted while exploring, whether or not that row ever bordered the chosen walk; for ``build_path``
    it stays the trivial, un-searched value (no cap, no exploration). ``provenance_kind`` names which of
    the two functions produced this record; ``frontier_reasons`` names every search-budget cap that bit."""

    model_config = _MODEL_CONFIG

    path_id: CanonicalId
    title: str
    mode: EpistemicMode
    ordered_node_ids: tuple[CanonicalId, ...]
    relations: tuple[PathRelation, ...]
    citations: tuple[Locator, ...]
    evidence_nodes: tuple[CanonicalId, ...]
    limits: PathLimits
    corpus_revision_digest: Sha256
    derivation_key: Sha256
    provenance_kind: Literal["CURATED", "DERIVED"] = "CURATED"
    search_limits: PathLimits
    frontier_reasons: tuple[str, ...] = ()


class PathRefused(Exception):
    """A consecutive pair with no admitted approved relation, or a degenerate ``ordered_node_ids`` input
    refused before any SQL is ever sent: ``status`` names what the only joining row(s) actually carried,
    is ``None`` when no row joins the pair at all, or names the input defect itself (``"too_short"`` for
    fewer than two nodes or a ``derive_path`` target equal to its own seed, ``"repeated_node"`` for a
    consecutive pair of identical node ids, ``"isolated"`` for a ``derive_path`` seed with no admitted
    relation to expand from at all, ``"hops"``/``"max_nodes"`` for a seed the search never got to expand
    at all because its own budget was exhausted first). ``reason`` names the mode and its own message
    when ``status`` is ``approved`` -- the row's stored status alone would say it should have been an
    admitted relation, so the honest explanation is the mode's, never the bare status word repeated back.
    ``frontier_reasons`` carries every search-budget cap that bit before this refusal, when the caller is
    ``derive_path`` -- never silently dropped just because the search ended in a refusal rather than a
    ``Path``."""

    def __init__(
        self,
        from_node: str | None,
        to_node: str | None,
        status: str | None,
        *,
        reason: str | None = None,
        frontier_reasons: tuple[str, ...] = (),
    ) -> None:
        if status == "too_short":
            detail = "a path needs at least two distinct nodes, never a seed and its own target"
        elif status == "repeated_node":
            detail = f"{from_node!r} repeats itself as the next node in the path"
        elif status == "isolated":
            detail = f"{from_node!r} carries no admitted relation to expand from"
        elif status == "hops":
            detail = f"{from_node!r} exhausted its hop budget before reaching any admitted relation"
        elif status == "max_nodes":
            detail = f"{from_node!r} exhausted its node budget before reaching any admitted relation"
        elif status is None:
            detail = f"no relation joins {from_node!r} and {to_node!r}"
        elif reason is not None:
            detail = f"{from_node!r} and {to_node!r} are joined only by an approved row excluded {reason}"
        else:
            detail = f"{from_node!r} and {to_node!r} are joined only by a {status!r} row, never an approved relation"
        if frontier_reasons:
            detail += f" (search limits: {'; '.join(frontier_reasons)})"
        super().__init__(detail)
        self.from_node = from_node
        self.to_node = to_node
        self.status = status
        self.reason = reason
        self.frontier_reasons = frontier_reasons


def _assertions_joining(database: Database, repository: AssertionRepository, a: str, b: str) -> tuple[Assertion, ...]:
    """Every live assertion of any status whose participants name both ``a`` and ``b``, read through one
    parameterised jsonb-containment query -- never a query string built from either id. A row another
    row's own ``supersedes`` names is retired, whatever its own ``status`` still says, and is never a
    candidate for admission here (see ``_superseded_assertions_joining`` for the retired half)."""
    with database.transaction() as cursor:
        cursor.execute(
            "select id from assertion where participants @> %(a)s::jsonb and participants @> %(b)s::jsonb "
            "and not exists (select 1 from assertion s where s.supersedes = assertion.id)",
            {"a": Jsonb([{"entity_id": a}]), "b": Jsonb([{"entity_id": b}])},
        )
        ids = sorted(row[0] for row in cursor.fetchall())
    resolved = (repository.get(assertion_id) for assertion_id in ids)
    return tuple(assertion for assertion in resolved if assertion is not None)


def _superseded_assertions_joining(
    database: Database, repository: AssertionRepository, a: str, b: str
) -> tuple[Assertion, ...]:
    """The retired half of ``_assertions_joining``: every assertion naming both ``a`` and ``b`` that a
    later row's own ``supersedes`` names. Never a candidate for admission -- named on
    ``limits.refused_expansions`` (or on ``PathRefused``) with the status word ``superseded``, whatever
    its own stored ``status`` column still says."""
    with database.transaction() as cursor:
        cursor.execute(
            "select id from assertion where participants @> %(a)s::jsonb and participants @> %(b)s::jsonb "
            "and exists (select 1 from assertion s where s.supersedes = assertion.id)",
            {"a": Jsonb([{"entity_id": a}]), "b": Jsonb([{"entity_id": b}])},
        )
        ids = sorted(row[0] for row in cursor.fetchall())
    resolved = (repository.get(assertion_id) for assertion_id in ids)
    return tuple(assertion for assertion in resolved if assertion is not None)


def _mode_reason(row: Assertion, mode: EpistemicMode, mode_messages: Mapping[str, str]) -> str | None:
    """The mode's own explanation for keeping ``row`` out, when ``row``'s own stored status is
    ``approved`` -- ``view`` narrows by status before it ever narrows by mode, so a non-approved row is
    already excluded by its status alone and has no mode reason to carry. A mode that withholds an
    approved row by its general policy alone, without a row-level refusal (ACADEMIC_HISTORICAL and
    every non-historical claim), still yields the mode's own stated policy here -- never a missing key."""
    if row.status != "approved":
        return None
    return f"under mode {mode!r} ({mode_exclusion_reason(row, mode, mode_messages)})"


def _derivation_key(
    ordered_node_ids: tuple[str, ...],
    mode: str,
    title: str,
    corpus_digest: str,
    *,
    provenance_kind: str,
    search_bounds: tuple[int, int | None] | None = None,
) -> str:
    """``provenance_kind`` -- and, for ``derive_path``, the search bounds it actually ran under --
    is folded in alongside the walk itself: a ``CURATED`` and a ``DERIVED`` record of the exact same
    ``ordered_node_ids`` never share a key, and two derived searches over the same walk but different
    hop/node caps never share one either, even when both happen to settle on the same path."""
    return content_hash(
        {
            "ordered_node_ids": list(ordered_node_ids),
            "mode": mode,
            "title": title,
            "corpus_revision_digest": corpus_digest,
            "computation_version": _COMPUTATION_VERSION,
            "provenance_kind": provenance_kind,
            "search_bounds": None if search_bounds is None else list(search_bounds),
        }
    )


def _citations_and_evidence_nodes(consulted: Sequence[Assertion]) -> tuple[tuple[Locator, ...], tuple[str, ...]]:
    """Citations are the chosen relations' own evidence, in path order; evidence nodes are their
    manifestation ids, deduplicated and sorted. Shared by ``build_path`` and ``derive_path`` so a derived
    path's citations and evidence nodes are computed exactly the way a curated one's already are."""
    citations: list[Locator] = []
    for assertion in consulted:
        for citation in sorted(assertion.evidence, key=lambda citation: citation.id):
            citations.append(Locator.from_citation(citation))
    evidence_nodes = tuple(sorted({locator.manifestation_id for locator in citations}))
    return tuple(citations), evidence_nodes


def build_path(
    database: Database, ordered_node_ids: tuple[str, ...], *, mode: EpistemicMode, title: str
) -> Path:
    """Read-only: every branch below only ever selects from ``assertion``, through
    ``AssertionRepository`` and one parameterised jsonb-containment query -- nothing here writes."""
    if len(ordered_node_ids) < 2:
        raise PathRefused(None, None, "too_short")
    for from_node, to_node in pairwise(ordered_node_ids):
        if from_node == to_node:
            raise PathRefused(from_node, to_node, "repeated_node")

    repository = AssertionRepository(database, CitationRepository(database))
    relations: list[PathRelation] = []
    consulted: list[Assertion] = []
    refused_expansions: list[RefusedExpansion] = []
    excluded_for_digest: list[tuple[Assertion, str]] = []
    for from_node, to_node in pairwise(ordered_node_ids):
        joining = _assertions_joining(database, repository, from_node, to_node)
        superseded = _superseded_assertions_joining(database, repository, from_node, to_node)
        pair_view = view(joining, mode)
        admitted_ids = set(pair_view.evidence_ids)
        mode_messages = {
            refusal.assertion_id: refusal.message for refusal in pair_view.refusals if refusal.assertion_id is not None
        }
        admitted = [assertion for assertion in joining if assertion.id in admitted_ids]
        non_admitted = sorted((a for a in joining if a.id not in admitted_ids), key=lambda a: a.id)

        if not admitted:
            if non_admitted:
                status = non_admitted[0].status
                reason = _mode_reason(non_admitted[0], mode, mode_messages)
            elif superseded:
                status = "superseded"
                reason = None
            else:
                status = None
                reason = None
            raise PathRefused(from_node, to_node, status, reason=reason)
        chosen = min(admitted, key=lambda assertion: assertion.id)
        relations.append(
            PathRelation(
                from_node=from_node,
                to_node=to_node,
                assertion_id=chosen.id,
                relation_family=chosen.predicate.relation_family,
            )
        )
        consulted.append(chosen)
        for extra in non_admitted:
            refused_expansions.append(
                RefusedExpansion(
                    from_node=from_node,
                    to_node=to_node,
                    status=extra.status,
                    reason=_mode_reason(extra, mode, mode_messages),
                )
            )
            excluded_for_digest.append((extra, extra.status))
        for retired in superseded:
            refused_expansions.append(
                RefusedExpansion(from_node=from_node, to_node=to_node, status="superseded")
            )
            excluded_for_digest.append((retired, "superseded"))

    citations, evidence_nodes = _citations_and_evidence_nodes(consulted)

    corpus_digest = corpus_revision_digest_of(consulted, excluded=excluded_for_digest)
    derivation_key = _derivation_key(tuple(ordered_node_ids), mode, title, corpus_digest, provenance_kind="CURATED")

    return Path(
        path_id=derivation_key,
        title=title,
        mode=mode,
        ordered_node_ids=tuple(ordered_node_ids),
        relations=tuple(relations),
        citations=citations,
        evidence_nodes=evidence_nodes,
        limits=PathLimits(mode=mode, hops=1, refused_expansions=tuple(refused_expansions)),
        corpus_revision_digest=corpus_digest,
        derivation_key=derivation_key,
        provenance_kind="CURATED",
        search_limits=PathLimits(mode=mode),
        frontier_reasons=(),
    )


def _assertions_touching_node(database: Database, repository: AssertionRepository, node_id: str) -> tuple[Assertion, ...]:
    """Every live assertion of any status whose participants name ``node_id``, read through one
    parameterised jsonb-containment query -- never a query string built from the id. A row another row's
    own ``supersedes`` names is retired, whatever its own ``status`` still says, and is never returned
    here (``_superseded_assertions_touching_node`` covers the retired half, generalising
    ``_assertions_joining``/``_superseded_assertions_joining`` from a caller-named pair to one node)."""
    with database.transaction() as cursor:
        cursor.execute(
            "select id from assertion where participants @> %(node)s::jsonb "
            "and not exists (select 1 from assertion s where s.supersedes = assertion.id)",
            {"node": Jsonb([{"entity_id": node_id}])},
        )
        ids = sorted(row[0] for row in cursor.fetchall())
    resolved = (repository.get(assertion_id) for assertion_id in ids)
    return tuple(assertion for assertion in resolved if assertion is not None)


def _superseded_assertions_touching_node(
    database: Database, repository: AssertionRepository, node_id: str
) -> tuple[Assertion, ...]:
    """The retired half of ``_assertions_touching_node``."""
    with database.transaction() as cursor:
        cursor.execute(
            "select id from assertion where participants @> %(node)s::jsonb "
            "and exists (select 1 from assertion s where s.supersedes = assertion.id)",
            {"node": Jsonb([{"entity_id": node_id}])},
        )
        ids = sorted(row[0] for row in cursor.fetchall())
    resolved = (repository.get(assertion_id) for assertion_id in ids)
    return tuple(assertion for assertion in resolved if assertion is not None)


_DEFAULT_DERIVE_HOPS = 6
_DEFAULT_DERIVE_MAX_NODES = 64


def derive_path(
    database: Database,
    seed_node_id: str,
    *,
    mode: EpistemicMode,
    target_node_id: str | None = None,
    limits: PathLimits | None = None,
    relation_ids: frozenset[str] | None = None,
    title: str,
) -> Path:
    """Read-only: every branch below only ever selects from ``assertion``, through
    ``AssertionRepository`` and one parameterised jsonb-containment query -- nothing here writes.

    A single breadth-first walk from ``seed_node_id`` over approved, mode-admitted relations: each
    visited node's own candidate neighbours are ordered by (lowest joining assertion id, neighbour id),
    so the walk -- and which node reaches which neighbour first -- is reproducible; ``limits.hops`` and
    ``limits.max_nodes`` bound how far it goes, each cap named on ``frontier_reasons`` when it bites.
    With ``target_node_id`` the walk stops the moment it reaches it, so the returned path is the first
    one this deterministic order finds; without one, the returned path runs to the deepest node the walk
    reached (ties broken by the lexicographically smallest node id at that depth) -- one walk answers
    both, frozen decision 4's own reason a plain BFS with lexicographic tie-breaks is sufficient here.
    ``limits=None`` composes the default bound at call time (``PathLimits.mode`` has no default of its
    own, so a literal default expression cannot name it before ``mode`` is known).

    ``relation_ids`` restricts the walk's whole universe and is additive: when ``None`` (the default)
    the walk consults every live row exactly as it always has, byte-identically for every existing
    caller; when given, a step may only choose among admitted relations whose assertion id the set
    carries -- the same lowest-id rule, applied inside the set, so a lower-id relation outside it is
    passed over without ever being read -- and a row whose id the set does not carry is never
    consulted at all: never chosen, never recorded as a refused expansion on either ledger, never
    folded into the digest. A seed with no admitted relation inside the set is refused by name as
    today's isolated seed (``"isolated"``); a target the walk never reaches inside the set is
    refused exactly the way ``build_path`` refuses an unjoined pair. The restriction binds nothing
    new into the path's key: the key already binds the relations the walk used, through the corpus
    revision digest over the chosen rows and the refused expansions that border them, so two
    restriction sets that settle on the same walk over the same corpus share one key by design.

    The seed carrying no admitted relation at all is refused by name (``PathRefused``, status
    ``"isolated"``); a seed the search never got to expand at all because its own hop or node budget was
    exhausted first is refused the same way but names the exhausted limit instead (``"hops"``/
    ``"max_nodes"``), carrying ``frontier_reasons`` on the refusal so the cap is never merely implied. A
    target equal to the seed is refused by name (``"too_short"``, the same status ``build_path`` uses for
    a degenerate input -- there is no relation for a node to have to itself). A named target the walk
    never reaches within the limits is refused the same way ``build_path`` refuses an unjoined pair, also
    carrying ``frontier_reasons`` when a cap bit along the way. Citations and evidence nodes come from the
    same shared helper ``build_path`` uses; ``limits.refused_expansions`` names, for the chosen walk's own
    consecutive pairs alone, every row that joined a pair but was not admitted (the same rule
    ``build_path`` applies); ``search_limits.refused_expansions`` is the wider ledger of every such row
    the whole search consulted, whether or not it ever bordered the chosen walk -- transparency over the
    exploration itself, never only over the path it settled on."""
    if limits is None:
        limits = PathLimits(mode=mode, hops=_DEFAULT_DERIVE_HOPS, max_nodes=_DEFAULT_DERIVE_MAX_NODES)
    elif limits.mode != mode:
        raise ValueError(
            f"derive_path refuses limits built for mode {limits.mode!r} under caller mode {mode!r}: "
            "a search never runs under a mode other than its own limits'"
        )
    if target_node_id is not None and target_node_id == seed_node_id:
        raise PathRefused(seed_node_id, target_node_id, "too_short")

    repository = AssertionRepository(database, CitationRepository(database))
    visited: set[str] = {seed_node_id}
    parent: dict[str, tuple[str, str]] = {}
    depth: dict[str, int] = {seed_node_id: 0}
    queue: list[str] = [seed_node_id]
    consulted_by_id: dict[str, Assertion] = {}
    seen_assertion_ids: set[str] = set()
    search_refused: list[RefusedExpansion] = []
    search_excluded_detail: list[tuple[Assertion, str, str | None]] = []
    hop_capped_count = 0
    node_capped_count = 0

    while queue:
        current = queue.pop(0)
        current_depth = depth[current]
        if current_depth >= limits.hops:
            hop_capped_count += 1
            continue

        touching = _assertions_touching_node(database, repository, current)
        if relation_ids is not None:
            # The caller's restriction is the walk's whole universe: a row whose id the set does
            # not carry was never a relation this walk could traverse, so it is not consulted at
            # all -- never chosen, never ledgered as a refused expansion, never digested -- exactly
            # as though the store did not hold it.
            touching = tuple(assertion for assertion in touching if assertion.id in relation_ids)
        pair_view = view(touching, mode)
        admitted_ids = set(pair_view.evidence_ids)
        mode_messages = {
            refusal.assertion_id: refusal.message for refusal in pair_view.refusals if refusal.assertion_id is not None
        }

        by_neighbour: dict[str, Assertion] = {}
        for assertion in touching:
            if assertion.id not in admitted_ids:
                if assertion.id in seen_assertion_ids:
                    continue
                seen_assertion_ids.add(assertion.id)
                reason = _mode_reason(assertion, mode, mode_messages)
                for participant in assertion.participants:
                    if participant.entity_id == current:
                        continue
                    search_refused.append(
                        RefusedExpansion(
                            from_node=current, to_node=participant.entity_id, status=assertion.status, reason=reason
                        )
                    )
                search_excluded_detail.append((assertion, assertion.status, reason))
                continue
            for participant in assertion.participants:
                neighbour = participant.entity_id
                if neighbour == current:
                    continue
                existing = by_neighbour.get(neighbour)
                if existing is None or assertion.id < existing.id:
                    by_neighbour[neighbour] = assertion

        retired_touching = _superseded_assertions_touching_node(database, repository, current)
        if relation_ids is not None:
            retired_touching = tuple(
                retired for retired in retired_touching if retired.id in relation_ids
            )
        for retired in retired_touching:
            if retired.id in seen_assertion_ids:
                continue
            seen_assertion_ids.add(retired.id)
            for participant in retired.participants:
                if participant.entity_id == current:
                    continue
                search_refused.append(
                    RefusedExpansion(from_node=current, to_node=participant.entity_id, status="superseded")
                )
            search_excluded_detail.append((retired, "superseded", None))

        target_found = False
        for neighbour in sorted(by_neighbour, key=lambda n: (by_neighbour[n].id, n)):
            assertion = by_neighbour[neighbour]
            consulted_by_id[assertion.id] = assertion
            if neighbour in visited:
                continue
            if limits.max_nodes is not None and len(visited) >= limits.max_nodes:
                node_capped_count += 1
                continue
            visited.add(neighbour)
            parent[neighbour] = (current, assertion.id)
            depth[neighbour] = current_depth + 1
            queue.append(neighbour)
            if target_node_id is not None and neighbour == target_node_id:
                target_found = True
                break
        if target_found:
            break

    frontier_reasons: list[str] = []
    if hop_capped_count:
        frontier_reasons.append(budget_reason("hops", limits.hops, hop_capped_count))
    if limits.max_nodes is not None and node_capped_count:
        frontier_reasons.append(budget_reason("max_nodes", limits.max_nodes, node_capped_count))

    if not parent:
        if hop_capped_count:
            raise PathRefused(seed_node_id, None, "hops", frontier_reasons=tuple(frontier_reasons))
        if node_capped_count:
            raise PathRefused(seed_node_id, None, "max_nodes", frontier_reasons=tuple(frontier_reasons))
        raise PathRefused(seed_node_id, None, "isolated")

    if target_node_id is not None:
        if target_node_id not in visited:
            raise PathRefused(seed_node_id, target_node_id, None, frontier_reasons=tuple(frontier_reasons))
        destination = target_node_id
    else:
        deepest = max(depth.values())
        destination = min(node for node, node_depth in depth.items() if node_depth == deepest)

    ordered_node_ids: list[str] = [destination]
    consulted: list[Assertion] = []
    cursor_node = destination
    while cursor_node != seed_node_id:
        parent_node, assertion_id = parent[cursor_node]
        consulted.append(consulted_by_id[assertion_id])
        ordered_node_ids.append(parent_node)
        cursor_node = parent_node
    ordered_node_ids.reverse()
    consulted.reverse()

    relations = tuple(
        PathRelation(
            from_node=from_node,
            to_node=to_node,
            assertion_id=assertion.id,
            relation_family=assertion.predicate.relation_family,
        )
        for (from_node, to_node), assertion in zip(pairwise(ordered_node_ids), consulted, strict=True)
    )
    ordered_pairs = tuple(pairwise(ordered_node_ids))
    chosen_pairs = set(ordered_pairs)
    # Named for the pair it borders by participant reach, not merely by the direction it was first
    # discovered under: a row naming every node of a later pair too (an n-ary correspondence, most
    # concretely) borders every pair it reaches, the same rule ``path_excluded_for_digest`` already
    # applies to the digest -- so the two never disagree on what the walk's own explanation covers.
    path_refused_expansions = tuple(
        RefusedExpansion(from_node=from_node, to_node=to_node, status=status, reason=reason)
        for from_node, to_node in ordered_pairs
        for assertion, status, reason in sorted(search_excluded_detail, key=lambda item: item[0].id)
        if {participant.entity_id for participant in assertion.participants} >= {from_node, to_node}
    )
    path_excluded_for_digest = [
        (assertion, status)
        for assertion, status, _reason in search_excluded_detail
        if any(
            {participant.entity_id for participant in assertion.participants} >= {from_node, to_node}
            for from_node, to_node in chosen_pairs
        )
    ]

    citations, evidence_nodes = _citations_and_evidence_nodes(consulted)
    corpus_digest = corpus_revision_digest_of(consulted, excluded=path_excluded_for_digest)
    derivation_key = _derivation_key(
        tuple(ordered_node_ids),
        mode,
        title,
        corpus_digest,
        provenance_kind="DERIVED",
        search_bounds=(limits.hops, limits.max_nodes),
    )

    return Path(
        path_id=derivation_key,
        title=title,
        mode=mode,
        ordered_node_ids=tuple(ordered_node_ids),
        relations=relations,
        citations=citations,
        evidence_nodes=evidence_nodes,
        limits=PathLimits(mode=mode, hops=1, refused_expansions=path_refused_expansions),
        corpus_revision_digest=corpus_digest,
        derivation_key=derivation_key,
        provenance_kind="DERIVED",
        search_limits=limits.model_copy(update={"refused_expansions": tuple(search_refused)}),
        frontier_reasons=tuple(frontier_reasons),
    )


def to_path_provenance(path: Path) -> str:
    """The path's own provenance kind (``"CURATED"`` or ``"DERIVED"``), for a later run record to carry
    -- never in the pinned ``holographic_path_reference_v1`` contract, which has no such field."""
    return path.provenance_kind


def to_holographic_path_reference(path: Path) -> dict:
    """Project ``path`` into the pinned ``holographic_path_reference_v1`` document shape.
    ``citations_ref`` is a content-bound reference over the path's own citations (the schema types it as
    a single string, never an array), and ``snapshot_ref`` is omitted -- no snapshot exists before
    CAP-019 produces one, and nothing here invents one."""
    return {
        "path_id": path.path_id,
        "title": path.title,
        "ordered_node_ids": list(path.ordered_node_ids),
        "citations_ref": content_hash({"citations": [locator.model_dump(mode="json") for locator in path.citations]}),
    }


def to_holographic_path(path: Path) -> HolographicPath:
    return HolographicPath(id=path.path_id, node_ids=path.ordered_node_ids)
