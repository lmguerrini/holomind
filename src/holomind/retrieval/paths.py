"""``Path``: an ordered walk over canonical nodes, joined only by approved relations under one mode.

``build_path`` refuses ``ordered_node_ids`` naming fewer than two nodes, or any consecutive pair of
identical node ids, by name and before any SQL is sent -- there is no walk to take and no relation could
ever join a node to itself without inventing one. Every remaining consecutive pair is then verified
through an approved assertion admitted by ``epistemic.modes.view`` under the caller's mode; a pair joined
by no such assertion -- whether none exists at all, or only a non-approved or mode-excluded row does --
is refused by name (``PathRefused``), never bridged by similarity or by an unapproved relation. When several admitted
assertions join one pair, the lowest assertion id is chosen (frozen decision), and every other row that
joined the pair but was not admitted is recorded on ``limits.refused_expansions``, named with its own
status -- transparency, never a silent drop. Citations and evidence nodes come from the chosen
assertions' own evidence alone; no citation id is ever invented.

``Path`` is derived and regenerable, never a ``CanonicalRecord`` and never persisted (see the structural
test); ``to_holographic_path_reference`` projects it to the pinned ``holographic_path_reference_v1``
contract shape, and ``to_holographic_path`` to the untouched domain shell.
"""

from __future__ import annotations

from itertools import pairwise

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from ..domain.application import HolographicPath
from ..domain.epistemic import Assertion
from ..domain.identity import CanonicalId, Sha256, content_hash
from ..domain.vocabularies import AssertionStatus, EpistemicMode, GraphRelationFamily
from ..epistemic.modes import view
from ..persistence.database import Database
from ..persistence.repositories import AssertionRepository, CitationRepository
from ..provenance.locator import Locator
from .facets import corpus_revision_digest_of

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

_COMPUTATION_VERSION = "path-v1"


class PathRelation(BaseModel):
    """One consecutive pair's chosen approved relation."""

    model_config = _MODEL_CONFIG

    from_node: CanonicalId
    to_node: CanonicalId
    assertion_id: CanonicalId
    relation_family: GraphRelationFamily


class RefusedExpansion(BaseModel):
    """A row joining a consecutive pair that was not admitted as the pair's relation, named with the
    status it actually carried -- never silently dropped."""

    model_config = _MODEL_CONFIG

    from_node: CanonicalId
    to_node: CanonicalId
    status: AssertionStatus


class PathLimits(BaseModel):
    """A path's own declared limits: the mode it was built under, its fixed hop budget of one
    (consecutive pairs only, never a multi-hop bridge between named nodes), and every refused
    expansion encountered while choosing each pair's relation."""

    model_config = _MODEL_CONFIG

    mode: EpistemicMode
    hops: int = 1
    refused_expansions: tuple[RefusedExpansion, ...] = ()


class Path(BaseModel):
    """A derived, regenerable ordered walk; never a ``CanonicalRecord`` and never persisted (no
    repository accepts one -- see the structural test)."""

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


class PathRefused(Exception):
    """A consecutive pair with no admitted approved relation, or a degenerate ``ordered_node_ids`` input
    refused before any SQL is ever sent: ``status`` names what the only joining row(s) actually carried,
    is ``None`` when no row joins the pair at all, or names the input defect itself (``"too_short"`` for
    fewer than two nodes, ``"repeated_node"`` for a consecutive pair of identical node ids)."""

    def __init__(self, from_node: str | None, to_node: str | None, status: str | None) -> None:
        if status == "too_short":
            detail = "ordered_node_ids must name at least two nodes"
        elif status == "repeated_node":
            detail = f"{from_node!r} repeats itself as the next node in the path"
        elif status is None:
            detail = f"no relation joins {from_node!r} and {to_node!r}"
        else:
            detail = f"{from_node!r} and {to_node!r} are joined only by a {status!r} row, never an approved relation"
        super().__init__(detail)
        self.from_node = from_node
        self.to_node = to_node
        self.status = status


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


def _derivation_key(ordered_node_ids: tuple[str, ...], mode: str, title: str, corpus_digest: str) -> str:
    return content_hash(
        {
            "ordered_node_ids": list(ordered_node_ids),
            "mode": mode,
            "title": title,
            "corpus_revision_digest": corpus_digest,
            "computation_version": _COMPUTATION_VERSION,
        }
    )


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
    for from_node, to_node in pairwise(ordered_node_ids):
        joining = _assertions_joining(database, repository, from_node, to_node)
        superseded = _superseded_assertions_joining(database, repository, from_node, to_node)
        admitted_ids = set(view(joining, mode).evidence_ids)
        admitted = [assertion for assertion in joining if assertion.id in admitted_ids]
        non_admitted = sorted((a for a in joining if a.id not in admitted_ids), key=lambda a: a.id)
        if not admitted:
            if non_admitted:
                status = non_admitted[0].status
            elif superseded:
                status = "superseded"
            else:
                status = None
            raise PathRefused(from_node, to_node, status)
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
            refused_expansions.append(RefusedExpansion(from_node=from_node, to_node=to_node, status=extra.status))
        for retired in superseded:
            refused_expansions.append(
                RefusedExpansion(from_node=from_node, to_node=to_node, status="superseded")
            )

    citations: list[Locator] = []
    for assertion in consulted:
        for citation in sorted(assertion.evidence, key=lambda citation: citation.id):
            citations.append(Locator.from_citation(citation))
    evidence_nodes = tuple(sorted({locator.manifestation_id for locator in citations}))

    corpus_digest = corpus_revision_digest_of(consulted)
    derivation_key = _derivation_key(tuple(ordered_node_ids), mode, title, corpus_digest)

    return Path(
        path_id=derivation_key,
        title=title,
        mode=mode,
        ordered_node_ids=tuple(ordered_node_ids),
        relations=tuple(relations),
        citations=tuple(citations),
        evidence_nodes=evidence_nodes,
        limits=PathLimits(mode=mode, hops=1, refused_expansions=tuple(refused_expansions)),
        corpus_revision_digest=corpus_digest,
        derivation_key=derivation_key,
    )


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
