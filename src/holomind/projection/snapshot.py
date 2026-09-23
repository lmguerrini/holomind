"""The static ``GraphSnapshotV1`` projector: a read-only, deterministic rebuild from the canonical
PostgreSQL tables, through the repositories and the epistemic/retrieval/mathesis machinery those layers
already expose, into a public-safe document the pinned HoloContracts schema and verifier accept.

Public safety is enforced here, by construction, before a single field is written into the document:
evidence travels only when the citation itself is marked for public export *and* is shaped the way the
pinned schema's own allowlists require (a rights class and licence id the public build accepts, an
attribution when the licence demands one), and only when the assertion it supports is itself marked for
public export. Everything else is left out and counted -- once for the assertion, once for each citation
that kept it out -- into ``provenance.omitted_private_evidence_count``. Nothing here ever queries a
private fact only to redact it afterwards: a fact this module never reads for its own sake is never in
the document to begin with, and a fact it does read but cannot export is dropped before the document is
built, not after.

The document is a pure function of the canonical state this run actually reads, the resolved mode, the
requested seeds, lenses and paths, and the caller's own ``layout_seed`` -- two runs over the same
inputs produce byte-identical output, in any process, under any hash seed. Nothing here writes to the
canon: every branch below only ever selects.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..domain.epistemic import Assertion, EpistemicAxes
from ..domain.identity import CanonicalId, Rfc3339, SafeUrlOrId, Sha256, content_hash
from ..domain.vocabularies import (
    LICENCE_ID_PUBLIC_BUILD_ALLOWLIST,
    PRODUCER_KIND,
    RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST,
    EpistemicMode,
    LicenceId,
    RightsClass,
)
from ..epistemic.modes import resolve_mode
from ..mathesis.lens_runtime import (
    ExecutionEngine,
    LensPlanner,
    LensProjection,
    PolicyValidator,
    registries_digest_of,
)
from ..mathesis.registry import Registries, load_registries
from ..persistence.database import REPOSITORY_ROOT, Database
from ..persistence.repositories import AssertionRepository, CitationRepository
from ..retrieval.contexts import _canonical_row_exists, _families_of, _source_id_of
from ..retrieval.facets import CrossDomainFacet, FacetBudget, FacetBundle, compute_facet_bundle, expand_bundle
from ..retrieval.paths import Path as RetrievedPath
from ..retrieval.paths import PathLimits, PathRefused, build_path, derive_path
from .layout import overview_camera, seeded_positions

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")

GENERATOR_VERSION = "holomind-graph-snapshot-projector-1"
SCHEMA_VERSION = "1.0"

_AXIS_NAMES: tuple[str, ...] = tuple(EpistemicAxes.model_fields)
_AXIS_RANK: dict[str, int] = {"UNKNOWN": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}
_AXIS_RANK_VALUE: dict[int, str] = {rank: value for value, rank in _AXIS_RANK.items()}
_LENS_RELEVANCE_WEIGHT: dict[str, float] = {"HIGH": 1.0, "MEDIUM": 0.66, "LOW": 0.33, "UNKNOWN": 0.0}
_QUOTED_SPAN_MAX_CHARS = 280

# The kind a derived lens result node carries, by the lens that produced it: Lullian chambers and Yi
# Jing figures are drawn (never numeric), the Pythagorean lens produces a ratio, and the Bruno lens
# produces an address into a memory wheel -- a state, never a number either.
_RESULT_NODE_KIND_BY_LENS: dict[str, str] = {
    "hm.lens.pythagorean-harmony": "ratio",
    "hm.lens.lullian-combinatory": "figure",
    "hm.lens.yijing-transformation": "figure",
    "hm.lens.brunian-memory": "state",
}

# The node kind read from the shape of an id alone -- never a guess, never a canon lookup this module
# does not otherwise already need: every registry-shaped and canonically-tabled prefix this codebase
# actually mints, longest/most specific first where two could otherwise both match.
_ID_PREFIX_KIND: tuple[tuple[str, str], ...] = (
    ("hm.primitive.", "primitive"),
    ("hm.operator.", "operator"),
    ("hm.topology.", "topology"),
    ("hm.lens.", "lens"),
    ("work.", "work"),
    ("author.", "author"),
    ("tradition.", "tradition"),
    ("edition.", "edition"),
    ("concept.", "concept"),
    ("symbol.", "symbol"),
    ("domain.", "domain"),
)


def _node_kind(node_id: str) -> str:
    for prefix, kind in _ID_PREFIX_KIND:
        if node_id.startswith(prefix):
            return kind
    return "UNKNOWN"


# ---------------------------------------------------------------------------------------------------
# The contract's own canonicalisation, replicated exactly (never imported from the pinned checkout's
# test tooling, which is not part of the installed package): sorted keys, compact separators, non-ASCII
# left unescaped, an integral float written as a plain integer. `tools/verify_snapshot.py::digest_check`
# recomputes `provenance.digest` this same way; a divergent canonicalisation here would make every
# snapshot this module produces fail that recomputation.
# ---------------------------------------------------------------------------------------------------


def _canonicalize(value: object) -> object:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {key: _canonicalize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_canonicalize(item) for item in value]
    return value


def _canonical_json(value: object) -> str:
    return json.dumps(_canonicalize(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


def document_digest(document: Mapping[str, object]) -> str:
    """The digest `provenance.digest` must carry: a sha256 over the canonical JSON of `document` with
    `provenance.digest` itself removed first. Exposed so a test can recompute it the same way the
    pinned verifier's own `digest_check` does, over a document this module actually produced."""
    payload = json.loads(json.dumps(document))
    del payload["provenance"]["digest"]
    return _sha256_hex(_canonical_json(payload))


class ProjectionBudgets(BaseModel):
    """Every cap this projection may hit, named up front so a truncation is always a declared budget
    doing its job, never a surprise. ``expansion_layers`` is the number of progressive
    ``expand_bundle`` rounds run from each seed (frozen floor of two, per the representative-graph
    requirement); ``max_expansions_per_layer`` is how many of a layer's own frontier nodes may each be
    expanded within that one layer (never a ceiling shared across every layer the way a single running
    call count would conflate a layer with a call); ``max_nodes``/``max_relations`` bound the exported
    document as a whole; the ``facet_max_*`` pair is forwarded to the retrieval layer's own per-bundle
    budget; ``derive_*`` are the defaults a ``DERIVED`` path spec falls back to when it names no bound of
    its own."""

    model_config = _MODEL_CONFIG

    expansion_layers: int = Field(default=2, ge=2)
    max_expansions_per_layer: int = Field(default=8, ge=1)
    max_nodes: int = Field(default=500, ge=1)
    max_relations: int = Field(default=1000, ge=1)
    max_results_per_lens: int = Field(default=20, ge=1)
    facet_max_relations: int = Field(default=64, ge=1)
    facet_max_facets: int = Field(default=8, ge=1)
    derive_hops: int = Field(default=6, ge=1)
    derive_max_nodes: int = Field(default=64, ge=1)


class PathSpec(BaseModel):
    """One requested path: ``CURATED`` names its own ``node_ids`` end to end (``build_path``);
    ``DERIVED`` names a ``seed_node_id`` and an optional ``target_node_id`` (``derive_path``), with an
    optional ``hops``/``max_nodes`` search bound of its own -- absent, the run's own
    ``ProjectionBudgets.derive_hops``/``derive_max_nodes`` apply."""

    model_config = _MODEL_CONFIG

    kind: Literal["CURATED", "DERIVED"]
    title: str = Field(min_length=1)
    node_ids: tuple[str, ...] = ()
    seed_node_id: str | None = None
    target_node_id: str | None = None
    hops: int | None = Field(default=None, ge=1)
    max_nodes: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _shape_matches_kind(self) -> PathSpec:
        if self.kind == "CURATED" and len(self.node_ids) < 2:
            raise ValueError("a CURATED path spec names ordered_node_ids of at least two nodes")
        if self.kind == "DERIVED" and not self.seed_node_id:
            raise ValueError("a DERIVED path spec names a seed_node_id")
        return self


@dataclass(frozen=True)
class ProjectionResult:
    """The three artifacts one projection run produces: the ``GraphSnapshotV1`` document itself, the
    regenerable run record beside it, and the ``GraphSnapshotReferenceV1`` projection of the document."""

    document: dict
    run_record: dict
    reference: dict


def _axis_max(values: Sequence[str]) -> str:
    if not values:
        return "UNKNOWN"
    return _AXIS_RANK_VALUE[max(_AXIS_RANK[value] for value in values)]


def _node_epistemic(assertions_naming: Sequence[Assertion]) -> dict[str, object]:
    """``status``/``epistemic_axes`` for one node, derived only from the exportable, admitted
    assertions this run actually names it in -- never from a private fact the document never carries."""
    if not assertions_naming:
        return {"status": "synthetic_or_design_hypothesis", "epistemic_axes": dict.fromkeys(_AXIS_NAMES, "UNKNOWN")}
    groundings = {assertion.grounding_mode for assertion in assertions_naming}
    if groundings <= {"primary_text", "formal_computation"}:
        status = "verified_primary"
    elif groundings <= {"academic"}:
        status = "verified_secondary"
    else:
        status = "synthetic_or_design_hypothesis"
    axes = {
        axis: _axis_max([getattr(assertion.axes, axis) for assertion in assertions_naming]) for axis in _AXIS_NAMES
    }
    return {"status": status, "epistemic_axes": axes}


# A leading path-like prefix in any string field of a public export authorisation entry -- the same
# shapes the domain's own SafeUrlOrId pattern refuses, checked here across every field of an entry, not
# only the ones already typed that way, so a local filesystem path can never enter this tracked file.
_PATH_SHAPE_PATTERN = re.compile(r"^(?:[~/\\]|[A-Za-z]:|[Ff][Ii][Ll][Ee]:)")


class ExportAuthorisation(BaseModel):
    """One project-authorised public-export permission: a manifestation the ordinary admission chain
    itself never marks exportable, named by its own id and the exact bytes (``sha256``) the
    authorisation covers -- never by a looser match. ``authorisation_basis`` states why the project
    granted it; ``authorised_by`` names who."""

    model_config = _MODEL_CONFIG

    manifestation_id: CanonicalId
    sha256: Sha256
    rights_class: RightsClass
    licence_id: LicenceId
    rights_statement: str = Field(min_length=1)
    rights_evidence: SafeUrlOrId
    authorisation_basis: str = Field(min_length=1)
    authorised_by: str = Field(min_length=1)
    recorded_at: Rfc3339


def load_public_export_authorisations(root: Path) -> tuple[ExportAuthorisation, ...]:
    """The tracked, public-safe registry of project-authorised export permissions
    (``fixtures/registry/public_export_authorisations.json``): entries this projector consults when a
    manifestation's own admission chain does not itself mark it exportable. Refuses, by name, before
    returning anything: a file that cannot be read as the declared format, a malformed entry, a
    duplicate manifestation id, a rights class or licence id outside the pinned schema's own
    public-build allowlists, and a path-shaped value in any field of any entry."""
    path = Path(root) / "fixtures" / "registry" / "public_export_authorisations.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"public export authorisation registry cannot be read: {path}") from error
    if not isinstance(raw, dict) or raw.get("format") != "public_export_authorisations_v1":
        raise ValueError("public export authorisation registry carries an unrecognised format")
    entries_raw = raw.get("entries")
    if not isinstance(entries_raw, list):
        raise TypeError("public export authorisation registry entries must be a JSON array")

    entries: list[ExportAuthorisation] = []
    seen: set[str] = set()
    for item in entries_raw:
        if not isinstance(item, dict):
            raise TypeError("public export authorisation entry must be a JSON object")
        for key, value in item.items():
            if isinstance(value, str) and _PATH_SHAPE_PATTERN.match(value):
                raise ValueError(f"public export authorisation entry carries a path-shaped {key}: {value!r}")
        try:
            entry = ExportAuthorisation.model_validate(item, strict=False)
        except ValidationError as error:
            raise ValueError(f"public export authorisation entry is malformed: {error}") from error
        if entry.rights_class not in RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST:
            raise ValueError(
                f"public export authorisation entry {entry.manifestation_id!r} names a rights class "
                f"outside the public-build allowlist: {entry.rights_class!r}"
            )
        if entry.licence_id not in LICENCE_ID_PUBLIC_BUILD_ALLOWLIST:
            raise ValueError(
                f"public export authorisation entry {entry.manifestation_id!r} names a licence id "
                f"outside the public-build allowlist: {entry.licence_id!r}"
            )
        if entry.manifestation_id in seen:
            raise ValueError(f"public export authorisation registry has a duplicate manifestation id: {entry.manifestation_id}")
        seen.add(entry.manifestation_id)
        entries.append(entry)
    return tuple(entries)


_MANIFESTATION_CHAIN_WALK_BOUND = 1000


def _find_manifestation_table(cursor, manifestation_id: str) -> str | None:
    """Which live table -- if either -- holds ``manifestation_id``: the CDM ``digital_manifestation``
    table or the registry's ``manifestation_record``. A citation may name either; both are append-only
    and both carry their own ``supersedes`` chain, walked identically once the table is known."""
    cursor.execute("select exists(select 1 from digital_manifestation where id = %s)", (manifestation_id,))
    if cursor.fetchone()[0]:
        return "digital_manifestation"
    cursor.execute("select exists(select 1 from manifestation_record where id = %s)", (manifestation_id,))
    if cursor.fetchone()[0]:
        return "manifestation_record"
    return None


def _manifestation_facts(cursor, table: str, manifestation_id: str) -> dict[str, object] | None:
    """``sha256``/``public_export_allowed``/``rights_class``/``licence_id``/``rights_statement`` of one
    row of ``table``, or ``None`` when no row of that table carries ``manifestation_id``."""
    if table == "digital_manifestation":
        cursor.execute(
            "select sha256, public_export_allowed, rights_class, licence_id, rights_statement "
            "from digital_manifestation where id = %s",
            (manifestation_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return {
            "sha256": row[0],
            "public_export_allowed": row[1],
            "rights_class": row[2],
            "licence_id": row[3],
            "rights_statement": row[4],
        }
    cursor.execute("select sha256, record from manifestation_record where id = %s", (manifestation_id,))
    row = cursor.fetchone()
    if row is None:
        return None
    record = row[1] if isinstance(row[1], Mapping) else {}
    return {
        "sha256": row[0],
        "public_export_allowed": record.get("public_export_allowed"),
        "rights_class": record.get("rights_class"),
        "licence_id": record.get("licence_id"),
        "rights_statement": record.get("rights_statement"),
    }


def _live_manifestation_head_id(cursor, table: str, manifestation_id: str) -> str:
    """The live head of ``manifestation_id``'s own supersession chain within ``table``: repeatedly the
    row whose own ``supersedes`` names the current id, until no row does. The registry is append-only,
    so this walk terminates; a chain this walk cannot finish within a generous bound, or one that
    revisits an id, is a defect of the store, refused by name rather than looped over forever."""
    current = manifestation_id
    seen = {current}
    for _ in range(_MANIFESTATION_CHAIN_WALK_BOUND):
        cursor.execute(f"select id from {table} where supersedes = %s", (current,))
        row = cursor.fetchone()
        if row is None:
            return current
        if row[0] in seen:
            raise ValueError(f"manifestation supersession chain from {manifestation_id!r} contains a cycle")
        seen.add(row[0])
        current = row[0]
    raise ValueError(f"manifestation supersession chain from {manifestation_id!r} exceeds the walk bound")


def _rights_shape_ok(rights_class: object, licence_id: object, rights_statement: object) -> bool:
    """The pinned schema's own public-build allowlist check, shared by the chain-resolved head and a
    project-authorised entry alike: a rights class and licence id the public build admits, and, when
    the licence itself demands one (``cc_by``, ``cc_by_sa``), a non-empty attribution."""
    if rights_class not in RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST:
        return False
    if licence_id not in LICENCE_ID_PUBLIC_BUILD_ALLOWLIST:
        return False
    return not (licence_id in ("cc_by", "cc_by_sa") and not rights_statement)


def _live_manifestation_head(database: Database, manifestation_id: str) -> dict[str, object] | None:
    """The live head of ``manifestation_id``'s own supersession chain together with the head's own
    facts -- a read-only walk, and never an export decision: whatever the head's export flag or
    rights reading is, this walk reports it, so a caller asking only "what does the live head say
    this manifestation's rights are" (the specification producer's protected-span guard) and a
    caller asking "what may the public build export under" (``_resolve_export_head`` below) read the
    one walk, never two. A citation may name either live table -- the CDM ``digital_manifestation``
    row or the registry's ``manifestation_record`` -- and both are append-only and carry their own
    ``supersedes`` chain, walked identically once the table is known. ``cited_sha256`` carries the
    bytes of the row the id itself names, so the export decision can compare the head's bytes
    against the cited ones; ``None`` when neither table holds the id at all -- a dangling
    manifestation id resolves no head, and no reading of its rights exists."""
    with database.transaction() as cursor:
        table = _find_manifestation_table(cursor, manifestation_id)
        original = _manifestation_facts(cursor, table, manifestation_id) if table is not None else None
        head = None
        head_id = manifestation_id
        if table is not None and original is not None:
            head_id = _live_manifestation_head_id(cursor, table, manifestation_id)
            head = original if head_id == manifestation_id else _manifestation_facts(cursor, table, head_id)

    if original is None or head is None:
        return None
    return {
        "manifestation_id": head_id,
        "cited_sha256": original["sha256"],
        "sha256": head["sha256"],
        "public_export_allowed": head["public_export_allowed"],
        "rights_class": head["rights_class"],
        "licence_id": head["licence_id"],
        "rights_statement": head["rights_statement"],
    }


def _resolve_export_head(
    database: Database, manifestation_id: str, authorisations: Mapping[str, ExportAuthorisation]
) -> dict[str, object] | None:
    """The public-exportable facts a citation naming ``manifestation_id`` may actually export under,
    read fresh from the store every time, never from a citation's own possibly-stale mirror of what a
    manifestation allowed when the citation was recorded. The supersession walk itself is
    ``_live_manifestation_head``'s, shared with every other reader of a live head; this function is
    the export decision over the walk's answer, by two independent routes, either sufficient:

    1. The live head the walk resolved, when its own ``sha256`` still matches the cited bytes and its
       own flag allows export.
    2. A project-authorised entry of the tracked public-export registry naming this exact manifestation
       id and the same ``sha256`` the store actually holds under it -- for a manifestation the ordinary
       admission chain itself never marks exportable.

    Either route still requires the pinned schema's own public-build allowlists (see
    ``_rights_shape_ok``); ``None`` when neither route succeeds, and the citation naming
    ``manifestation_id`` must be refused outright."""
    head = _live_manifestation_head(database, manifestation_id)
    if head is None:
        return None

    if (
        head["sha256"] == head["cited_sha256"]
        and head["public_export_allowed"]
        and _rights_shape_ok(head["rights_class"], head["licence_id"], head["rights_statement"])
    ):
        return {
            "manifestation_id": head["manifestation_id"],
            "rights_class": head["rights_class"],
            "licence_id": head["licence_id"],
            "rights_statement": head["rights_statement"],
        }

    entry = authorisations.get(manifestation_id)
    if (
        entry is not None
        and entry.sha256 == head["cited_sha256"]
        and _rights_shape_ok(entry.rights_class, entry.licence_id, entry.rights_statement)
    ):
        return {
            "manifestation_id": manifestation_id,
            "rights_class": entry.rights_class,
            "licence_id": entry.licence_id,
            "rights_statement": entry.rights_statement,
        }
    return None


def _exportable_citation_heads(
    database: Database, assertion: Assertion, authorisations: Mapping[str, ExportAuthorisation]
) -> dict[str, dict[str, object]]:
    """Every citation of ``assertion`` this run may actually export, mapped to the public-exportable
    facts of its own manifestation (see ``_resolve_export_head``) -- never to the manifestation id the
    citation happens to name, once a live successor exists for it."""
    heads: dict[str, dict[str, object]] = {}
    for citation in sorted(assertion.evidence, key=lambda citation: citation.id):
        head = _resolve_export_head(database, citation.manifestation_id, authorisations)
        if head is not None:
            heads[citation.id] = head
    return heads


def _is_assertion_exportable(
    database: Database, assertion: Assertion, authorisations: Mapping[str, ExportAuthorisation]
) -> bool:
    """An assertion is exportable only as the live head of its own lineage (already guaranteed by the
    canonical queries this projector reads through -- see the retrieval layer) with ``visibility``
    admitted for public reading and its own export flag set, and only when at least one of its own
    citations resolves to a live, public-exportable manifestation head."""
    return (
        assertion.visibility == "public_allowed"
        and assertion.public_export_allowed
        and bool(_exportable_citation_heads(database, assertion, authorisations))
    )


def _public_locator(citation) -> dict[str, object]:
    """The public-safe locator for one citation: the quoted span truncated to at most 280 UTF-8 bytes
    without splitting a multi-byte code point, and ``end_byte`` narrowed to match the truncated span's
    own byte length exactly, so the exported range and the exported text never disagree (the pinned
    verifier's own byte-range check compares them). ``start_byte`` is never moved: a truncated span is
    always a shorter prefix of the same passage, read from the same start."""
    text = citation.quoted_text
    encoded = text.encode("utf-8")
    if len(text) > _QUOTED_SPAN_MAX_CHARS or len(encoded) > _QUOTED_SPAN_MAX_CHARS:
        encoded = encoded[:_QUOTED_SPAN_MAX_CHARS]
        text = encoded.decode("utf-8", errors="ignore")
        encoded = text.encode("utf-8")
    end_byte = citation.start_byte + len(encoded)
    return {
        "kind": "byte_range",
        "content_digest": citation.content_digest,
        "start_byte": citation.start_byte,
        "end_byte": end_byte,
        "quoted_span": text,
    }


def _source_reference(citation, head: dict[str, object]) -> dict[str, object]:
    """The public-safe projection of ``citation``: the passage's own locator fields travel from the
    citation itself, but the manifestation id and every rights field travel from ``head`` -- the live,
    public-exportable facts ``_resolve_export_head`` actually resolved, which may name a later,
    superseding manifestation id than the one the citation was originally recorded against."""
    entry: dict[str, object] = {
        "id": citation.id,
        "work": citation.work,
        "edition": citation.edition,
        "manifestation_id": head["manifestation_id"],
        "language": citation.language,
        "locator": _public_locator(citation),
        "rights_class": head["rights_class"],
        "licence_id": head["licence_id"],
        "public_export_allowed": True,
    }
    if head["licence_id"] in ("cc_by", "cc_by_sa"):
        entry["attribution"] = head["rights_statement"]
    return entry


def _assertion_document(assertion: Assertion, evidence_ids: Sequence[str]) -> dict[str, object]:
    entry: dict[str, object] = {
        "id": assertion.id,
        "statement": assertion.statement,
        "claim_type": assertion.claim_type,
        "grounding_mode": assertion.grounding_mode,
        "reading_layer": assertion.reading_layer,
        "epistemic_axes": assertion.axes.model_dump(mode="json"),
        "evidence": list(evidence_ids),
        "interpretation_boundary": assertion.interpretation_boundary,
        "status": assertion.status,
        # recorded_at is deliberately never exported: it is the store's own clock at the row's insert,
        # never a fact of the canon's content, and two loads of the same logical canon insert its rows
        # at two different real instants -- carrying it here would make the document depend on when it
        # happened to be written, not on what it says, breaking the byte-identical-for-identical-input
        # guarantee this projector otherwise holds everywhere else.
        "temporal": {
            "valid_from": assertion.temporal.valid_from,
            "valid_to": assertion.temporal.valid_to,
            "temporal_answer": assertion.temporal.temporal_answer,
        },
    }
    if assertion.temporal.valid_from is None:
        del entry["temporal"]["valid_from"]
    if assertion.temporal.valid_to is None:
        del entry["temporal"]["valid_to"]
    if assertion.noetic_facet is not None:
        entry["noetic_facet"] = assertion.noetic_facet
    if assertion.supersedes is not None:
        entry["supersedes"] = assertion.supersedes
    return entry


def _relation_edges(assertion: Assertion, universe: Iterable[str]) -> list[dict[str, object]]:
    """Every consecutive-pair edge ``assertion`` contributes within ``universe``: one edge for a binary
    assertion (source -> target, participant order), or one per consecutive pair of an n-ary assertion's
    own ordered participants, each carrying ``n_ary_configuration_ref`` naming the assertion itself. An
    edge whose source or target lies outside ``universe`` is never emitted -- the caller counts the gap."""
    universe_set = set(universe)
    participants = list(assertion.participants)
    if len(participants) < 2:
        return []
    is_nary = len(participants) > 2
    edges: list[dict[str, object]] = []
    for index in range(len(participants) - 1):
        source = participants[index].entity_id
        target = participants[index + 1].entity_id
        if source not in universe_set or target not in universe_set:
            continue
        relation_id = assertion.id if not is_nary else f"{assertion.id}:{index}"
        edge: dict[str, object] = {
            "id": relation_id,
            "family": assertion.predicate.relation_family,
            "source": source,
            "target": target,
            "claim_type": assertion.claim_type,
            "grounding_mode": assertion.grounding_mode,
        }
        if is_nary:
            edge["n_ary_configuration_ref"] = assertion.id
        edges.append(edge)
    return edges


def _potential_edge_count(assertion: Assertion) -> int:
    return max(0, len(assertion.participants) - 1)


@dataclass
class _SeedClosure:
    seed: str
    bundle: FacetBundle
    layers: dict[int, tuple[str, ...]]
    layer_truncations: dict[int, tuple[str, ...]]


def _seed_closure(
    database: Database,
    seed: str,
    *,
    mode: EpistemicMode,
    budgets: ProjectionBudgets,
    registries: Registries,
) -> _SeedClosure:
    """The facet-bundle closure of ``seed``: one local hop through ``compute_facet_bundle`` (layer 1 --
    ``FacetBudget.hops`` has a floor of one, so the very first layer cannot itself come from an
    ``expand_bundle`` call the way every later layer does) followed by ``budgets.expansion_layers - 1``
    further progressive rounds, each round calling ``expand_bundle`` once per node the previous round
    newly reached, up to ``budgets.max_expansions_per_layer`` of that round's own frontier, in sorted
    order -- deterministic, and named, layer by layer, on the returned ``layers`` mapping
    (``FacetBundle.expansions`` itself is the record every round beyond the first actually produces).
    The per-layer cap is its own budget, never the running total of every round this closure has ever
    run: a wide layer 2 frontier is never starved by rounds a later layer has not even reached yet."""
    facet_budget = FacetBudget(hops=1, max_relations=budgets.facet_max_relations, max_facets=budgets.facet_max_facets)
    bundle = compute_facet_bundle(database, seed, mode=mode, budget=facet_budget, registries=registries)
    layers: dict[int, tuple[str, ...]] = {1: bundle.visited_node_ids}
    truncations: dict[int, tuple[str, ...]] = {}
    frontier = set(bundle.visited_node_ids)
    for layer in range(2, budgets.expansion_layers + 1):
        reached_this_layer: set[str] = set()
        layer_truncation: list[str] = []
        ordered_frontier = sorted(frontier)
        round_cap = min(len(ordered_frontier), budgets.max_expansions_per_layer)
        expansion_budget = FacetBudget(
            hops=len(bundle.expansions) + round_cap,
            max_relations=budgets.facet_max_relations,
            max_facets=budgets.facet_max_facets,
        )
        for node in ordered_frontier:
            if len(bundle.expansions) >= expansion_budget.hops:
                layer_truncation.append(
                    f"expansion budget of {budgets.max_expansions_per_layer} node(s) per layer exhausted for seed {seed!r}"
                )
                break
            bundle = expand_bundle(database, bundle, node, budget=expansion_budget)
            reached_this_layer |= set(bundle.expansions[-1].reached_node_ids)
        layers[layer] = tuple(sorted(reached_this_layer))
        if layer_truncation:
            truncations[layer] = tuple(layer_truncation)
        if not reached_this_layer:
            break
        frontier = reached_this_layer
    return _SeedClosure(seed=seed, bundle=bundle, layers=layers, layer_truncations=truncations)


def _fetch_assertion(database: Database, repository: AssertionRepository, assertion_id: str) -> Assertion:
    fetched = repository.get(assertion_id)
    if fetched is None:
        raise ValueError(f"assertion {assertion_id!r} was consulted but no longer resolves in the store")
    return fetched


def project_snapshot(
    database: Database,
    *,
    seed_node_ids: Sequence[str],
    lens_ids: Sequence[str] | None = None,
    path_specs: Sequence[PathSpec] = (),
    layout_seed: int,
    producer: str = "PLAN_A_HOLOMIND",
    mode: str | None = None,
    budgets: ProjectionBudgets = ProjectionBudgets(),  # noqa: B008 -- frozen, shared default never mutated.
    registries: Registries | None = None,
    authorisations: tuple[ExportAuthorisation, ...] | None = None,
) -> ProjectionResult:
    """Read-only: every branch below only ever selects from the canonical tables, through the
    repositories and the epistemic/retrieval/mathesis layers those already expose -- nothing here
    writes. Refuses (via ``resolve_mode``) an unknown mode by name; refuses an empty ``seed_node_ids``
    by name, before any query is sent."""
    if not seed_node_ids:
        raise ValueError("project_snapshot requires at least one seed node id")
    if producer not in PRODUCER_KIND:
        raise ValueError(f"producer {producer!r} is outside the pinned vocabulary {PRODUCER_KIND}")
    effective_mode = resolve_mode(mode)
    seeds = tuple(dict.fromkeys(seed_node_ids))
    active_registries = registries if registries is not None else load_registries(REPOSITORY_ROOT)
    active_authorisations = {
        entry.manifestation_id: entry
        for entry in (
            authorisations if authorisations is not None else load_public_export_authorisations(REPOSITORY_ROOT)
        )
    }
    repository = AssertionRepository(database, CitationRepository(database))

    # -----------------------------------------------------------------------------------------------
    # 1. Seed closures: the facet-bundle walk of every seed, under one resolved mode throughout.
    # -----------------------------------------------------------------------------------------------
    closures = {seed: _seed_closure(database, seed, mode=effective_mode, budgets=budgets, registries=active_registries) for seed in seeds}

    candidate_assertion_ids: set[str] = set()
    for closure in closures.values():
        for relation in closure.bundle.local_context:
            candidate_assertion_ids.add(relation.assertion_id)
        for expansion in closure.bundle.expansions:
            for relation in expansion.relations:
                candidate_assertion_ids.add(relation.assertion_id)
    candidate_assertions: dict[str, Assertion] = {
        assertion_id: _fetch_assertion(database, repository, assertion_id)
        for assertion_id in sorted(candidate_assertion_ids)
    }

    closure_universe: set[str] = set(seeds)
    for closure in closures.values():
        for layer_nodes in closure.layers.values():
            closure_universe.update(layer_nodes)

    # -----------------------------------------------------------------------------------------------
    # 2. Requested paths, resolved now (before the node set is capped) so an accepted path's own nodes
    #    and assertions are pinned into the exported set rather than at the mercy of the node budget.
    # -----------------------------------------------------------------------------------------------
    omitted_assertion_ids: set[str] = set()
    omitted_citation_ids: set[str] = set()
    accepted_paths: list[RetrievedPath] = []
    path_refusal_notes: list[str] = []
    path_assertions: dict[str, Assertion] = {}
    for spec in path_specs:
        try:
            if spec.kind == "CURATED":
                path = build_path(database, spec.node_ids, mode=effective_mode, title=spec.title)
            else:
                limits = PathLimits(
                    mode=effective_mode,
                    hops=spec.hops or budgets.derive_hops,
                    max_nodes=spec.max_nodes or budgets.derive_max_nodes,
                )
                path = derive_path(
                    database,
                    spec.seed_node_id,
                    mode=effective_mode,
                    target_node_id=spec.target_node_id,
                    limits=limits,
                    title=spec.title,
                )
        except PathRefused:
            # The refusal's own detail names the private canon's own node ids and which row joined (or
            # failed to join) them -- never repeated here, even indirectly: only the caller's own title
            # and a neutral sentence reach the document, the same as every other omission this module
            # counts but never itemises by name.
            path_refusal_notes.append(
                f"{spec.title!r} ({spec.kind}) refused: a requested path could not be derived from the "
                "exportable relations"
            )
            continue
        path_assertion_ids = sorted({relation.assertion_id for relation in path.relations})
        resolved = {
            assertion_id: candidate_assertions.get(assertion_id) or _fetch_assertion(database, repository, assertion_id)
            for assertion_id in path_assertion_ids
        }
        withheld = {
            assertion_id: assertion
            for assertion_id, assertion in resolved.items()
            if not _is_assertion_exportable(database, assertion, active_authorisations)
        }
        if withheld:
            # The walk consulted these rows even though none of them reaches the document: each is
            # counted once, together with every citation of its own that could not export, exactly as
            # a withheld row of the closure's own pool is -- whether or not the closure reached it too.
            for assertion_id, assertion in withheld.items():
                omitted_assertion_ids.add(assertion_id)
                exportable_heads = _exportable_citation_heads(database, assertion, active_authorisations)
                for citation in assertion.evidence:
                    if citation.id not in exportable_heads:
                        omitted_citation_ids.add(citation.id)
            path_refusal_notes.append(f"{spec.title!r} ({spec.kind}) refused: relies on evidence that is not public-exportable")
            continue
        accepted_paths.append(path)
        path_assertions.update(resolved)

    # -----------------------------------------------------------------------------------------------
    # 3. Build every candidate relation over the uncapped universe, from exportable assertions only.
    # -----------------------------------------------------------------------------------------------
    all_candidate_assertions: dict[str, Assertion] = {**candidate_assertions, **path_assertions}
    path_node_ids: set[str] = set()
    for path in accepted_paths:
        path_node_ids.update(path.ordered_node_ids)
    uncapped_universe = closure_universe | path_node_ids

    exportable_pool: dict[str, Assertion] = {}
    for assertion_id, assertion in all_candidate_assertions.items():
        exportable_heads = _exportable_citation_heads(database, assertion, active_authorisations)
        for citation in assertion.evidence:
            if citation.id not in exportable_heads:
                omitted_citation_ids.add(citation.id)
        if _is_assertion_exportable(database, assertion, active_authorisations):
            exportable_pool[assertion_id] = assertion
        else:
            omitted_assertion_ids.add(assertion_id)

    raw_edges: list[tuple[str, dict[str, object]]] = []
    outside_dataset_omitted = 0
    for assertion_id, assertion in exportable_pool.items():
        edges = _relation_edges(assertion, uncapped_universe)
        outside_dataset_omitted += _potential_edge_count(assertion) - len(edges)
        for edge in edges:
            raw_edges.append((assertion_id, edge))

    touched_by_relation: set[str] = set()
    for _assertion_id, edge in raw_edges:
        touched_by_relation.add(edge["source"])
        touched_by_relation.add(edge["target"])

    # -----------------------------------------------------------------------------------------------
    # 4. Cross-domain facets reachable from an exportable bridge relation: their own context id (a work
    #    or tradition record) is pinned into the export set alongside every other pinned node.
    # -----------------------------------------------------------------------------------------------
    bridge_facets: list[tuple[str, CrossDomainFacet]] = []
    for seed, closure in closures.items():
        for facet in closure.bundle.cross_domain_facets:
            if facet.bridge_assertion_id in exportable_pool:
                bridge_facets.append((seed, facet))
    bridge_context_nodes = {
        facet.tradition for _seed, facet in bridge_facets if facet.context_kind in ("work", "tradition")
    }

    pinned_nodes = set(seeds) | path_node_ids | bridge_context_nodes
    non_seed_touched = (touched_by_relation - set(seeds)) | bridge_context_nodes
    discretionary = sorted(non_seed_touched - set(seeds))
    room = max(0, budgets.max_nodes - len(pinned_nodes))
    kept_discretionary = set(discretionary[:room])
    nodes_capped = len(discretionary) - len(kept_discretionary)
    node_ids_before_lenses = pinned_nodes | kept_discretionary

    final_edges: list[tuple[str, dict[str, object]]] = []
    for assertion_id, edge in raw_edges:
        if edge["source"] in node_ids_before_lenses and edge["target"] in node_ids_before_lenses:
            final_edges.append((assertion_id, edge))
        else:
            outside_dataset_omitted += 1
    relations_capped = 0
    if len(final_edges) > budgets.max_relations:
        final_edges.sort(key=lambda item: item[1]["id"])
        relations_capped = len(final_edges) - budgets.max_relations
        final_edges = final_edges[: budgets.max_relations]

    exported_assertion_ids = sorted({assertion_id for assertion_id, _edge in final_edges})
    exported_assertions = [exportable_pool[assertion_id] for assertion_id in exported_assertion_ids]

    # -----------------------------------------------------------------------------------------------
    # 5. Refractions: the lens plan and its execution over exactly the exported, admitted assertions.
    # -----------------------------------------------------------------------------------------------
    overrides: tuple[tuple[str, str], ...] | None = None
    if lens_ids is not None:
        overrides = tuple(
            (raw, "suppressed by explicit request") if raw.startswith("-") else (raw, "activated by explicit request")
            for raw in lens_ids
        )
    plan = LensPlanner.plan(exported_assertions, active_registries, mode=effective_mode, user_override=overrides)
    projections = ExecutionEngine.execute(plan, exported_assertions, active_registries)
    policy_refusals = PolicyValidator.validate(plan, projections, exported_assertions, active_registries)
    if policy_refusals:
        raise RuntimeError(
            "lens machinery refused the exported, admitted material: "
            + "; ".join(f"{refusal.rule}: {refusal.message}" for refusal in policy_refusals)
        )

    exported_by_id = {assertion.id: assertion for assertion in exported_assertions}
    lens_states: list[dict[str, object]] = []
    result_nodes: dict[str, dict[str, object]] = {}
    result_edges: list[dict[str, object]] = []
    lens_result_truncation_notes: list[str] = []
    operator_anchor_ids: set[str] = set()

    for activation, projection in zip(plan.active_lenses, projections, strict=True):
        if not isinstance(projection, LensProjection):
            continue  # pragma: no cover -- PolicyValidator.validate above already refused this shape.
        emphasis: dict[str, float] = {}
        for assertion_id in projection.provenance:
            axes = projection.provenance_axes.get(assertion_id)
            live = exported_by_id.get(assertion_id)
            if axes is None or live is None:
                continue
            weight = _LENS_RELEVANCE_WEIGHT[axes.lens_relevance]
            for participant in live.participants:
                if participant.entity_id in node_ids_before_lenses:
                    emphasis[participant.entity_id] = max(emphasis.get(participant.entity_id, 0.0), weight)

        results = sorted(projection.results, key=lambda result: (result.operator_id, result.inputs, result.outputs))
        if len(results) > budgets.max_results_per_lens:
            omitted = len(results) - budgets.max_results_per_lens
            lens_result_truncation_notes.append(
                f"{projection.lens_id} results truncated to {budgets.max_results_per_lens} ({omitted} omitted)"
            )
            results = results[: budgets.max_results_per_lens]

        this_lens_result_ids: list[str] = []
        result_kind = _RESULT_NODE_KIND_BY_LENS.get(projection.lens_id, "UNKNOWN")
        for result in results:
            operator_anchor_ids.add(result.operator_id)
            # The input tuple, not only the output value, discriminates the id: two different inputs to
            # the same operator can legitimately transform to the same output value (the Yi Jing state
            # space is small enough that this happens routinely), and each such execution is its own
            # derived node and its own encodes edge, never silently merged because their outputs match.
            inputs_key = "+".join(result.inputs)
            for output in result.outputs:
                result_id = f"result:{projection.lens_id}:{result.operator_id}:{inputs_key}:{output}"
                this_lens_result_ids.append(result_id)
                if result_id not in result_nodes:
                    result_nodes[result_id] = {
                        "id": result_id,
                        "kind": result_kind,
                        "label": output,
                        "epistemic": {"status": "synthetic_or_design_hypothesis", "epistemic_axes": dict.fromkeys(_AXIS_NAMES, "UNKNOWN")},
                        "lens_membership": [projection.lens_id],
                        "public_export_allowed": True,
                    }
                result_edges.append(
                    {
                        "id": f"encodes:{projection.lens_id}:{result.operator_id}:{inputs_key}:{output}",
                        "family": "encodes",
                        "source": result.operator_id,
                        "target": result_id,
                        "claim_type": "mathematical",
                        "grounding_mode": "formal_computation",
                    }
                )

        membership = sorted(set(projection.provenance) | set(projection.preferred_entities) | set(this_lens_result_ids))
        membership = [entity for entity in membership if entity in node_ids_before_lenses or entity in result_nodes]
        emphasis = {node_id: value for node_id, value in emphasis.items() if node_id in node_ids_before_lenses}
        lens_states.append(
            {
                "lens_id": activation.lens_id,
                "version": str(activation.version),
                "emphasis": emphasis,
                "membership": membership,
                "activation_reason": activation.activation_reason,
            }
        )
    for inactivity in plan.inactive_lenses:
        lens_states.append(
            {
                "lens_id": inactivity.lens_id,
                "version": str(inactivity.version),
                "emphasis": {},
                "membership": [],
                "activation_reason": inactivity.reason,
            }
        )
    lens_states.sort(key=lambda state: state["lens_id"])

    final_node_ids = node_ids_before_lenses | set(result_nodes) | operator_anchor_ids

    # -----------------------------------------------------------------------------------------------
    # 6. semantic.nodes / semantic.relations / semantic.source_references / semantic.assertions.
    # -----------------------------------------------------------------------------------------------
    assertions_naming: dict[str, list[Assertion]] = {node_id: [] for node_id in final_node_ids}
    for assertion in exported_assertions:
        for participant in assertion.participants:
            if participant.entity_id in assertions_naming:
                assertions_naming[participant.entity_id].append(assertion)

    citation_ids_by_assertion: dict[str, list[str]] = {}
    source_references: dict[str, dict[str, object]] = {}
    for assertion in exported_assertions:
        heads = _exportable_citation_heads(database, assertion, active_authorisations)
        citations = sorted((c for c in assertion.evidence if c.id in heads), key=lambda c: c.id)
        citation_ids_by_assertion[assertion.id] = [citation.id for citation in citations]
        for citation in citations:
            source_references.setdefault(citation.id, _source_reference(citation, heads[citation.id]))

    assertions_document = [
        _assertion_document(assertion, citation_ids_by_assertion[assertion.id]) for assertion in exported_assertions
    ]

    lens_membership_by_node: dict[str, set[str]] = {node_id: set() for node_id in final_node_ids}
    for state in lens_states:
        for node_id in state["membership"]:
            lens_membership_by_node.setdefault(node_id, set()).add(state["lens_id"])

    nodes_document: list[dict[str, object]] = []
    for node_id in sorted(final_node_ids):
        if node_id in result_nodes:
            node = dict(result_nodes[node_id])
            node["lens_membership"] = sorted(lens_membership_by_node.get(node_id, set()) | set(node["lens_membership"]))
            nodes_document.append(node)
            continue
        epistemic = _node_epistemic(assertions_naming.get(node_id, []))
        nodes_document.append(
            {
                "id": node_id,
                "kind": _node_kind(node_id),
                "label": node_id,
                "epistemic": epistemic,
                "lens_membership": sorted(lens_membership_by_node.get(node_id, set())),
                "public_export_allowed": True,
            }
        )

    relations_document = [edge for _assertion_id, edge in final_edges] + result_edges

    # -----------------------------------------------------------------------------------------------
    # 7. paths[]: the accepted CURATED/DERIVED walks, narrated, over the exported relation ids.
    # -----------------------------------------------------------------------------------------------
    relation_id_by_edge: dict[tuple[str, str, str], str] = {}
    for assertion_id, edge in final_edges:
        relation_id_by_edge[(assertion_id, edge["source"], edge["target"])] = edge["id"]
        relation_id_by_edge[(assertion_id, edge["target"], edge["source"])] = edge["id"]

    def _consecutive_participant_index(assertion: Assertion, from_node: str, to_node: str) -> int | None:
        """The index ``i`` such that ``(from_node, to_node)`` is the consecutive pair
        ``(participants[i], participants[i + 1])`` of ``assertion``'s own ordered participants, in
        either direction -- ``None`` when no such consecutive pair exists (an n-ary assertion states
        only its own consecutive pairs; a path walking any other pair of its participants states a
        relationship the assertion itself never makes)."""
        participants = list(assertion.participants)
        for index in range(len(participants) - 1):
            if {participants[index].entity_id, participants[index + 1].entity_id} == {from_node, to_node}:
                return index
        return None

    paths_document: list[dict[str, object]] = []
    for path in accepted_paths:
        # A walk over a non-consecutive pair of an n-ary assertion is refused by name, before anything
        # of this path reaches the document: no edge is ever minted for a pair the assertion itself does
        # not state, and never one without its own n_ary_configuration_ref.
        non_consecutive = False
        for relation in path.relations:
            key = (relation.assertion_id, relation.from_node, relation.to_node)
            if key in relation_id_by_edge:
                continue
            assertion = path_assertions[relation.assertion_id]
            if len(assertion.participants) > 2 and _consecutive_participant_index(
                assertion, relation.from_node, relation.to_node
            ) is None:
                non_consecutive = True
                break
        if non_consecutive:
            path_refusal_notes.append(
                f"{path.title!r} ({path.provenance_kind}) refused: a requested path could not be "
                "derived from the exportable relations"
            )
            continue

        relation_ids: list[str] = []
        citation_ids: set[str] = set()
        for relation in path.relations:
            key = (relation.assertion_id, relation.from_node, relation.to_node)
            relation_id = relation_id_by_edge.get(key)
            if relation_id is None:
                # The assertion did not already carry a relation from the facet/expansion walk (a path
                # can name a pair the closure never reached): mint one now, over the same exported node
                # set, and add it so the path's own relation id resolves.
                assertion = path_assertions[relation.assertion_id]
                is_nary = len(assertion.participants) > 2
                index = _consecutive_participant_index(assertion, relation.from_node, relation.to_node)
                relation_id = f"{assertion.id}:{index}" if is_nary else assertion.id
                new_edge: dict[str, object] = {
                    "id": relation_id,
                    "family": assertion.predicate.relation_family,
                    "source": relation.from_node,
                    "target": relation.to_node,
                    "claim_type": assertion.claim_type,
                    "grounding_mode": assertion.grounding_mode,
                }
                if is_nary:
                    new_edge["n_ary_configuration_ref"] = assertion.id
                relations_document.append(new_edge)
                relation_id_by_edge[key] = relation_id
            relation_ids.append(relation_id)
            citation_ids.update(citation_ids_by_assertion.get(relation.assertion_id, ()))
            if relation.assertion_id not in citation_ids_by_assertion:
                assertion = path_assertions[relation.assertion_id]
                heads = _exportable_citation_heads(database, assertion, active_authorisations)
                citations = sorted((c for c in assertion.evidence if c.id in heads), key=lambda c: c.id)
                citation_ids_by_assertion[relation.assertion_id] = [citation.id for citation in citations]
                for citation in citations:
                    source_references.setdefault(citation.id, _source_reference(citation, heads[citation.id]))
                citation_ids.update(citation_ids_by_assertion[relation.assertion_id])
                assertions_document.append(_assertion_document(assertion, citation_ids_by_assertion[relation.assertion_id]))
        prefix = "CURATED — " if path.provenance_kind == "CURATED" else "DERIVED — "
        narration = f"{prefix}{path.title}: " + " -> ".join(path.ordered_node_ids)
        if path.provenance_kind == "DERIVED":
            narration += f" (hops <= {path.search_limits.hops}, nodes <= {path.search_limits.max_nodes})"
        if path.limits.refused_expansions:
            narration += f"; {len(path.limits.refused_expansions)} refused expansion(s) along this walk"
        paths_document.append(
            {
                "id": path.path_id,
                "title": path.title,
                "ordered_node_ids": list(path.ordered_node_ids),
                "relations": relation_ids,
                "citations": sorted(citation_ids),
                "narration": narration,
            }
        )

    # -----------------------------------------------------------------------------------------------
    # 8. presentation: the seeded layout, an overview camera, and every visible cluster.
    # -----------------------------------------------------------------------------------------------
    positions = seeded_positions(final_node_ids, layout_seed)
    camera = overview_camera(positions)

    clusters: dict[str, dict[str, object]] = {}

    def _add_to_cluster(cluster_id: str, label: str, node_id: str) -> None:
        entry = clusters.setdefault(cluster_id, {"id": cluster_id, "label": label, "node_ids": set()})
        entry["node_ids"].add(node_id)

    # context:family/source/work/tradition are built only from what the document itself already carries
    # -- the registry-shaped id family (a fact of the id's own shape, never the private canon) and the
    # exported assertions naming a node (never every admitted assertion the private canon holds): a
    # source or a work/tradition co-participant this run never exported can never surface as a cluster.
    context_eligible = sorted(node_id for node_id in final_node_ids if node_id not in result_nodes)
    exported_assertions_naming: dict[str, list[Assertion]] = {node_id: [] for node_id in context_eligible}
    for assertion in exported_assertions:
        for participant in assertion.participants:
            if participant.entity_id in exported_assertions_naming:
                exported_assertions_naming[participant.entity_id].append(assertion)

    for node_id in context_eligible:
        for slug in _families_of(node_id, active_registries):
            _add_to_cluster(f"context:family:{slug}", f"family {slug}", node_id)

        source_ids: set[str] = set()
        co_participant_ids: set[str] = set()
        for assertion in exported_assertions_naming[node_id]:
            for citation_id in citation_ids_by_assertion.get(assertion.id, ()):
                manifestation_id = source_references[citation_id]["manifestation_id"]
                source_id = _source_id_of(database, manifestation_id)
                if source_id is not None:
                    source_ids.add(source_id)
            for participant in assertion.participants:
                if participant.entity_id != node_id:
                    co_participant_ids.add(participant.entity_id)
        works = {pid for pid in co_participant_ids if pid.startswith("work.") and _canonical_row_exists(database, "work", pid)}
        if _canonical_row_exists(database, "work", node_id):
            works.add(node_id)
        traditions = {
            pid for pid in co_participant_ids if pid.startswith("tradition.") and _canonical_row_exists(database, "tradition", pid)
        }
        if _canonical_row_exists(database, "tradition", node_id):
            traditions.add(node_id)

        for source_id in sorted(source_ids):
            _add_to_cluster(f"context:source:{source_id}", f"source {source_id}", node_id)
        for work_id in sorted(works):
            _add_to_cluster(f"context:work:{work_id}", f"work {work_id}", node_id)
        for tradition_id in sorted(traditions):
            _add_to_cluster(f"context:tradition:{tradition_id}", f"tradition {tradition_id}", node_id)

    for seed, facet in bridge_facets:
        cluster_id = f"bridge:{facet.context_kind}:{facet.tradition}"
        label = f"{facet.context_kind} {facet.tradition} ({facet.grounding_mode}, {facet.noetic_facet})"
        assertion = exported_by_id.get(facet.bridge_assertion_id)
        if assertion is None:
            continue
        for participant in assertion.participants:
            if participant.entity_id in final_node_ids:
                _add_to_cluster(cluster_id, label, participant.entity_id)

    # expansion:<seed>:<k> is a breadth-first walk over the exported relations alone: a node's layer is
    # its distance from the seed through the assertions behind ``final_edges``, each joining every
    # endpoint it exported at one step (an n-ary assertion is one relation, never a chain of its own
    # pairwise edges), bounded by the same number of layers the private walk ran for. The private walk
    # bounds the assertion pool and names its own truncations, but the layer it happened to reach a
    # node at is never a fact of this document: a withheld assertion could have shortened it. The seed
    # opens its own layer 1; a node the exported relations never join to the seed is in no layer, and
    # is counted nowhere here -- the withheld evidence behind it is already counted once as private.
    exported_neighbours: dict[str, set[str]] = {}
    members_by_assertion: dict[str, set[str]] = {}
    for assertion_id, edge in final_edges:
        members_by_assertion.setdefault(assertion_id, set()).update((edge["source"], edge["target"]))
    for members in members_by_assertion.values():
        for node_id in members:
            exported_neighbours.setdefault(node_id, set()).update(members - {node_id})

    for seed, closure in closures.items():
        reached: set[str] = {seed}
        frontier: set[str] = {seed}
        for layer in range(1, budgets.expansion_layers + 1):
            newly_reached: set[str] = set()
            for node_id in frontier:
                newly_reached |= exported_neighbours.get(node_id, set())
            newly_reached -= reached
            members = newly_reached | ({seed} if layer == 1 else set())
            if not members:
                break
            label = f"expansion of {seed} at layer {layer}"
            if layer in closure.layer_truncations:
                label += " (layer truncated)"
            for node_id in members:
                _add_to_cluster(f"expansion:{seed}:{layer}", label, node_id)
            reached |= newly_reached
            frontier = newly_reached

    visible_clusters = [
        {"id": cluster_id, "label": entry["label"], "node_ids": sorted(entry["node_ids"])}
        for cluster_id, entry in sorted(clusters.items())
        if entry["node_ids"]
    ]

    presentation = {
        "layout_seed": layout_seed,
        "node_positions": {node_id: list(position) for node_id, position in sorted(positions.items())},
        "camera_presets": [camera],
        "visible_clusters": visible_clusters,
    }

    # -----------------------------------------------------------------------------------------------
    # 9. provenance, accessibility, and the run record.
    # -----------------------------------------------------------------------------------------------
    omitted_private_evidence_count = len(omitted_assertion_ids) + len(omitted_citation_ids)
    seed_bundle_keys = {seed: closures[seed].bundle.derivation_key for seed in seeds}
    path_keys = {path.title: path.derivation_key for path in accepted_paths}
    registries_digest = registries_digest_of(active_registries)
    corpus_revision_digest = content_hash(
        {
            "bundle_derivation_keys": sorted(seed_bundle_keys.values()),
            "path_derivation_keys": sorted(path_keys.values()),
            "lens_plan_derivation_key": plan.derivation_key,
        }
    )
    lens_ids_override = list(lens_ids) if lens_ids is not None else None
    path_specs_dump = [spec.model_dump(mode="json") for spec in path_specs]
    derivation_key = content_hash(
        {
            "mode": effective_mode,
            "seeds": list(seeds),
            "lens_ids_override": lens_ids_override,
            "path_specs": path_specs_dump,
            "layout_seed": layout_seed,
            "producer": producer,
            "budgets": budgets.model_dump(mode="json"),
            "registries_digest": registries_digest,
            "corpus_revision_digest": corpus_revision_digest,
            "generator_version": GENERATOR_VERSION,
        }
    )
    snapshot_id = f"holomind-snapshot-{derivation_key[:32]}"
    created_at = _created_at_from_digest(corpus_revision_digest)

    text_parts = [
        f"Precomputed snapshot under {effective_mode}.",
        "Seeds: " + ", ".join(sorted(seeds)) + ".",
        f"Nodes: {len(final_node_ids)}. Relations: {len(relations_document)}.",
        (
            f"Omitted private evidence: {omitted_private_evidence_count} "
            f"(assertions: {len(omitted_assertion_ids)}, citations: {len(omitted_citation_ids)})."
        ),
        f"Relations outside this dataset, omitted: {outside_dataset_omitted}.",
    ]
    if nodes_capped:
        text_parts.append(f"Node budget of {budgets.max_nodes} reached; {nodes_capped} node(s) omitted (layer truncated).")
    if relations_capped:
        text_parts.append(f"Relation budget of {budgets.max_relations} reached; {relations_capped} relation(s) omitted.")
    for layer_notes in (closure.layer_truncations for closure in closures.values()):
        for layer, notes in sorted(layer_notes.items()):
            text_parts.append(f"Layer {layer} truncated: {'; '.join(notes)}.")
    text_parts.extend(lens_result_truncation_notes)
    text_parts.extend(f"Refused derivation: {note}" for note in path_refusal_notes)
    text_parts.append("provenance.created_at is a synthetic instant derived from the corpus revision, never the clock.")
    accessibility: dict[str, object] = {"text_equivalent": " ".join(text_parts)}
    if paths_document:
        accessibility["reduced_motion_path"] = paths_document[0]["id"]

    provenance: dict[str, object] = {
        "producer": producer,
        "created_at": created_at,
        "public_export_allowed": True,
        "generator_version": GENERATOR_VERSION,
        "derivation_key": derivation_key,
        "digest": "0" * 64,
        "omitted_private_evidence_count": omitted_private_evidence_count,
    }
    if producer == "PLAN_A_HOLOMIND":
        provenance["corpus_revision_id"] = corpus_revision_digest
        # Placeholder only: replaced below, once the run record (and so its own digest) exists. The
        # document dict below holds this very ``provenance`` object by reference, so updating the key
        # in place after the document is built still reaches the copy ``document_digest`` hashes.
        provenance["holomind_run_ref"] = "0" * 64

    document: dict[str, object] = {
        "snapshot_id": snapshot_id,
        "schema_version": SCHEMA_VERSION,
        "semantic": {
            "nodes": nodes_document,
            # Sorted defensively, by id, at the point of assembly: every upstream collection this list
            # is built from is keyed by an id and is free to iterate in any order (some pass through a
            # bare ``set`` along the way) -- only this final order is a fact the document depends on.
            "relations": sorted(relations_document, key=lambda relation: relation["id"]),
            "source_references": sorted(source_references.values(), key=lambda entry: entry["id"]),
            "assertions": sorted(assertions_document, key=lambda assertion: assertion["id"]),
        },
        "presentation": presentation,
        "lens_states": lens_states,
        "paths": paths_document,
        "provenance": provenance,
        "accessibility": accessibility,
    }

    run_record: dict[str, object] = {
        "mode_requested": mode,
        "mode_resolved": effective_mode,
        "generator_version": GENERATOR_VERSION,
        "registries_digest": registries_digest,
        "corpus_revision_digest": corpus_revision_digest,
        "seeds": list(seeds),
        "layout_seed": layout_seed,
        "lens_ids_override": lens_ids_override,
        "path_specs": path_specs_dump,
        "budgets": budgets.model_dump(mode="json"),
        "lens_plan_derivation_key": plan.derivation_key,
        "bundle_derivation_keys": dict(sorted(seed_bundle_keys.items())),
        "path_derivation_keys": dict(sorted(path_keys.items())),
        "omitted_private_evidence_count": omitted_private_evidence_count,
    }
    run_record["digest"] = _sha256_hex(_canonical_json(run_record))

    if producer == "PLAN_A_HOLOMIND":
        provenance["holomind_run_ref"] = run_record["digest"]

    provenance["digest"] = document_digest(document)

    reference = {
        "snapshot_id": snapshot_id,
        "schema_version": SCHEMA_VERSION,
        "digest": provenance["digest"],
        "producer_kind": producer,
    }

    return ProjectionResult(document=document, run_record=run_record, reference=reference)


_EPOCH_START = "2020-01-01T00:00:00Z"
# This generator version's own fixed release instant -- a constant of the module, never the clock, and
# never moved by a later run: the folded window below never reaches past it, so provenance.created_at
# can never state a synthetic instant that reads as being in the future of this very generator version.
_GENERATOR_RELEASE_INSTANT = "2026-09-20T00:00:00Z"


def _created_at_from_digest(digest: str) -> str:
    """A deterministic RFC 3339 instant folded from ``digest`` alone -- never the wall clock. The window
    runs from a fixed reference instant (2020-01-01T00:00:00Z) up to this generator version's own fixed
    release instant, so the result is always a real, ordinary calendar instant that can never read as
    later than the generator that produced it, regardless of the digest's own bits."""
    from datetime import UTC, datetime, timedelta

    start = datetime.strptime(_EPOCH_START, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    end = datetime.strptime(_GENERATOR_RELEASE_INSTANT, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    span_seconds = int((end - start).total_seconds())
    offset_seconds = int(digest[:8], 16) % span_seconds
    instant = start + timedelta(seconds=offset_seconds)
    return instant.strftime("%Y-%m-%dT%H:%M:%SZ")
