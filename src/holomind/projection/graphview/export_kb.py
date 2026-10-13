"""HoloMind KB exporter for the approved NousOS graph page (ADR D-427, sections 3-7).

`build_kb` is pure: no I/O, no clock, no randomness. It maps HM's canonical rows
(the five tables ``work``, ``source_record``, ``manifestation_record``, ``citation``,
``assertion``) onto the vendored package's ``KbSnapshot`` interface (``hm.kb/1``,
``ui/graph-nousos/adapter/src/kb-types.ts``) and an HM sidecar
(``holomind.graph-ext/1``) that keeps the verbatim HM fields the page's Italian
drawer vocabulary needs (ADR D-427 section 6: the mapping is reversible), plus a
``passages`` section giving every level-5 passage its own citation id, rights
class and export flag (ADR D-427 section 7).

`read_rows` is the only database touchpoint: one ``SELECT *`` per table, all five
inside a single read-only REPEATABLE READ transaction, through
``database.connection.cursor()``. Nothing here imports any ``holomind`` module
at import time; production code injects the database object and its own
registry-family rule.

Membership convention (what the approved page reads, adapter README): a KB node's
``parents`` lists level-1 ``domain:<key>`` ids for every direction membership
beyond the primary chain; the adapter turns them into the dataset's bare
``domains`` keys and into the dataset's ``parents`` (primary parent first).
"""
from __future__ import annotations

import datetime
import json
import re
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from .presentation_labels import entity_presentation, family_presentation

KB_SCHEMA = "hm.kb/1"
EXT_SCHEMA = "holomind.graph-ext/1"
GENERATOR_NAME = "holomind-graphview"
GENERATOR_VERSION = "1.0.0"
MODES = ("internal", "public")
TABLES = ("work", "source_record", "manifestation_record", "citation", "assertion")

# The five tables must come from one common database snapshot (W1f audit): with a
# psycopg-style cursor the transaction opens at the first statement, so this must
# be executed before any SELECT, on the same cursor.
TRANSACTION_SETUP = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"

WORK_PREFIX = "work."
HM_PREFIX = "hm."
RECORD_PREFIX = "record."
CORPUS_ID = "domain:corpus"
CORPUS_TITLE = "Corpus HoloMind"

NODE_ID_PATTERN = re.compile(r"[A-Za-z0-9_:.-]{1,180}")
DOMAIN_KEY_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,160}")
DOMAIN_ID_PREFIX = "domain:"
PASSAGE_OWNER_SUFFIX = re.compile(r":[0-9]+$")
HEX64_PATTERN = re.compile(r"[0-9a-f]{64}")

# The assertion columns kept verbatim in the sidecar: every column except provenance.
ASSERTION_EXT_FIELDS = (
    "id", "supersedes", "statement", "predicate", "participants", "claim_type",
    "reading_layer", "grounding_mode", "axes", "noetic_facet", "evidence", "status",
    "interpretation_boundary", "visibility", "rights_class", "public_export_allowed",
    "temporal_answer", "valid_from", "valid_to", "recorded_at",
)

# The page's fixed kind -> level table (adapter/src/kb-types.ts KIND_LEVEL).
KIND_LEVEL = {
    "domain": 1, "project": 2, "system": 2, "work": 2,
    "conversation": 3, "attachment_source": 3, "non_conversation_source": 3,
    "proposal": 4,
}


def canonical_json(value: Any) -> str:
    """The dataset's canonical encoding (contract section 1), byte-identical to
    ``adapter/src/canonical-json.ts``: sorted keys, no spaces, non-ASCII literal,
    trailing newline."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def id_shape_families_of(entity_id: str) -> Tuple[str, ...]:
    """Default registry-family rule from HM's entity id shape (ADR D-427 section 4,
    "HM's own id-shape family rule"): ``hm.<kind>.<a>.<b>.<x>`` with kind in
    ``primitive|operator|topology`` belongs to family ``<a>.<b>``; any other id has
    no family. Production HM injects its own rule (the ``context:family:`` clusters);
    tests inject the documented fake (primitive|operator only)."""
    parts = entity_id.split(".")
    if len(parts) == 5 and parts[0] == "hm" and parts[1] in ("primitive", "operator", "topology"):
        return (parts[2] + "." + parts[3],)
    return ()


def read_rows(database: Any) -> Dict[str, List[Dict[str, Any]]]:
    """Read the five canonical tables through ``database.connection.cursor()``
    (psycopg-style; no ``holomind`` import needed: the database object is injected)
    in ONE read-only transaction at REPEATABLE READ, so all five tables are read
    from the same database snapshot: ``TRANSACTION_SETUP`` is the first statement
    executed, before any query (W1f audit).
    Rows become dicts by column name; dict-shaped rows (RealDictCursor) pass through."""
    rows: Dict[str, List[Dict[str, Any]]] = {}
    cursor = database.connection.cursor()
    try:
        cursor.execute(TRANSACTION_SETUP)
        for table in TABLES:
            cursor.execute("SELECT * FROM " + table)
            columns = [description[0] for description in cursor.description]
            table_rows: List[Dict[str, Any]] = []
            for row in cursor.fetchall():
                if isinstance(row, dict):
                    table_rows.append(dict(row))
                else:
                    table_rows.append(dict(zip(columns, row)))
            rows[table] = table_rows
    finally:
        close = getattr(cursor, "close", None)
        if callable(close):
            close()
    return rows


def _jsonable(value: Any) -> Any:
    """Coerce DB scalar types to their JSON shapes (datetime -> ISO 8601 string,
    Decimal -> int/float, UUID -> string) so the pure output is always JSON.
    Strings, numbers, booleans, None, lists and dicts pass through recursively."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return str(value)


def _date_of(value: Any) -> Optional[str]:
    """The ``YYYY-MM-DD`` prefix of a recorded timestamp, when there is one."""
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()[:10]
    if isinstance(value, str) and len(value) >= 10:
        return value[:10]
    return None


def _superseded_ids(row_list: Sequence[Dict[str, Any]]) -> Set[str]:
    """The ids named by some row's ``supersedes`` column within one table."""
    return {row["supersedes"] for row in row_list or [] if row.get("supersedes")}


def _live_index(row_list: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Index one canonical table by id, keeping only live rows: a row whose id is
    another row of the same table's ``supersedes`` is excluded (ADR D-427 section 3).
    The rule applies to all five tables, before anything is built (W1f audit), so
    no superseded row can remain visible or supply metadata."""
    superseded = _superseded_ids(row_list)
    return {row["id"]: row for row in row_list or [] if row["id"] not in superseded}


def _mapper_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Restore database timestamp values after a JSON rows export."""
    restored = dict(row)
    value = restored.get("recorded_at")
    if isinstance(value, str):
        restored["recorded_at"] = datetime.datetime.fromisoformat(
            value.replace("Z", "+00:00"))
    return restored


def _project_lens_rows(
    rows: Dict[str, Any],
    assertions: Sequence[Dict[str, Any]],
    registries: Any,
    mode: str,
) -> Dict[str, Any]:
    """Use the persistence mappers so Lens execution receives domain records."""
    from ...persistence.repositories import AssertionRepository, CitationRepository
    from .lenses import project_lenses

    try:
        evidence_ids = {
            str(citation_id)
            for assertion in assertions
            for citation_id in assertion.get("evidence") or []
        }
        citations = {
            str(row["id"]): CitationRepository._from_row(None, _mapper_row(row))
            for row in rows.get("citation") or []
            if isinstance(row, dict) and str(row.get("id")) in evidence_ids
        }
        repository = SimpleNamespace(_citations=citations)
        domain_assertions = [
            AssertionRepository._from_row(repository, _mapper_row(row))
            for row in assertions
        ]
    except Exception as error:
        reason = (
            "the exported rows do not validate as domain records "
            f"({type(error).__name__})"
        )
        if mode == "internal":
            reason += ": " + " / ".join(str(error).splitlines())[:400]
        return _lenses_unavailable(registries, reason)
    return project_lenses(domain_assertions, registries)


def _lenses_unavailable(registries: Any, reason: str) -> Dict[str, Any]:
    """The Lens table when no Lens could run: each registered Lens, inactive, with the reason."""
    from ...epistemic.modes import DEFAULT_EPISTEMIC_MODE
    from .lenses import _empty_entry

    lenses = {}
    for record in sorted(registries.lenses, key=lambda record: record.id):
        entry = _empty_entry(record)
        entry.update(status="inactive", reason=reason)
        lenses[record.id] = entry
    # The mode is the one every Lens run is requested in (``project_lenses``); nothing ran in it.
    return {"global_meta_topology": "indra_huayan", "mode": DEFAULT_EPISTEMIC_MODE,
            "lenses": lenses}


def _check_directions(directions: Sequence[Dict[str, Any]]) -> None:
    """Fail loudly on malformed direction config: direction ids become level-1 node
    ids (``domain:<direction_id>``), so they must match the page's domain key rule
    and never repeat."""
    seen: Set[str] = set()
    for direction in directions:
        direction_id = direction.get("direction_id")
        if not isinstance(direction_id, str) or not DOMAIN_KEY_PATTERN.fullmatch(direction_id):
            raise ValueError(
                "direction_id {!r} does not match [A-Za-z0-9_.-]{{1,160}}; level-1 node ids "
                "are never rewritten".format(direction_id))
        if direction_id in seen:
            raise ValueError("duplicate direction_id {!r}".format(direction_id))
        seen.add(direction_id)
        if not isinstance(direction.get("title"), str) or not direction.get("title"):
            raise ValueError("direction {!r} needs a non-empty title".format(direction_id))
        families = direction.get("source_families")
        if not isinstance(families, list) or not all(isinstance(key, str) for key in families):
            raise ValueError("direction {!r} needs a list of source family keys".format(direction_id))


def build_kb(
    rows: Dict[str, Any],
    *,
    directions: List[Dict[str, Any]],
    families_of: Callable[[str], Tuple[str, ...]],
    mode: str,
    registries: Any = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build ``(kb_snapshot, hm_ext)`` from the five canonical tables.

    Pure: no I/O, no clock, no randomness. Everything is derived from ``rows``,
    the injected ``directions`` (HM's eleven ratified directions) and the injected
    ``families_of`` registry rule; output arrays are sorted by id.
    """
    if mode not in MODES:
        raise ValueError("mode must be one of {}, got {!r}".format(MODES, mode))

    if registries is None:
        from ...mathesis.registry import load_registries
        from ...persistence.database import REPOSITORY_ROOT

        registries = load_registries(REPOSITORY_ROOT)

    # Anomalies are kept per identifier-free category: the internal sidecar lists
    # every message, a public one only the count per category, so it never names a
    # row the public dataset does not export (RA1 audit).
    anomalies: Dict[str, Set[str]] = {}

    def note(category: str, message: str) -> None:
        anomalies.setdefault(category, set()).add(message)

    # ---------------------------------------------------------------- inputs
    # The live-row rule (ADR D-427 section 3) runs on all five tables before
    # anything is built: a row superseded by another row of the same table is
    # excluded from the indexes (W1f audit).
    work_rows = _live_index(rows.get("work"))
    source_rows = _live_index(rows.get("source_record"))
    manifestation_rows = _live_index(rows.get("manifestation_record"))
    citation_rows = _live_index(rows.get("citation"))
    superseded_citation_ids = _superseded_ids(rows.get("citation"))
    assertion_row_list = list(rows.get("assertion") or [])

    # A live citation keeps the manifestation row it was recorded against. When that
    # row has since been superseded by a revision of the same source, the live
    # revision supplies the citation's source key and rights; the citation itself
    # (its digest, bytes and span) is shown as recorded, never dropped: an approved
    # assertion's evidence is its citations (ADR D-427 sections 3 and 5).
    all_manifestation_rows = {row["id"]: row for row in rows.get("manifestation_record") or []}
    manifestation_successors: Dict[str, List[str]] = {}
    for row in rows.get("manifestation_record") or []:
        if row.get("supersedes"):
            manifestation_successors.setdefault(row["supersedes"], []).append(row["id"])

    def live_manifestation_id(manifestation_id: Any) -> Optional[str]:
        """Follow the supersession chain from ``manifestation_id`` to its live row.
        A row superseded by more than one row has no single live revision: that is
        refused by name rather than resolved by row order (RA1 audit)."""
        current, seen = manifestation_id, set()
        while current not in manifestation_rows:
            successors = manifestation_successors.get(current)
            if current in seen or not successors:
                return None
            if len(successors) > 1:
                raise ValueError(
                    "manifestation {} is superseded by {} rows ({}): its supersession chain "
                    "is ambiguous".format(current, len(successors), ", ".join(sorted(successors))))
            seen.add(current)
            current = successors[0]
        return current

    direction_list = [dict(direction) for direction in (directions or [])]
    _check_directions(direction_list)

    listings: Dict[str, List[Dict[str, Any]]] = {}
    for direction in direction_list:
        for key in direction.get("source_families") or []:
            listings.setdefault(key, []).append(direction)

    def listing_directions(key: str) -> List[Dict[str, Any]]:
        """The directions listing ``key``, fewest source families first, ties by
        direction id (ADR D-427 section 4 tie rule)."""
        found = listings.get(key) or []
        return sorted(found, key=lambda d: (len(d.get("source_families") or []), d["direction_id"]))

    # ------------------------------------------------- live rows and modes
    # ADR D-427 section 3: only live rows are used; a row superseded by another is
    # excluded. Candidates are not an input at all.
    live_assertions = [
        assertion for assertion in assertion_row_list
        if assertion["id"] not in _superseded_ids(assertion_row_list)
    ]

    # A live assertion that is not approved is never exported: it would be labelled
    # canon and its edges attested (ADR D-427 section 6). Fail loudly, naming it
    # (W1f audit).
    for assertion in live_assertions:
        if assertion.get("status") != "approved":
            raise ValueError(
                "live assertion {} has status {!r}; only approved assertions are exported"
                .format(assertion["id"], assertion.get("status")))

    # ADR D-427 section 7: the public dataset is built from public rows only --
    # private rows are never built into it, so nothing private reaches the browser.
    if mode == "public":
        included_assertions = [
            assertion for assertion in live_assertions
            if assertion.get("visibility") == "public_allowed"
            and bool(assertion.get("public_export_allowed"))
        ]
    else:
        included_assertions = live_assertions
    included_assertions.sort(key=lambda assertion: assertion["id"])

    # ------------------------------------------------------- included citations
    # One KbCitation per citation named by an included assertion, in evidence
    # order; public keeps only citations with public_export_allowed = true.
    citations_by_assertion: Dict[str, List[str]] = {}
    citation_objects: Dict[str, Dict[str, Any]] = {}
    citation_sources: Dict[str, str] = {}
    citation_manifestations: Dict[str, str] = {}
    for assertion in included_assertions:
        chosen: List[str] = []
        for citation_id in assertion.get("evidence") or []:
            if citation_id in superseded_citation_ids:
                continue  # superseded, not missing: excluded by the live-row rule
            citation = citation_rows.get(citation_id)
            if citation is None:
                note("assertion naming a citation missing from the citation table",
                     "assertion {} names citation {} missing from the citation table"
                     .format(assertion["id"], citation_id))
                continue
            if mode == "public" and not bool(citation.get("public_export_allowed")):
                continue
            if citation_id not in citation_objects:
                recorded_id = citation.get("manifestation_id")
                live_id = live_manifestation_id(recorded_id)
                if live_id is None:
                    note("citation referencing a manifestation missing from the "
                         "manifestation_record table",
                         "citation {} references manifestation {} missing from the "
                         "manifestation_record table"
                         .format(citation_id, recorded_id))
                    continue
                manifestation = manifestation_rows[live_id]
                if live_id != recorded_id:
                    recorded = all_manifestation_rows.get(recorded_id) or {}
                    if recorded.get("source_id") != manifestation.get("source_id"):
                        note("citation recorded against a manifestation superseded by another "
                             "source's revision: not shown",
                             "citation {} was recorded against manifestation {}, superseded by "
                             "{} of another source; it is not shown"
                             .format(citation_id, recorded_id, live_id))
                        continue
                    note("citation recorded against a superseded manifestation: source and "
                         "rights from the live revision",
                         "citation {} was recorded against manifestation {}, superseded by {}; "
                         "source and rights come from the live revision, {}"
                         .format(citation_id, recorded_id, live_id,
                                 "and the snapshot is unchanged"
                                 if recorded.get("sha256") == manifestation.get("sha256")
                                 else "and the citation keeps the digest and bytes of the "
                                      "earlier snapshot it addresses"))
                citation_objects[citation_id] = {
                    "source_id": manifestation.get("source_id"),
                    "snapshot_digest": _jsonable(citation.get("content_digest")),
                    "start_byte": _jsonable(citation.get("start_byte")),
                    "end_byte": _jsonable(citation.get("end_byte")),
                    "span": _jsonable(citation.get("quoted_text")),
                }
                citation_sources[citation_id] = manifestation.get("source_id")
                citation_manifestations[citation_id] = live_id
            chosen.append(citation_id)
        citations_by_assertion[assertion["id"]] = chosen

    assertions_citing: Dict[str, List[Dict[str, Any]]] = {}
    for assertion in included_assertions:
        for citation_id in citations_by_assertion[assertion["id"]]:
            assertions_citing.setdefault(citation_id, []).append(assertion)

    citations_of_source: Dict[str, List[str]] = {}
    for citation_id in sorted(citation_objects):
        citations_of_source.setdefault(citation_sources[citation_id], []).append(citation_id)

    # ---------------------------------------------------------- participants
    # ADR D-427 section 3: the entities live assertions name are works, registry
    # entities (primitive, operator, topology) and structured-record sections.
    named_works: Set[str] = set()
    entity_ids: Set[str] = set()
    record_ids: Set[str] = set()
    for assertion in included_assertions:
        for participant in assertion.get("participants") or []:
            entity_id = participant["entity_id"]
            if entity_id.startswith(WORK_PREFIX):
                named_works.add(entity_id)
            elif entity_id.startswith(HM_PREFIX):
                entity_ids.add(entity_id)
            elif entity_id.startswith(RECORD_PREFIX):
                record_ids.add(entity_id)
            else:
                raise ValueError(
                    "participant {!r} of assertion {} is not a work (work.*), registry entity "
                    "(hm.*) or structured-record section (record.*)".format(entity_id, assertion["id"]))

    # Normalized to a sorted, deduplicated tuple: the first sorted family is the
    # entity's primary family, whatever order or duplicates the injected rule
    # returns (W1f audit).
    families_of_entity: Dict[str, Tuple[str, ...]] = {
        entity_id: tuple(sorted(set(families_of(entity_id)))) for entity_id in sorted(entity_ids)
    }
    all_families: Set[str] = set()
    for families in families_of_entity.values():
        all_families.update(families)

    # ADR D-427 section 7: internal keeps every canonical work row; public keeps
    # only the works the included assertions name.
    work_ids: Set[str] = set(named_works)
    if mode == "internal":
        work_ids.update(work_rows)

    nodes: Dict[str, Dict[str, Any]] = {}
    ext_nodes: Dict[str, Dict[str, Any]] = {}

    def add_node(node: Dict[str, Any], subkind: str, hm: Dict[str, Any]) -> None:
        node_id = node["id"]
        if node_id in nodes:
            raise ValueError("duplicate node id {!r}".format(node_id))
        nodes[node_id] = node
        ext_nodes[node_id] = {"subkind": subkind, "hm": hm}

    # --------------------------------------------------------------- works
    # ADR D-427 section 4: level-2 work. Primary parent: the listing direction
    # (key = id without "work.") with the fewest source families, ties by
    # direction_id; every listing direction stays in parents (primary first, as
    # the dataset emits it); else domain:corpus.
    work_parents: Dict[str, str] = {}
    for work_id in sorted(work_ids):
        key = work_id[len(WORK_PREFIX):]
        listed = listing_directions(key)
        canonical = work_rows.get(work_id)
        record = (canonical or {}).get("record") or {}
        title = record.get("name") or key
        if listed:
            parent = DOMAIN_ID_PREFIX + listed[0]["direction_id"]
            extra = [DOMAIN_ID_PREFIX + d["direction_id"] for d in listed[1:]]
        else:
            parent = CORPUS_ID
            extra = []
        work_parents[work_id] = parent
        node = {"id": work_id, "kind": "work", "level": 2, "title": title, "parent": parent}
        if extra:
            node["parents"] = extra
        hm: Dict[str, Any] = {"name": title, "canonical_row": canonical is not None}
        if mode == "internal":
            # Public metadata stops at the name (ADR D-427 section 7).
            hm["description"] = record.get("description")
            hm["aliases"] = list(record.get("aliases") or [])
        add_node(node, "work", hm)

    # ------------------------------------------------------------- systems
    # ADR D-427 section 4: level-2 system, one per registry family of the included
    # entities. Parent: a direction listing the family key (same tie rule); else
    # the root of the work it co-occurs with most in included assertions (ties by
    # work id); else domain:corpus.
    cooccurrence: Dict[str, Dict[str, int]] = {family: {} for family in all_families}
    for assertion in included_assertions:
        assertion_families: Set[str] = set()
        assertion_works: Set[str] = set()
        for participant in assertion.get("participants") or []:
            entity_id = participant["entity_id"]
            if entity_id.startswith(WORK_PREFIX):
                assertion_works.add(entity_id)
            elif entity_id.startswith(HM_PREFIX):
                assertion_families.update(families_of_entity.get(entity_id, ()))
        for family in sorted(assertion_families):
            for co_work in sorted(assertion_works):
                bucket = cooccurrence[family]
                bucket[co_work] = bucket.get(co_work, 0) + 1

    system_parents: Dict[str, str] = {}
    for family in sorted(all_families):
        listed = listing_directions(family)
        if listed:
            parent = DOMAIN_ID_PREFIX + listed[0]["direction_id"]
            extra = [DOMAIN_ID_PREFIX + d["direction_id"] for d in listed[1:]]
        else:
            counts = cooccurrence.get(family) or {}
            if counts:
                best_work = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
                parent = work_parents[best_work]
            else:
                parent = CORPUS_ID
            extra = []
        system_parents["system:" + family] = parent
        presentation = family_presentation(family)
        node = {"id": "system:" + family, "kind": "system", "level": 2,
                "title": presentation["label"], "parent": parent}
        if extra:
            node["parents"] = extra
        add_node(node, "registry_family",
                 {"family": family, "presentation": presentation})

    # ------------------------------------------------------------- sources
    # ADR D-427 section 4: level-3 source, one per source used by an included
    # citation (via manifestation_record.source_id). Parent: the work
    # work.<source_id> if it is a node; else the work most of its included
    # citations support (via the citing assertions' source-role participants);
    # else a listing direction with level_skip; else domain:corpus with level_skip.
    source_ids_used = sorted({citation_sources[c] for c in citation_objects})
    for source_id in source_ids_used:
        own_work = WORK_PREFIX + source_id
        level_skip = False
        if own_work in work_ids:
            parent = own_work
        else:
            support: Dict[str, Set[str]] = {}
            for citation_id in citations_of_source.get(source_id, []):
                for assertion in assertions_citing.get(citation_id, []):
                    for participant in assertion.get("participants") or []:
                        if participant.get("role") == "source" \
                                and participant["entity_id"].startswith(WORK_PREFIX):
                            support.setdefault(participant["entity_id"], set()).add(citation_id)
            if support:
                parent = sorted(support.items(), key=lambda item: (-len(item[1]), item[0]))[0][0]
            else:
                listed = listing_directions(source_id)
                level_skip = True
                parent = (DOMAIN_ID_PREFIX + listed[0]["direction_id"]) if listed else CORPUS_ID
        # Direction memberships of the source key, beyond the primary chain root.
        chain_root = parent if level_skip else work_parents.get(parent, CORPUS_ID)
        extra: List[str] = []
        for direction in listing_directions(source_id):
            domain_id = DOMAIN_ID_PREFIX + direction["direction_id"]
            if domain_id != chain_root and domain_id not in extra:
                extra.append(domain_id)

        source_record = source_rows.get(source_id)
        if source_record is None:
            record = {}
            title = source_id
            note("source without a source_record row",
                 "source {} has no source_record row".format(source_id))
        else:
            record = source_record.get("record") or {}
            title = record.get("work") or source_id
        node = {"id": "source:" + source_id, "kind": "non_conversation_source", "level": 3,
                "title": title, "parent": parent}
        if level_skip:
            node["level_skip"] = True
        if extra:
            node["parents"] = extra
        # W1f audit: the public sidecar derives rights classes only from the
        # manifestations the citations included in public mode actually use --
        # never from every manifestation of the source. Internal keeps every live
        # manifestation of the source.
        if mode == "public":
            used_manifestation_ids = {
                citation_manifestations[citation_id]
                for citation_id in citation_objects
                if citation_sources[citation_id] == source_id
            }
        else:
            used_manifestation_ids = {
                manifestation_id for manifestation_id in manifestation_rows
                if manifestation_rows[manifestation_id].get("source_id") == source_id
            }
        rights_classes = sorted({
            (manifestation_rows[manifestation_id].get("record") or {}).get("rights_class")
            for manifestation_id in used_manifestation_ids
            if (manifestation_rows[manifestation_id].get("record") or {}).get("rights_class")
        })
        hm = {
            "work": record.get("work"),
            "author": record.get("author"),
            "edition": record.get("edition"),
            "language": record.get("language"),
            "rights_classes": rights_classes,
        }
        if mode == "internal":
            hm["tier"] = record.get("tier")
            hm["status"] = record.get("status")
            hm["rights_note"] = record.get("rights_note")
        add_node(node, "source", hm)

    # ------------------------------------------------------------ entities
    # ADR D-427 section 4: level-4 registry entities (primitive, operator,
    # topology: the second id segment). Parent: their registry family; the
    # no-family fallback to domain:corpus is reported, never silently rewritten.
    entity_parents: Dict[str, str] = {}
    for entity_id in sorted(entity_ids):
        families = families_of_entity[entity_id]
        if families:
            parent = "system:" + families[0]
        else:
            parent = CORPUS_ID
            note("registry entity without a family: container fell back to " + CORPUS_ID,
                 "registry entity {} has no family; its container fell back to {}"
                 .format(entity_id, CORPUS_ID))
        entity_parents[entity_id] = parent
        segments = entity_id.split(".")
        node = {"id": entity_id, "kind": "proposal", "level": 4,
                "title": ".".join(segments[2:]) if len(segments) > 2 else entity_id,
                "parent": parent}
        presentation = entity_presentation(entity_id, registries)
        if presentation is not None:
            node["title"] = presentation["label"]
        extra: List[str] = []
        if families:
            chain_root = system_parents["system:" + families[0]]
            # Every membership stays in `parents` (ADR D-427 section 4): an entity
            # HM files under several registry families belongs to each of them.
            extra.extend("system:" + family for family in families[1:])
            for family in families:
                for direction in listing_directions(family):
                    domain_id = DOMAIN_ID_PREFIX + direction["direction_id"]
                    if domain_id != chain_root and domain_id not in extra:
                        extra.append(domain_id)
        if extra:
            node["parents"] = extra
        hm = {"entity_id": entity_id, "families": list(families)}
        if presentation is not None:
            hm["presentation"] = presentation
        add_node(node, segments[1] if len(segments) > 1 else "entity",
                 hm)

    # ------------------------------------------------------------- records
    # ADR D-427 section 4: level-4 structured-record sections. Parent: their
    # source (level 3); when that source is not a node the container follows the
    # work rule (the work work.<x>, else a listing direction, else corpus) and
    # the case is reported.
    record_parents: Dict[str, str] = {}
    for record_id in sorted(record_ids):
        rest = record_id[len(RECORD_PREFIX):]
        parts = rest.split(".")
        source_key = ".".join(parts[:-1]) if len(parts) > 1 else rest
        source_node_id = "source:" + source_key
        if source_node_id in nodes:
            parent = source_node_id
        else:
            own_work = WORK_PREFIX + source_key
            if own_work in work_ids:
                parent = own_work
            else:
                listed = listing_directions(source_key)
                parent = (DOMAIN_ID_PREFIX + listed[0]["direction_id"]) if listed else CORPUS_ID
            note("record section whose source is not a node: container fell back",
                 "record {}: source {} is not a node; its container fell back to {}"
                 .format(record_id, source_key, parent))
        record_parents[record_id] = parent
        add_node({"id": record_id, "kind": "proposal", "level": 4, "title": rest,
                  "parent": parent},
                 "record", {"entity_id": record_id, "families": []})

    # ---------------------------------------------------------- assertions
    # ADR D-427 sections 4-6: each live assertion is one level-4 proposal node
    # with its statement, its citations and status "canon" (every live assertion
    # is approved), so every relation is attested.
    passages: List[Dict[str, Any]] = []
    relations: List[Dict[str, Any]] = []
    ext_relations: Dict[str, Dict[str, Any]] = {}
    ext_passages: Dict[str, Dict[str, Any]] = {}

    def container_of(entity_id: str) -> str:
        """The level<=3 container of a participant: the work itself, an entity's
        system, or a record section's source (ADR D-427 section 4)."""
        if entity_id.startswith(WORK_PREFIX):
            return entity_id
        if entity_id.startswith(HM_PREFIX):
            return entity_parents[entity_id]
        if entity_id.startswith(RECORD_PREFIX):
            return record_parents[entity_id]
        raise ValueError(
            "participant {!r} is not a work (work.*), registry entity (hm.*) or "
            "structured-record section (record.*)".format(entity_id))

    for assertion in included_assertions:
        assertion_id = assertion["id"]
        participants = assertion.get("participants") or []
        parent = None
        for participant in participants:
            if participant.get("role") == "source":
                parent = container_of(participant["entity_id"])
                break
        if parent is None and participants:
            parent = container_of(participants[0]["entity_id"])
        if parent is None:
            parent = CORPUS_ID
            note("assertion without participants: container fell back to " + CORPUS_ID,
                 "assertion {} has no participants; its container fell back to {}"
                 .format(assertion_id, CORPUS_ID))

        included_citation_ids = citations_by_assertion[assertion_id]
        citations = [dict(citation_objects[c]) for c in included_citation_ids]
        recorded_at = _date_of(assertion.get("recorded_at"))
        node = {
            "id": assertion_id,
            "kind": "proposal",
            "level": 4,
            "title": assertion.get("statement") or assertion_id,
            "parent": parent,
            "status": "canon",
            "statement": assertion.get("statement"),
            "citations": citations,
        }
        if recorded_at is not None:
            node["date"] = recorded_at
        assertion_hm = {
            key: _jsonable(assertion.get(key)) for key in ASSERTION_EXT_FIELDS
            # Public mode never names a row it does not export: `supersedes` points at an earlier,
            # non-live revision, so it travels only in the internal dataset (privacy fix).
            if not (key == "supersedes" and mode == "public")
        }
        if mode == "public":
            # W1f audit: public `hm.evidence` names only the citations included in
            # the public dataset, so the sidecar agrees with its passages; internal
            # keeps the assertion's verbatim list.
            assertion_hm["evidence"] = list(included_citation_ids)
        add_node(node, "assertion", assertion_hm)

        # ADR D-427 section 5: n-ary assertions keep identity, participants and
        # roles -- one edge per participant, in stored order, and nothing else is
        # ever a relation.
        relation_family = (assertion.get("predicate") or {}).get("relation_family")
        for index, participant in enumerate(participants):
            role = participant.get("role")
            relation_id = "rel:{}:{}:{}".format(assertion_id, role, index)
            relations.append({
                "id": relation_id,
                "source": assertion_id,
                "target": participant["entity_id"],
                "class": "attested",
                "type": "{}:{}".format(relation_family, role),
                "directed": True,
                "evidence": [dict(citation) for citation in citations],
                "record_id": assertion_id,
            })
            ext_relations[relation_id] = {"hm": {
                "assertion_id": assertion_id,
                "role": role,
                "position": _jsonable(participant.get("position")),
                "index": index,
                "relation_family": relation_family,
            }}

        # ADR D-427 section 7: level-5 passages, one per included citation, in
        # evidence order.
        for ordinal, citation_id in enumerate(included_citation_ids, start=1):
            passages.append({
                "node": assertion_id,
                "n": ordinal,
                "citation": dict(citation_objects[citation_id]),
                "record": {
                    "kind": "message",
                    "role": "system",
                    "date": _date_of(citation_rows[citation_id].get("recorded_at")),
                    "source_id": citation_sources[citation_id],
                },
            })
            # W1f audit (contract extension): every passage carries its own
            # citation's id, rights class and export flag in the sidecar, keyed by
            # the adapter's passage id (ADR D-427 section 7).
            ext_passages["passage:{}:{}".format(assertion_id, ordinal)] = {"hm": {
                "citation_id": citation_id,
                "rights_class": _jsonable(citation_rows[citation_id].get("rights_class")),
                "public_export_allowed":
                    _jsonable(citation_rows[citation_id].get("public_export_allowed")),
            }}

    # ------------------------------------------------------------- domains
    # ADR D-427 section 4 + W1f audit: every ratified direction is a root in BOTH
    # modes, always, plus the presentation root domain:corpus -- all twelve
    # level-1 nodes, referenced or not. A smaller public dataset can therefore
    # never change the root count, and the page's nine-root Llull topology stays
    # disabled on every HM dataset, with the page's own reason.
    def key_names_a_node(key: str) -> bool:
        """Does ``key`` name a node of this dataset? A family key names its
        ``system:`` node, a source key its ``source:`` node, a work key its
        ``work.`` node."""
        return ("system:" + key in nodes
                or "source:" + key in nodes
                or WORK_PREFIX + key in nodes)

    for direction in direction_list:
        families = list(direction.get("source_families") or [])
        if mode == "public":
            # W1f audit: the public sidecar keeps only the keys that name a node
            # present in the public dataset; internal keeps the ratified listing
            # verbatim.
            families = [key for key in families if key_names_a_node(key)]
        add_node({"id": DOMAIN_ID_PREFIX + direction["direction_id"],
                  "kind": "domain", "level": 1,
                  "title": direction["title"], "parent": None},
                 "direction", {
                     "direction_id": direction["direction_id"],
                     "source_families": families,
                 })
    add_node({"id": CORPUS_ID, "kind": "domain", "level": 1,
              "title": CORPUS_TITLE, "parent": None},
             "corpus", {})

    # ---------------------------------------------------------------- ids
    # Fail loudly on any id the page would reject; HM ids are never rewritten.
    for node_id in nodes:
        if not NODE_ID_PATTERN.fullmatch(node_id):
            raise ValueError(
                "node id {!r} does not match [A-Za-z0-9_:.-]{{1,180}}; HM ids are never "
                "rewritten".format(node_id))
    for assertion_id in citations_by_assertion:
        if PASSAGE_OWNER_SUFFIX.search(assertion_id):
            raise ValueError(
                "assertion id {!r} ends with :<digits>, so its passage ids "
                "passage:<id>:<n> would be ambiguous".format(assertion_id))
    for relation in relations:
        if not NODE_ID_PATTERN.fullmatch(relation["id"]):
            raise ValueError(
                "relation id {!r} does not match [A-Za-z0-9_:.-]{{1,180}}; HM ids are never "
                "rewritten".format(relation["id"]))
    seen_relation_ids: Set[str] = set()
    for relation in relations:
        if relation["id"] in seen_relation_ids:
            raise ValueError("duplicate relation id {!r}".format(relation["id"]))
        seen_relation_ids.add(relation["id"])

    lens_output = _project_lens_rows(rows, included_assertions, registries, mode)
    included_by_id = {
        assertion["id"]: assertion for assertion in included_assertions
    }
    assertion_lenses: Dict[str, List[Dict[str, Any]]] = {
        assertion_id: [] for assertion_id in included_by_id
    }
    participant_lenses: Dict[str, Dict[str, Set[str]]] = {}
    for lens_id, lens in lens_output["lenses"].items():
        touched: Set[str] = set()
        for assertion_id in lens["assertions"]:
            if assertion_id not in included_by_id:
                raise ValueError(
                    "lens {} names assertion {} outside this projection"
                    .format(lens_id, assertion_id))
            touched.add(assertion_id)
            assertion_lenses[assertion_id].append({
                "lens_id": lens_id,
                "operators": sorted(lens["operators"].get(assertion_id, [])),
            })
            for participant in included_by_id[assertion_id].get("participants") or []:
                entity_id = participant["entity_id"]
                if entity_id in nodes:
                    touched.add(entity_id)
                    participant_lenses.setdefault(entity_id, {}).setdefault(
                        lens_id, set()).add(assertion_id)
        lens["nodes"] = sorted(touched)

    for assertion_id, memberships in assertion_lenses.items():
        ext_nodes[assertion_id]["hm"]["lenses"] = sorted(
            memberships, key=lambda item: item["lens_id"])
    for entity_id, memberships in participant_lenses.items():
        ext_nodes[entity_id]["hm"]["lenses"] = [
            {"lens_id": lens_id, "via": sorted(assertion_ids)}
            for lens_id, assertion_ids in sorted(memberships.items())
        ]

    by_subkind: Dict[str, int] = {}
    for entry in ext_nodes.values():
        by_subkind[entry["subkind"]] = by_subkind.get(entry["subkind"], 0) + 1

    kb_snapshot = {
        "schema": KB_SCHEMA,
        "generator": {"name": GENERATOR_NAME, "version": GENERATOR_VERSION},
        "nodes": [nodes[node_id] for node_id in sorted(nodes)],
        "relations": sorted(relations, key=lambda relation: relation["id"]),
        "passages": sorted(passages, key=lambda passage: (passage["node"], passage["n"])),
    }
    hm_ext = {
        "schema": EXT_SCHEMA,
        "mode": mode,
        "lenses": lens_output,
        "counts": {
            "nodes": len(nodes),
            "relations": len(relations),
            "passages": len(passages),
            "by_subkind": by_subkind,
        },
        "nodes": ext_nodes,
        "relations": ext_relations,
        "passages": ext_passages,
        "anomalies": sorted(message for messages in anomalies.values() for message in messages)
        if mode == "internal" else
        sorted("{} × {}".format(len(messages), category) for category, messages in anomalies.items()),
    }
    return kb_snapshot, hm_ext


def check_snapshot(kb: Dict[str, Any]) -> None:
    """Structural self-check mirroring ``adapter/src/kb-to-review-graph.ts`` (the
    rules the vendored adapter throws on), so tests can verify an export without
    running Node. Raises ValueError with the same intent as the adapter's ``fail``.
    """
    def fail(message: str) -> None:
        raise ValueError("kb-to-review-graph: " + message)

    if not isinstance(kb.get("nodes"), list) or not isinstance(kb.get("relations"), list) \
            or not isinstance(kb.get("passages"), list):
        fail("snapshot needs nodes, relations and passages arrays")

    nodes_by_id: Dict[str, Dict[str, Any]] = {}
    for node in kb["nodes"]:
        node_id = node["id"]
        if not NODE_ID_PATTERN.fullmatch(node_id):
            fail('node id "{}" does not match [A-Za-z0-9_:.-]{{1,180}}'.format(node_id))
        if node_id in nodes_by_id:
            fail('duplicate node id "{}"'.format(node_id))
        if not isinstance(node.get("title"), str) or not node.get("title"):
            fail('node "{}" needs a title'.format(node_id))
        kind = node.get("kind")
        if kind not in KIND_LEVEL:
            fail('node "{}" has unknown kind "{}"'.format(node_id, kind))
        level = KIND_LEVEL[kind]
        if node.get("level") is not None and node["level"] != level:
            fail('node "{}" of kind {} must be at level {}'.format(node_id, kind, level))
        if level == 1 and not re.fullmatch(r"domain:[A-Za-z0-9_.-]{1,160}", node_id):
            fail('level-1 node id "{}" must be domain:<key> with <key> in [A-Za-z0-9_.-]{{1,160}}'
                 .format(node_id))
        nodes_by_id[node_id] = node

    for node in kb["nodes"]:
        node_id = node["id"]
        level = KIND_LEVEL[node["kind"]]
        parent_id = node.get("parent")
        if parent_id is None:
            if level != 1:
                fail('node "{}" at level {} needs a parent'.format(node_id, level))
            continue
        parent = nodes_by_id.get(parent_id)
        if parent is None:
            fail('node "{}" has unknown parent "{}"'.format(node_id, parent_id))
        if KIND_LEVEL[parent["kind"]] >= level:
            fail('parent "{}" of "{}" must have a lower level'.format(parent_id, node_id))
        seen = {node_id}
        walk = parent_id
        while walk is not None:
            if walk in seen:
                fail('cycle in the primary hierarchy at "{}"'.format(walk))
            seen.add(walk)
            current = nodes_by_id[walk]
            walk = current.get("parent")
        if level == 3 and KIND_LEVEL[parent["kind"]] == 1 and node.get("level_skip") is not True:
            fail('level-3 node "{}" attached directly to a root must set level_skip'.format(node_id))
        if node.get("level_skip") is True and not (level == 3 and KIND_LEVEL[parent["kind"]] == 1):
            fail('node "{}" sets level_skip outside the level-3-under-root case'.format(node_id))

    for node in kb["nodes"]:
        node_id = node["id"]
        extras = node.get("parents") or []
        for extra in extras:
            if extra not in nodes_by_id:
                fail('node "{}" has unknown additional parent "{}"'.format(node_id, extra))
            if extra == node.get("parent"):
                fail('node "{}" repeats its primary parent in parents'.format(node_id))
        if len(set(extras)) != len(extras):
            fail('node "{}" has duplicate additional parents'.format(node_id))
        for domain in node.get("domains") or []:
            root = nodes_by_id.get(domain)
            if root is None:
                fail('node "{}" references unknown domain "{}"'.format(node_id, domain))
            if KIND_LEVEL[root["kind"]] != 1:
                fail('node "{}" references domain "{}" that is not a level-1 node id'
                     .format(node_id, domain))

    relation_ids = set()
    for relation in kb["relations"]:
        relation_id = relation["id"]
        if not NODE_ID_PATTERN.fullmatch(relation_id):
            fail('relation id "{}" does not match [A-Za-z0-9_:.-]{{1,180}}'.format(relation_id))
        if relation_id in relation_ids:
            fail('duplicate relation id "{}"'.format(relation_id))
        relation_ids.add(relation_id)
        if relation["source"] not in nodes_by_id:
            fail('relation "{}" has unknown source "{}"'.format(relation_id, relation["source"]))
        if relation["target"] not in nodes_by_id:
            fail('relation "{}" has unknown target "{}"'.format(relation_id, relation["target"]))
        if relation["source"] == relation["target"]:
            fail('relation "{}" is a self-loop'.format(relation_id))
        if relation["class"] not in ("attested", "exploratory"):
            fail('relation "{}" has unknown class "{}"'.format(relation_id, relation["class"]))
        if relation["class"] == "exploratory" and not isinstance(relation.get("explanation"), str):
            fail('exploratory relation "{}" requires an explanation'.format(relation_id))
        if not isinstance(relation.get("evidence"), list):
            fail('relation "{}" needs an evidence array'.format(relation_id))
        for citation in relation["evidence"]:
            if not isinstance(citation.get("snapshot_digest"), str) \
                    or not HEX64_PATTERN.fullmatch(citation["snapshot_digest"]):
                fail('relation "{}" has a non-hex snapshot digest'.format(relation_id))

    passage_ids = set()
    for passage in kb["passages"]:
        owner = nodes_by_id.get(passage["node"])
        if owner is None:
            fail('passage references unknown node "{}"'.format(passage["node"]))
        if KIND_LEVEL[owner["kind"]] != 4:
            fail('passage must attach to a level-4 node, not "{}"'.format(passage["node"]))
        if not isinstance(passage.get("n"), int) or passage["n"] < 1:
            fail('passage of "{}" needs a positive ordinal'.format(passage["node"]))
        passage_id = "passage:{}:{}".format(passage["node"], passage["n"])
        if passage_id in passage_ids:
            fail('duplicate passage id "{}"'.format(passage_id))
        passage_ids.add(passage_id)
