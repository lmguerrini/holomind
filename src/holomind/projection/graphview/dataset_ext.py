"""Fold a `holomind.graph-ext/1` sidecar into a built `nousos.review-graph/2` dataset.

The W1 exporter maps HoloMind's canonical KB onto the package adapter's
`KbSnapshot` (`adapter/src/kb-types.ts`) and builds the four dataset files with
`adapter/src/cli.ts build`. The sidecar (`hm-ext.json`, `in/hm-ext-contract.md`)
carries what the page's contract allows but the adapter alone does not emit:

- the HM `subkind` of every index node (optional field of `GraphNode`,
  03-CONTRATTO-DATI §2; ADR-D427 §4: «HM's real type is never replaced. It
  travels as `subkind`, plus an `hm` block in the detail record»);
- a verbatim `hm` block on every node's detail record, on every index edge
  named by the sidecar (ADR-D427 §5: the edges of an assertion's participants)
  and on every passage detail record (ADR-D427 §7: a passage's own citation).

The sidecar must be complete (audit W24, finding 5): an `hm` object for every
node, an extension for every edge of an assertion, an entry for every passage.
Every edge extension must name its assertion (audit W24, finding 5, re-audit):
`hm.assertion_id`, a string equal to the edge's `source` — an edge always goes
from the assertion to a participant — and never in conflict with an existing
`record_id`; the verified id is then written as the edge's `record_id`. A public
sidecar must also stay inside the public field allowlist (audit W24, finding 6):
its `mode` is validated and, in `public` mode, a node, edge or passage `hm`
block that carries a field the projection may not serve is refused before
anything is written.

This module applies the sidecar in place and re-signs the package exactly the
way `adapter/src/write-dataset.ts` does — same canonical bytes, same byte
offsets, same sha256 file digests, same manifest self-digest — so the extended
directory is an ordinary dataset that the vendored reference server verifies
and serves without any change. The projection mode travels in the manifest
(`hm_ext_mode`, inside the signed body) so the drawer can tell a public
projection from an internal one. Applying the same sidecar twice leaves the
four files byte-identical.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from . import presentation_labels

EXT_SCHEMA = "holomind.graph-ext/1"
DATASET_SCHEMA = "nousos.review-graph/2"
DATASET_FILES = ("index.json", "details.jsonl", "details-offsets.json")

#: The manifest key carrying the sidecar's projection mode (inside the signed body).
MANIFEST_MODE_KEY = "hm_ext_mode"
MANIFEST_LENSES_KEY = "hm_lenses"

#: The HM subkinds of ADR-D427 §4 and their level-1..4 page kinds.
SUBKINDS = frozenset({
    "direction", "corpus", "work", "registry_family", "source",
    "assertion", "primitive", "operator", "topology", "record",
})

#: The two projection modes of ADR-D427 §7.
MODES = frozenset({"public", "internal"})

#: The `hm` keys an assertion carries: every epistemic field of the contract,
#: `supersedes` included (it travels in the internal sidecar only).
ASSERTION_HM_KEYS = frozenset({
    "id", "statement", "predicate", "participants", "claim_type", "reading_layer",
    "grounding_mode", "axes", "noetic_facet", "evidence", "status",
    "interpretation_boundary", "visibility", "rights_class", "public_export_allowed",
    "temporal_answer", "valid_from", "valid_to", "recorded_at", "supersedes",
})

#: The `hm` keys a *public* sidecar may carry per subkind (audit W24, finding 6;
#: ADR-D427 §7: public metadata stops at the name for works, at the five source
#: fields, and an assertion never names the revision it supersedes).
PUBLIC_HM_KEYS = {
    "assertion": (ASSERTION_HM_KEYS - {"supersedes"}) | {"lenses"},
    "work": frozenset({"name", "canonical_row", "lenses"}),
    "source": frozenset({"work", "author", "edition", "language", "rights_classes"}),
    "direction": frozenset({"direction_id", "source_families"}),
    "registry_family": frozenset({"family", "presentation"}),
    "primitive": frozenset({"entity_id", "families", "lenses", "presentation"}),
    "operator": frozenset({"entity_id", "families", "lenses", "presentation"}),
    "topology": frozenset({"entity_id", "families", "lenses", "presentation"}),
    "record": frozenset({"entity_id", "source_key", "lenses"}),
    "corpus": frozenset(),
}

#: The `hm` keys a *public* sidecar may carry on a passage: its own citation's
#: identity, rights class and export flag (ADR-D427 §7).
PASSAGE_HM_KEYS = frozenset({"citation_id", "rights_class", "public_export_allowed"})

#: The `hm` keys an edge carries (ADR-D427 §5, `in/hm-ext-contract.md`): the
#: assertion the participation belongs to, the participant's role and position,
#: the edge id's 1-based index and the relation family. A public sidecar allows
#: exactly these — an internal-only field may not enter the signed public index
#: (audit W24, finding 6, re-audit).
RELATION_HM_KEYS = frozenset({
    "assertion_id", "role", "position", "index", "relation_family",
})


class ExtensionError(ValueError):
    """The sidecar does not fit the dataset; nothing has been written."""


def canonical_bytes(value: object) -> bytes:
    """The canonical encoding of `03-CONTRATTO-DATI` §1, byte-identical to the adapter."""
    return (json.dumps(value, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_bytes())
    except OSError as error:
        raise ExtensionError(f"cannot read {path.name}: {error}") from error
    except ValueError as error:
        raise ExtensionError(f"{path.name} is not valid JSON: {error}") from error
    if not isinstance(value, dict):
        raise ExtensionError(f"{path.name} must contain a JSON object")
    return value


def _listing(ids: list[str]) -> str:
    shown = ", ".join(ids[:5])
    return f"{shown} …" if len(ids) > 5 else shown


def _public_extra_keys(hm: dict, allowed: frozenset[str]) -> list[str]:
    return sorted(key for key in hm if key not in allowed)


def _is_passage_record(record: dict) -> bool:
    identifier = str(record.get("id") or "")
    return record.get("kind") == "passage" or identifier.startswith("passage:")


def _validate_sidecar(hm_ext: object) -> tuple[str, dict, dict, dict]:
    """Validate schema, mode, nodes, relations and passages.

    Returns `(mode, nodes_ext, relations_ext, passages_ext)`. Every node entry
    must carry a valid `subkind` and an `hm` object, every relation and passage
    entry an `hm` object; in `public` mode no `hm` block may carry a key outside
    its allowlist (the subkind's for a node, `RELATION_HM_KEYS` for a relation,
    `PASSAGE_HM_KEYS` for a passage).
    """
    if not isinstance(hm_ext, dict):
        raise ExtensionError("hm_ext must be a JSON object")
    if hm_ext.get("schema") != EXT_SCHEMA:
        raise ExtensionError(
            f"hm_ext schema {hm_ext.get('schema')!r} is not {EXT_SCHEMA!r}")
    mode = hm_ext.get("mode")
    if mode not in MODES:
        raise ExtensionError(
            f"hm_ext mode {mode!r} is not one of: {', '.join(sorted(MODES))}")
    nodes_ext = hm_ext.get("nodes")
    if not isinstance(nodes_ext, dict) or not all(isinstance(k, str) for k in nodes_ext):
        raise ExtensionError("hm_ext.nodes must be an object keyed by index node id")
    relations_ext = hm_ext.get("relations", {})
    if not isinstance(relations_ext, dict) or not all(isinstance(k, str) for k in relations_ext):
        raise ExtensionError("hm_ext.relations must be an object keyed by index edge id")
    passages_ext = hm_ext.get("passages", {})
    if not isinstance(passages_ext, dict) or not all(isinstance(k, str) for k in passages_ext):
        raise ExtensionError("hm_ext.passages must be an object keyed by passage id")
    for node_id, entry in nodes_ext.items():
        if not isinstance(entry, dict):
            raise ExtensionError(f"hm_ext.nodes[{node_id!r}] must be an object")
        subkind = entry.get("subkind")
        if subkind not in SUBKINDS:
            raise ExtensionError(
                f"hm_ext.nodes[{node_id!r}] has invalid subkind {subkind!r}; "
                f"expected one of: {', '.join(sorted(SUBKINDS))}")
        hm = entry.get("hm")
        if not isinstance(hm, dict):
            raise ExtensionError(f"hm_ext.nodes[{node_id!r}] needs an 'hm' object")
        if mode == "public":
            extra = _public_extra_keys(hm, PUBLIC_HM_KEYS[subkind])
            if extra:
                raise ExtensionError(
                    f"public mode does not allow hm key(s) {_listing(extra)} on a "
                    f"{subkind} node ({node_id!r})")
    for edge_id, entry in relations_ext.items():
        if not isinstance(entry, dict):
            raise ExtensionError(f"hm_ext.relations[{edge_id!r}] must be an object")
        hm = entry.get("hm")
        if not isinstance(hm, dict):
            raise ExtensionError(f"hm_ext.relations[{edge_id!r}] needs an 'hm' object")
        if mode == "public":
            extra = _public_extra_keys(hm, RELATION_HM_KEYS)
            if extra:
                raise ExtensionError(
                    f"public mode does not allow hm key(s) {_listing(extra)} on a "
                    f"relation ({edge_id!r})")
    for passage_id, entry in passages_ext.items():
        if not isinstance(entry, dict):
            raise ExtensionError(f"hm_ext.passages[{passage_id!r}] must be an object")
        hm = entry.get("hm")
        if not isinstance(hm, dict):
            raise ExtensionError(f"hm_ext.passages[{passage_id!r}] needs an 'hm' object")
        if mode == "public":
            extra = _public_extra_keys(hm, PASSAGE_HM_KEYS)
            if extra:
                raise ExtensionError(
                    f"public mode does not allow hm key(s) {_listing(extra)} on a "
                    f"passage ({passage_id!r})")
    return mode, nodes_ext, relations_ext, passages_ext


def _validate_node_presentation(
    node: dict, entry: dict, mode: str, registries: object | None = None
) -> None:
    hm = entry["hm"]
    if "presentation" not in hm:
        return
    node_id = node["id"]
    presentation = hm["presentation"]
    fields = {"label", "derivation", "canonical_key"}
    if (
        entry["subkind"] not in {"registry_family", "primitive", "operator", "topology"}
        or not isinstance(presentation, dict)
        or set(presentation) != fields
        or any(
            not isinstance(presentation[field], str)
            or not presentation[field].strip()
            for field in fields
        )
        or presentation["canonical_key"] != node_id
        or presentation["label"] != node.get("title")
    ):
        target = "hm.presentation" if mode == "public" else f"node {node_id!r}"
        raise ExtensionError(f"invalid presentation on {target}")
    if registries is not None:
        if entry["subkind"] == "registry_family" and node_id.startswith("system:"):
            expected = presentation_labels.family_presentation(node_id[len("system:"):])
        else:
            expected = presentation_labels.entity_presentation(node_id, registries)
        if presentation != expected:
            target = "hm.presentation" if mode == "public" else f"node {node_id!r}"
            raise ExtensionError(f"invalid presentation on {target}")


def _string_ids(value: object, name: str) -> list[str]:
    if (not isinstance(value, list)
            or any(not isinstance(item, str) for item in value)
            or len(value) != len(set(value))):
        raise ExtensionError(f"{name} must be an array of distinct string ids")
    return value


def _participant_names(value: object, node_id: str) -> bool:
    if value == node_id:
        return True
    if isinstance(value, dict):
        return any(
            _participant_names(key, node_id) or _participant_names(item, node_id)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_participant_names(item, node_id) for item in value)
    return False


def _validate_lenses(
    value: object, nodes_ext: dict, node_set: set[str], mode: str,
    registered_operators: set[str],
) -> None:
    if not isinstance(value, dict):
        raise ExtensionError("hm_ext.lenses must be an object")
    if set(value) != {"global_meta_topology", "mode", "lenses"}:
        raise ExtensionError("hm_ext.lenses has invalid fields")
    if not isinstance(value.get("global_meta_topology"), str):
        raise ExtensionError("hm_ext.lenses.global_meta_topology must be a string")
    if not isinstance(value.get("mode"), str):
        raise ExtensionError("hm_ext.lenses.mode must be a string")
    entries = value.get("lenses")
    if not isinstance(entries, dict):
        raise ExtensionError("hm_ext.lenses.lenses must be an object")
    entry_keys = {
        "label", "status", "reason", "rule", "assertions", "operators",
        "layout", "provenance", "derivation_key", "refusals", "nodes",
    }
    rule_keys = {"rule", "description", "interpretation_boundary"}
    layout_keys = {"topology_id", "topology_kind", "parameters"}
    assertion_set = {
        node_id for node_id, entry in nodes_ext.items()
        if entry["subkind"] == "assertion"
    }
    for lens_id, entry in entries.items():
        name = (f"hm_ext.lenses.lenses[{lens_id!r}]"
                if mode == "internal" else "hm_ext.lenses.lenses entry")
        if not isinstance(lens_id, str) or not lens_id:
            raise ExtensionError(f"{name} needs a non-empty string id")
        if not isinstance(entry, dict):
            raise ExtensionError(f"{name} must be an object")
        if set(entry) != entry_keys:
            raise ExtensionError(f"{name} has invalid fields")
        status = entry["status"]
        if not isinstance(status, str) or status not in {
            "active", "inactive", "refused"
        }:
            raise ExtensionError(f"{name}.status is invalid")
        for field in ("label", "reason"):
            if not isinstance(entry[field], str):
                raise ExtensionError(f"{name}.{field} must be a string")
        rule = entry["rule"]
        if not isinstance(rule, dict) or any(
            not isinstance(key, str) or key not in rule_keys
            or not isinstance(item, str)
            for key, item in rule.items()
        ):
            raise ExtensionError(f"{name}.rule is invalid")
        layout = entry["layout"]
        if not isinstance(layout, list) or any(
            not isinstance(item, dict)
            or set(item) != layout_keys
            or not isinstance(item["topology_id"], str)
            or not item["topology_id"].startswith("hm.topology.")
            or not isinstance(item["topology_kind"], str)
            or not isinstance(item["parameters"], dict)
            for item in layout
        ):
            raise ExtensionError(f"{name}.layout is invalid")
        if not isinstance(entry["refusals"], list) or any(
            not isinstance(item, str) for item in entry["refusals"]
        ):
            raise ExtensionError(f"{name}.refusals must be an array of strings")
        key = entry["derivation_key"]
        if key is not None and (
            not isinstance(key, str) or len(key) != 64
            or any(character not in "0123456789abcdef" for character in key)
        ):
            raise ExtensionError(f"{name}.derivation_key is invalid")
        members = _string_ids(entry["assertions"], f"{name}.assertions")
        provenance = _string_ids(entry["provenance"], f"{name}.provenance")
        touched = _string_ids(entry["nodes"], f"{name}.nodes")
        operators = entry["operators"]
        if not isinstance(operators, dict):
            raise ExtensionError(f"{name}.operators must be an object")
        if set(provenance) - set(members):
            raise ExtensionError(f"{name}.provenance names a non-member assertion")
        unknown = sorted(set(members) - assertion_set)
        if unknown:
            detail = f": {_listing(unknown)}" if mode == "internal" else ""
            raise ExtensionError(f"{name} names assertion id(s) absent from the index{detail}")
        unknown = sorted(set(touched) - node_set)
        if unknown:
            detail = f": {_listing(unknown)}" if mode == "internal" else ""
            raise ExtensionError(f"{name}.nodes names node id(s) absent from the index{detail}")
        if set(members) - set(touched):
            raise ExtensionError(f"{name}.nodes omits a member assertion")
        if any(
            not isinstance(key, str)
            or key not in members
            or not isinstance(items, list)
            or any(
                not isinstance(item, str) or item not in registered_operators
                for item in items
            )
            for key, items in operators.items()
        ):
            raise ExtensionError(f"{name}.operators is invalid")
        if status != "active" and (members or provenance or touched or operators):
            raise ExtensionError(f"{name} has projection data without an active status")
        if mode == "public":
            private = any(
                assertion_id
                for assertion_id in members
                if nodes_ext[assertion_id]["hm"].get("visibility") != "public_allowed"
                or nodes_ext[assertion_id]["hm"].get("public_export_allowed") is not True
            )
            if private:
                raise ExtensionError(f"{name} names a non-public assertion")

    for node_id, node in nodes_ext.items():
        annotations = node["hm"].get("lenses")
        if annotations is None:
            continue
        name = (
            f"hm_ext.nodes[{node_id!r}].hm.lenses"
            if mode == "internal" else "hm_ext.nodes[<node>].hm.lenses"
        )
        if not isinstance(annotations, list):
            raise ExtensionError(f"{name} must be an array")
        seen: set[str] = set()
        for annotation in annotations:
            if not isinstance(annotation, dict):
                raise ExtensionError(f"{name} contains a non-object entry")
            lens_id = annotation.get("lens_id")
            if not isinstance(lens_id, str) or lens_id not in entries:
                raise ExtensionError(f"{name} names an unknown lens")
            if lens_id in seen:
                raise ExtensionError(f"{name} repeats a lens")
            seen.add(lens_id)
            lens = entries[lens_id]
            if node_id not in lens["nodes"]:
                raise ExtensionError(f"{name} names a lens that does not touch this node")
            if node_id in assertion_set:
                if set(annotation) != {"lens_id", "operators"}:
                    raise ExtensionError(f"{name} needs lens_id and operators")
                if (node_id not in lens["assertions"]
                        or node_id not in lens["operators"]
                        or annotation["operators"] != lens["operators"][node_id]):
                    raise ExtensionError(f"{name} operators differ from the lens")
            else:
                if set(annotation) != {"lens_id", "via"}:
                    raise ExtensionError(f"{name} needs lens_id and via")
                via = _string_ids(annotation["via"], f"{name}.via")
                expected_via = sorted(
                    assertion_id for assertion_id in lens["assertions"]
                    if _participant_names(
                        nodes_ext[assertion_id]["hm"].get("participants"), node_id
                    )
                )
                if not via or via != expected_via:
                    raise ExtensionError(
                        f"{name}.via differs from assertion participants"
                    )


def apply_extension(dataset_dir: Path, hm_ext: dict) -> dict:
    """Apply `hm_ext` to the dataset in `dataset_dir`, in place, and return counts.

    Refuses (raising `ExtensionError`, leaving the directory untouched) when the
    sidecar names a node, edge or passage id absent from the dataset; when a
    dataset node, an edge or a passage is not covered by the sidecar; when an edge
    does not come from an assertion, its extension does not carry `hm.assertion_id`
    equal to the edge's `source`, or the edge already names another `record_id`;
    when an attested edge's source assertion lacks `hm.status == "approved"`;
    when the mode is not `public`/`internal`, differs from the mode the dataset was
    already extended with, or a public sidecar carries a field the projection may
    not serve or an assertion or passage that is not publicly exportable; or when
    the sidecar is not `holomind.graph-ext/1`.
    """
    dataset_dir = Path(dataset_dir)
    mode, nodes_ext, relations_ext, passages_ext = _validate_sidecar(hm_ext)

    manifest = _load_json(dataset_dir / "manifest.json")
    if manifest.get("schema") != DATASET_SCHEMA:
        raise ExtensionError(
            f"dataset schema {manifest.get('schema')!r} is not {DATASET_SCHEMA!r}")
    # A dataset is built for one projection (ADR-D427 §7): re-signing an extended
    # dataset under another mode would label, say, an internal build as public
    # while it still holds every private row (re-audit RA2b).
    previous_mode = manifest.get("hm_ext_mode")
    if previous_mode is not None and previous_mode != mode:
        raise ExtensionError(
            f"the dataset was extended as {previous_mode!r}; a {mode!r} sidecar cannot "
            f"re-sign it — build the {mode} dataset from its own KB snapshot")
    if mode == "public":
        # Only public rows are ever built into the public dataset (§7): every
        # assertion it holds is public_allowed and exportable, every passage
        # exportable (re-audit RA2b).
        ineligible = sorted(
            node_id for node_id, entry in nodes_ext.items()
            if entry["subkind"] == "assertion"
            and not (entry["hm"].get("visibility") == "public_allowed"
                     and entry["hm"].get("public_export_allowed") is True))
        ineligible += sorted(
            passage_id for passage_id, entry in passages_ext.items()
            if entry["hm"].get("public_export_allowed") is not True)
        if ineligible:
            raise ExtensionError(
                "a public sidecar may carry only public_allowed, exportable assertions and "
                f"exportable passages; not: {_listing(ineligible)}")
    index = _load_json(dataset_dir / "index.json")
    nodes, edges = index.get("nodes"), index.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ExtensionError("index.json must carry nodes and edges arrays")

    try:
        details_text = (dataset_dir / "details.jsonl").read_bytes()
    except OSError as error:
        raise ExtensionError(f"cannot read details.jsonl: {error}") from error
    records: list[dict] = []
    for line in details_text.splitlines():
        if line.strip():
            try:
                records.append(json.loads(line))
            except ValueError as error:
                raise ExtensionError(f"details.jsonl has a malformed line: {error}") from error

    node_ids = [node.get("id") for node in nodes]
    edge_ids = [edge.get("id") for edge in edges]
    if any(not isinstance(i, str) for i in node_ids + edge_ids):
        raise ExtensionError("index nodes and edges need string ids")
    if len(set(node_ids)) != len(node_ids) or len(set(edge_ids)) != len(edge_ids):
        raise ExtensionError("index.json has duplicate node or edge ids")

    for node in nodes:
        entry = nodes_ext.get(node["id"])
        if entry is not None:
            _validate_node_presentation(node, entry, mode)

    node_set, edge_set = set(node_ids), set(edge_ids)
    unknown_nodes = sorted(set(nodes_ext) - node_set)
    if unknown_nodes:
        raise ExtensionError(
            f"hm_ext names {len(unknown_nodes)} node id(s) absent from the dataset: "
            f"{_listing(unknown_nodes)}")
    uncovered = sorted(node_set - set(nodes_ext))
    if uncovered:
        raise ExtensionError(
            f"{len(uncovered)} dataset node id(s) are not covered by hm_ext "
            f"(every node must carry a subkind): {_listing(uncovered)}")
    from holomind.mathesis.registry import load_registries
    from holomind.persistence.database import REPOSITORY_ROOT

    registries = load_registries(REPOSITORY_ROOT)
    for node_id, entry in nodes_ext.items():
        if "presentation" in entry["hm"]:
            presentation = entry["hm"]["presentation"]
            title = presentation.get("label") if isinstance(presentation, dict) else None
            _validate_node_presentation(
                {"id": node_id, "title": title}, entry, mode, registries
            )
    if "lenses" not in hm_ext:
        raise ExtensionError("hm_ext.lenses is required")
    registered_operators = {row.id for row in registries.operators}
    _validate_lenses(
        hm_ext["lenses"], nodes_ext, node_set, mode, registered_operators
    )
    unknown_edges = sorted(set(relations_ext) - edge_set)
    if unknown_edges:
        raise ExtensionError(
            f"hm_ext.relations names {len(unknown_edges)} edge id(s) absent from the dataset: "
            f"{_listing(unknown_edges)}")

    # Complete participant-edge coverage (audit W24, finding 5): every edge of an
    # assertion — identified by its source or its `record_id` — must carry its
    # extension, and that extension must name the assertion the edge comes from:
    # `hm.assertion_id`, a string equal to the edge's `source` (an edge always goes
    # from the assertion to a participant) and never in conflict with an existing
    # `record_id`. That verified id is what the write step stores as `record_id`.
    assertion_ids = {node_id for node_id, entry in nodes_ext.items()
                     if entry["subkind"] == "assertion"}
    uncovered_edges: list[str] = []
    non_assertion_edges: list[str] = []
    missing_assertion_edges: list[str] = []
    foreign_assertion_edges: list[str] = []
    mismatched_edges: list[str] = []
    unapproved_attested_edges: list[str] = []
    for edge in edges:
        entry = relations_ext.get(edge["id"])
        record_id = edge.get("record_id")
        # ADR-D427 §5: no other edges exist than an assertion's participant edges,
        # so every edge comes from an assertion and carries its extension
        # (re-audit RA2b).
        source = edge.get("source")
        if source not in assertion_ids:
            non_assertion_edges.append(edge["id"])
            continue
        if edge.get("class") == "attested" and nodes_ext[source]["hm"].get("status") != "approved":
            unapproved_attested_edges.append(edge["id"])
        if entry is None:
            uncovered_edges.append(edge["id"])
            continue
        assertion_id = entry["hm"].get("assertion_id")
        if not isinstance(assertion_id, str):
            missing_assertion_edges.append(edge["id"])
        elif assertion_id != source:
            foreign_assertion_edges.append(edge["id"])
        elif record_id is not None and record_id != assertion_id:
            mismatched_edges.append(edge["id"])
    if non_assertion_edges:
        raise ExtensionError(
            f"{len(non_assertion_edges)} edge(s) do not come from an assertion; an HM "
            f"dataset holds only assertions' participant edges: {_listing(non_assertion_edges)}")
    if unapproved_attested_edges:
        raise ExtensionError(
            "attested edge(s) require an assertion at source with hm.status "
            f"exactly 'approved': {_listing(unapproved_attested_edges)}")
    if uncovered_edges:
        raise ExtensionError(
            f"{len(uncovered_edges)} edge(s) of an assertion are not covered by "
            f"hm_ext.relations: {_listing(uncovered_edges)}")
    if missing_assertion_edges:
        raise ExtensionError(
            "hm_ext.relations needs a string hm.assertion_id naming the edge's "
            f"source on: {_listing(missing_assertion_edges)}")
    if foreign_assertion_edges:
        raise ExtensionError(
            "hm_ext.relations hm.assertion_id must equal the edge's source "
            f"(the assertion the participation belongs to) on: {_listing(foreign_assertion_edges)}")
    if mismatched_edges:
        raise ExtensionError(
            "hm_ext.relations names a different assertion than the edge's record_id: "
            f"{_listing(mismatched_edges)}")

    record_by_id = {record["id"]: record for record in records}
    passage_ids = [record["id"] for record in records if _is_passage_record(record)]
    unknown_passages = sorted(set(passages_ext) - set(passage_ids))
    if unknown_passages:
        raise ExtensionError(
            f"hm_ext.passages names {len(unknown_passages)} passage id(s) absent from "
            f"the dataset: {_listing(unknown_passages)}")
    uncovered_passages = sorted(set(passage_ids) - set(passages_ext))
    if uncovered_passages:
        raise ExtensionError(
            f"{len(uncovered_passages)} passage detail record(s) are not covered by "
            f"hm_ext.passages (every passage carries its own citation): "
            f"{_listing(uncovered_passages)}")

    created = 0
    edges_with_hm = 0
    for node in nodes:
        entry = nodes_ext[node["id"]]
        node["subkind"] = entry["subkind"]
        hm = entry["hm"]
        existing = record_by_id.get(node["id"])
        if existing is not None:
            existing["hm"] = hm
        else:
            # The adapter only writes a detail record for nodes that carry drawer
            # content; a node the sidecar describes still needs one so its `hm`
            # block is reachable through the node route and the drawer.
            fresh = {"id": node["id"], "kind": node.get("kind", ""), "hm": hm}
            records.append(fresh)
            record_by_id[node["id"]] = fresh
            created += 1
    for record in records:
        if _is_passage_record(record):
            record["hm"] = passages_ext[record["id"]]["hm"]
    for edge in edges:
        entry = relations_ext.get(edge["id"])
        if entry is not None:
            edge["hm"] = entry["hm"]
            # The contract's optional `record_id` names the record an edge comes from: here the
            # assertion whose participation it is (ADR-D427 §5), so the identity is kept in the
            # contract's own field as well as in `hm` (integration fix). The
            # validation above guarantees `assertion_id` is that verified id (== the
            # edge's source), so it is written unconditionally.
            edge["record_id"] = entry["hm"]["assertion_id"]
            edges_with_hm += 1

    # Re-sign the package exactly as adapter/src/write-dataset.ts does: records
    # sorted by id (Unicode code point), one canonical line each, byte offsets
    # into details.jsonl, sha256 of the three files, manifest digest over the
    # canonical encoding of everything except "digest". The projection mode
    # travels inside the signed body so the drawer reads the dataset's own mode.
    records.sort(key=lambda record: record["id"])
    index_payload = canonical_bytes(index)
    lines = [canonical_bytes(record) for record in records]
    details_payload = b"".join(lines)
    offsets: dict[str, int] = {}
    cursor = 0
    for record, line in zip(records, lines):
        offsets[record["id"]] = cursor
        cursor += len(line)
    offsets_payload = canonical_bytes(offsets)

    body = {key: value for key, value in manifest.items() if key != "digest"}
    counts = body.get("counts")
    if isinstance(counts, dict):
        counts["details"] = len(records)
    body[MANIFEST_MODE_KEY] = mode
    body[MANIFEST_LENSES_KEY] = hm_ext["lenses"]
    body["files"] = {name: sha256_hex(payload) for name, payload in (
        ("index.json", index_payload),
        ("details.jsonl", details_payload),
        ("details-offsets.json", offsets_payload),
    )}
    digest = sha256_hex(canonical_bytes(body))
    manifest_payload = canonical_bytes({**body, "digest": digest})

    (dataset_dir / "index.json").write_bytes(index_payload)
    (dataset_dir / "details.jsonl").write_bytes(details_payload)
    (dataset_dir / "details-offsets.json").write_bytes(offsets_payload)
    (dataset_dir / "manifest.json").write_bytes(manifest_payload)

    by_subkind = Counter(nodes_ext[node_id]["subkind"] for node_id in node_ids)
    nodes_with_hm = sum(1 for node_id in node_ids
                        if isinstance(record_by_id.get(node_id), dict)
                        and "hm" in record_by_id[node_id])
    sidecar_counts = hm_ext.get("counts") if isinstance(hm_ext.get("counts"), dict) else {}
    return {
        "schema": EXT_SCHEMA,
        "mode": mode,
        "dataset": str(dataset_dir),
        "digest": digest,
        "nodes": len(node_ids),
        "nodes_with_subkind": len(node_ids),
        "nodes_with_hm": nodes_with_hm,
        "edges": len(edge_ids),
        "edges_with_hm": edges_with_hm,
        "passages": len(passage_ids),
        "details_records": len(records),
        "details_created": created,
        "by_subkind": dict(sorted(by_subkind.items())),
        "sidecar_counts": dict(sorted(sidecar_counts.items())),
    }
