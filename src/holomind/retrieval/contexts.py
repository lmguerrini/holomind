"""``NodeContexts``: the canonical contexts a node actually has -- attested by approved, mode-admitted
assertions and canonical records, or shaped by the mathesis registries -- never inferred from a name or a
similarity score.

``resolve_contexts`` never walks a graph and never grounds a bridge: it names, for one node, the
registry-shaped families it belongs to, the sources its own admitted assertions cite, and the canonical
``Work``/``Tradition`` records it is related to (or is one of). A context class with nothing to report
names why -- ``reasons`` never leaves an empty class silently unexplained -- and a ``tradition.*``
participant absent from the canonical table is reported as unregistered and never counted, the same
refusal-by-name discipline ``retrieval.facets`` already keeps for a bridge with no ground.
"""

from __future__ import annotations

from collections.abc import Iterable

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from ..domain.epistemic import Assertion
from ..domain.identity import CanonicalId
from ..domain.vocabularies import EpistemicMode
from ..epistemic.bridges import _tradition_of
from ..epistemic.modes import view
from ..mathesis.registry import Registries
from ..persistence.database import Database
from ..persistence.repositories import AssertionRepository, CitationRepository

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

_NO_ASSERTION_REASON = "no approved assertion names this node"
_NO_SOURCE_REASON = "no citation admitted for this node resolves to a canonical source"
_MODE_WITHHELD_REASON_TEMPLATE = "approved assertions name this node, but mode {mode!r} admits none of them as evidence"
_NO_WORK_REASON = "no canonical work record relates to this node"
_NO_TRADITION_REASON = "no canonical tradition record relates to this node"
_NO_FAMILY_REASON = "registry-shaped id resolves no set"


class NodeContexts(BaseModel):
    """One node's own attested contexts, derived and regenerable -- never a ``CanonicalRecord``, and
    never invented: every id named here is either registry-shaped or actually attested by an approved,
    mode-admitted assertion or a canonical record."""

    model_config = _MODEL_CONFIG

    node_id: CanonicalId
    families: tuple[str, ...]
    sources: tuple[CanonicalId, ...]
    works: tuple[CanonicalId, ...]
    traditions: tuple[CanonicalId, ...]
    reasons: tuple[str, ...]


def _approved_assertions_naming(database: Database, node_id: str) -> tuple[Assertion, ...]:
    """Every approved, live assertion whose participants name ``node_id``, read one parameterised
    jsonb-containment query -- never a query string built from the id. A row another row's own
    ``supersedes`` names is retired, whatever its own ``status`` still says, and is never returned here."""
    repository = AssertionRepository(database, CitationRepository(database))
    with database.transaction() as cursor:
        cursor.execute(
            "select id from assertion where status = 'approved' and participants @> %(participant)s::jsonb "
            "and not exists (select 1 from assertion s where s.supersedes = assertion.id)",
            {"participant": Jsonb([{"entity_id": node_id}])},
        )
        ids = sorted(row[0] for row in cursor.fetchall())
    resolved = (repository.get(assertion_id) for assertion_id in ids)
    return tuple(assertion for assertion in resolved if assertion is not None)


def _source_id_of(database: Database, manifestation_id: str) -> str | None:
    """The registry ``source_record`` id a ``manifestation_record`` row names, or ``None`` when
    ``manifestation_id`` names a CDM ``digital_manifestation`` instead (no source concept applies there)
    or names no manifestation at all -- never guessed at either way."""
    with database.transaction() as cursor:
        cursor.execute("select source_id from manifestation_record where id = %s", (manifestation_id,))
        row = cursor.fetchone()
    return row[0] if row is not None and row[0] is not None else None


def _canonical_row_exists(database: Database, table: str, record_id: str) -> bool:
    """Whether ``record_id`` names a live row of ``table`` (``work`` or ``tradition``): ``table`` is
    always one of these two literals, never caller-supplied text, so the query stays a fixed string."""
    with database.transaction() as cursor:
        cursor.execute(f"select exists(select 1 from {table} where id = %s)", (record_id,))
        (exists,) = cursor.fetchone()
    return bool(exists)


def _families_of(node_id: str, registries: Registries | None) -> tuple[str, ...]:
    families: set[str] = set()
    tradition = _tradition_of(node_id)
    if tradition is not None:
        families.add(tradition)
    if registries is not None:
        for entry in registries.primitives:
            if entry.id == node_id:
                families.add(entry.primitive_set)
        for entry in registries.operators:
            if entry.id == node_id:
                families.add(entry.operator_set)
    return tuple(sorted(families))


def identity_context_of(entity_id: str, registries: Registries | None = None) -> frozenset[str]:
    """One entity id's own identity context: its registry family (or families, when ``registries`` maps
    it into more than one primitive/operator set) when it is ``hm.primitive.*``/``hm.operator.*`` shaped,
    exactly as ``_families_of`` already resolves it -- or, for every other id (``work.*``, ``tradition.*``,
    ``concept.*`` or any other shape), the id itself. Never a guessed family: an id this shape does not
    resolve names only itself, never nothing."""
    families = _families_of(entity_id, registries)
    if families:
        return frozenset(families)
    return frozenset({entity_id})


def identity_contexts_of(entity_ids: Iterable[str], registries: Registries | None = None) -> frozenset[str]:
    """The union of ``identity_context_of`` over ``entity_ids`` -- a wider reading than
    ``epistemic.bridges.traditions_of`` (registry-shaped ids only), naming a ``Work``/``Tradition``-shaped
    id as its own context too. Shared by ``retrieval.facets`` to gate and classify a cross-domain bridge
    reaching a canonical record, never a registry family alone."""
    contexts: set[str] = set()
    for entity_id in entity_ids:
        contexts |= identity_context_of(entity_id, registries)
    return frozenset(contexts)


def _related_records(
    database: Database, node_id: str, admitted: Iterable[Assertion], *, prefix: str, table: str
) -> tuple[tuple[CanonicalId, ...], tuple[str, ...]]:
    """Every ``prefix``-shaped participant id co-occurring with ``node_id`` in ``admitted`` that names a
    live row of ``table``, plus ``node_id`` itself when it names one too; a ``prefix``-shaped id absent
    from ``table`` is reported as unregistered and never counted."""
    related: set[str] = set()
    unregistered_reasons: list[str] = []
    candidate_ids: set[str] = set()
    for assertion in admitted:
        for participant in assertion.participants:
            if participant.entity_id.startswith(prefix) and participant.entity_id != node_id:
                candidate_ids.add(participant.entity_id)
    for candidate_id in sorted(candidate_ids):
        if _canonical_row_exists(database, table, candidate_id):
            related.add(candidate_id)
        else:
            unregistered_reasons.append(f"{candidate_id}: unregistered, no canonical {table} record names it")
    if _canonical_row_exists(database, table, node_id):
        related.add(node_id)
    return tuple(sorted(related)), tuple(unregistered_reasons)


def resolve_contexts(
    database: Database, node_id: str, *, mode: EpistemicMode, registries: Registries | None = None
) -> NodeContexts:
    """Read-only: every branch below only ever selects from ``assertion``, ``manifestation_record``,
    ``work`` and ``tradition``, through parameterised queries -- nothing here writes, and nothing here
    invents a context an admitted assertion or a canonical record does not itself attest."""
    reasons: list[str] = []

    families = _families_of(node_id, registries)
    if not families:
        reasons.append(_NO_FAMILY_REASON)

    touching = _approved_assertions_naming(database, node_id)
    admitted_ids = set(view(touching, mode).evidence_ids)
    admitted = tuple(assertion for assertion in touching if assertion.id in admitted_ids)

    if not touching:
        reasons.append(_NO_ASSERTION_REASON)
        sources: tuple[str, ...] = ()
    elif not admitted:
        # Approved rows do name this node; the mode's own view is what narrowed them to nothing, so
        # the reason must say that -- ``_NO_ASSERTION_REASON`` would claim no such row exists at all.
        reasons.append(_MODE_WITHHELD_REASON_TEMPLATE.format(mode=mode))
        sources = ()
    else:
        manifestation_ids = sorted(
            {citation.manifestation_id for assertion in admitted for citation in assertion.evidence}
        )
        source_ids = {
            source_id
            for source_id in (_source_id_of(database, manifestation_id) for manifestation_id in manifestation_ids)
            if source_id is not None
        }
        sources = tuple(sorted(source_ids))
        if not sources:
            reasons.append(_NO_SOURCE_REASON)

    works, work_unregistered = _related_records(database, node_id, admitted, prefix="work.", table="work")
    traditions, tradition_unregistered = _related_records(
        database, node_id, admitted, prefix="tradition.", table="tradition"
    )
    reasons.extend(work_unregistered)
    reasons.extend(tradition_unregistered)
    if not works:
        reasons.append(_NO_WORK_REASON)
    if not traditions:
        reasons.append(_NO_TRADITION_REASON)

    return NodeContexts(
        node_id=node_id,
        families=families,
        sources=sources,
        works=works,
        traditions=traditions,
        reasons=tuple(reasons),
    )
