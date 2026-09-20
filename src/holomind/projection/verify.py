"""Verification hand-off: the pinned HoloContracts verifier is the acceptance gate for a produced
document (invoked exactly as the contract test of the snapshot verifier does -- a subprocess over the
pinned checkout's own ``tools/verify_snapshot.py``, never re-implemented), plus HoloMind's own
public-safety negative controls over the document alone: a citation not truthfully marked and shaped for
public export, a mixed or untruthful producer, or an id named in ``relations``/``paths``/``lens_states``/
``visible_clusters`` that resolves to no ``semantic`` id.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..domain.vocabularies import LICENCE_ID_PUBLIC_BUILD_ALLOWLIST, RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST
from ..persistence.database import Database, resolve_env
from .snapshot import ExportAuthorisation, _resolve_export_head

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True, strict=True)


class VerificationFinding(BaseModel):
    model_config = _MODEL_CONFIG

    kind: str
    path: str
    message: str


class VerificationReport(BaseModel):
    """The verdict over one produced document: the pinned verifier's own findings, HoloMind's own
    additional findings, both distinguished by ``source`` on each finding's ``kind`` prefix, and one
    combined verdict -- ``ACCEPTED`` only when neither pass found anything to refuse."""

    model_config = _MODEL_CONFIG

    verdict: Literal["ACCEPTED", "REFUSED"]
    findings: tuple[VerificationFinding, ...]


def _contracts_root() -> Path:
    root = resolve_env("HOLOCONTRACTS_ROOT")
    if not root:
        raise RuntimeError("HOLOCONTRACTS_ROOT is not set; the pinned verifier cannot be located")
    return Path(root)


def _run_pinned_verifier(document: Mapping[str, object]) -> tuple[VerificationFinding, ...]:
    """Run the pinned checkout's own ``tools/verify_snapshot.py --json`` over ``document`` in a
    subprocess, exactly as the contract test of the snapshot verifier does -- the verifier is never
    imported or re-implemented, only invoked as the pinned checkout ships it."""
    verifier = _contracts_root() / "tools" / "verify_snapshot.py"
    if not verifier.is_file():
        raise RuntimeError(f"the pinned verifier is not at {verifier}")
    with tempfile.TemporaryDirectory() as scratch:
        snapshot_path = Path(scratch) / "snapshot.json"
        snapshot_path.write_text(json.dumps(document), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(verifier), "--json", str(snapshot_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"the pinned verifier could not run (exit {result.returncode}): {result.stderr[-2000:]}"
        )
    report = json.loads(result.stdout)
    return tuple(
        VerificationFinding(kind=finding["kind"], path=finding["path"], message=finding["message"])
        for finding in report["findings"]
    )


def _values_at(document: Mapping[str, object], *keys: str) -> list:
    value: object = document
    for key in keys:
        if not isinstance(value, Mapping):
            return []
        value = value.get(key)
    return value if isinstance(value, list) else []


def _holomind_private_citation_findings(document: Mapping[str, object]) -> list[VerificationFinding]:
    """A citation named anywhere in ``semantic.source_references`` that is not itself marked
    ``public_export_allowed`` and shaped the way the public build's own allowlists require -- checked
    directly over the document HoloMind produced, never trusting that the projector's own filter ran."""
    findings: list[VerificationFinding] = []
    for index, source in enumerate(_values_at(document, "semantic", "source_references")):
        if not isinstance(source, Mapping):
            continue
        base = ["semantic", "source_references", str(index)]
        if source.get("public_export_allowed") is not True:
            findings.append(
                VerificationFinding(
                    kind="PRIVATE_CITATION",
                    path="/" + "/".join(base + ["public_export_allowed"]),
                    message="source reference is not marked for public export",
                )
            )
        if source.get("rights_class") not in RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST:
            findings.append(
                VerificationFinding(
                    kind="PRIVATE_CITATION",
                    path="/" + "/".join(base + ["rights_class"]),
                    message="rights class is not a member of the public-build allowlist",
                )
            )
        if source.get("licence_id") not in LICENCE_ID_PUBLIC_BUILD_ALLOWLIST:
            findings.append(
                VerificationFinding(
                    kind="PRIVATE_CITATION",
                    path="/" + "/".join(base + ["licence_id"]),
                    message="licence id is not a member of the public-build allowlist",
                )
            )
    return findings


def _holomind_mixed_producer_findings(document: Mapping[str, object]) -> list[VerificationFinding]:
    """Every nested ``producer``/``producer_kind`` value in the document must equal the top-level
    ``provenance.producer`` -- a second, independent pass over the same rule the pinned verifier's own
    ``producer_checks`` applies, run directly here rather than trusted from the subprocess alone."""
    provenance = document.get("provenance")
    producer = provenance.get("producer") if isinstance(provenance, Mapping) else None
    findings: list[VerificationFinding] = []

    def _walk(value: object, path: list[str]) -> None:
        if isinstance(value, Mapping):
            for key, child in value.items():
                if key in ("producer", "producer_kind") and child != producer:
                    findings.append(
                        VerificationFinding(
                            kind="MIXED_PRODUCER",
                            path="/" + "/".join(path + [key]),
                            message="nested producer does not match provenance producer",
                        )
                    )
                _walk(child, path + [key])
        elif isinstance(value, list):
            for index, child in enumerate(value):
                _walk(child, path + [str(index)])

    _walk(document, [])
    return findings


def _pointer(*segments: object) -> str:
    """A JSON pointer into the document, assembled from its segments (the same shape the pinned
    verifier reports its own findings under)."""
    return "/" + "/".join(str(segment) for segment in segments)


def _holomind_dangling_reference_findings(document: Mapping[str, object]) -> list[VerificationFinding]:
    """Every id named in ``relations``/``paths``/``lens_states``/``visible_clusters`` must resolve to a
    ``semantic`` id (a node, a relation, a source reference, or -- for ``lens_membership`` -- a
    registered lens); an id that does not is refused by name."""
    node_ids = {node.get("id") for node in _values_at(document, "semantic", "nodes") if isinstance(node, Mapping)}
    relation_ids = {
        relation.get("id") for relation in _values_at(document, "semantic", "relations") if isinstance(relation, Mapping)
    }
    source_ids = {
        source.get("id") for source in _values_at(document, "semantic", "source_references") if isinstance(source, Mapping)
    }
    lens_states = document.get("lens_states") if isinstance(document.get("lens_states"), list) else []
    lens_ids = {state.get("lens_id") for state in lens_states if isinstance(state, Mapping)}

    findings: list[VerificationFinding] = []

    def _require(value: object, allowed: set, path: str) -> None:
        if value not in allowed:
            findings.append(VerificationFinding(kind="DANGLING_REFERENCE", path=path, message="identifier does not resolve in this snapshot"))

    for index, relation in enumerate(_values_at(document, "semantic", "relations")):
        if isinstance(relation, Mapping):
            _require(relation.get("source"), node_ids, _pointer("semantic", "relations", index, "source"))
            _require(relation.get("target"), node_ids, _pointer("semantic", "relations", index, "target"))
    for index, path in enumerate(_values_at(document, "paths")):
        if not isinstance(path, Mapping):
            continue
        for value_index, node_id in enumerate(path.get("ordered_node_ids") or []):
            _require(node_id, node_ids, _pointer("paths", index, "ordered_node_ids", value_index))
        for value_index, relation_id in enumerate(path.get("relations") or []):
            _require(relation_id, relation_ids, _pointer("paths", index, "relations", value_index))
        for value_index, citation_id in enumerate(path.get("citations") or []):
            _require(citation_id, source_ids, _pointer("paths", index, "citations", value_index))
    for index, state in enumerate(lens_states):
        if not isinstance(state, Mapping):
            continue
        for value_index, member in enumerate(state.get("membership") or []):
            _require(member, node_ids, _pointer("lens_states", index, "membership", value_index))
        emphasis = state.get("emphasis")
        if isinstance(emphasis, Mapping):
            for key in emphasis:
                _require(key, node_ids, _pointer("lens_states", index, "emphasis", key))
    for index, node in enumerate(_values_at(document, "semantic", "nodes")):
        if not isinstance(node, Mapping):
            continue
        for value_index, lens_id in enumerate(node.get("lens_membership") or []):
            _require(lens_id, lens_ids, _pointer("semantic", "nodes", index, "lens_membership", value_index))
    for index, cluster in enumerate(_values_at(document, "presentation", "visible_clusters")):
        if not isinstance(cluster, Mapping):
            continue
        for value_index, node_id in enumerate(cluster.get("node_ids") or []):
            _require(node_id, node_ids, _pointer("presentation", "visible_clusters", index, "node_ids", value_index))
    return findings


def _holomind_unresolvable_manifestation_findings(
    document: Mapping[str, object], store: Database, authorisations: Mapping[str, ExportAuthorisation]
) -> list[VerificationFinding]:
    """Every ``manifestation_id`` named in ``semantic.source_references`` must itself resolve, read
    fresh from ``store``, to an exportable chain head or a tracked public-export authorisation entry --
    never trusted from the document's own flags alone, which a mixed or untruthful producer could forge
    without disturbing them. Only runs when a ``store`` is actually given: without one, this pass would
    have nothing to read against and could only ever repeat what the document already claims."""
    findings: list[VerificationFinding] = []
    for index, source in enumerate(_values_at(document, "semantic", "source_references")):
        if not isinstance(source, Mapping):
            continue
        manifestation_id = source.get("manifestation_id")
        resolved = (
            _resolve_export_head(store, manifestation_id, authorisations)
            if isinstance(manifestation_id, str)
            else None
        )
        if resolved is None:
            findings.append(
                VerificationFinding(
                    kind="PRIVATE_CITATION",
                    path=_pointer("semantic", "source_references", index, "manifestation_id"),
                    message="manifestation does not resolve to an exportable head or a tracked authorisation",
                )
            )
    return findings


def verify_snapshot(
    document: Mapping[str, object],
    *,
    store: Database | None = None,
    authorisations: tuple[ExportAuthorisation, ...] | None = None,
) -> VerificationReport:
    """Run the pinned verifier over ``document``, then HoloMind's own additional public-safety
    controls; the combined verdict is ``ACCEPTED`` only when every pass finds nothing to refuse. When
    ``store`` is given, every named ``manifestation_id`` is also re-resolved fresh against it (and
    ``authorisations``, when given) -- a control the document's own flags alone cannot provide, since a
    mixed or untruthful producer could forge them without the pinned schema noticing."""
    findings = list(_run_pinned_verifier(document))
    findings.extend(_holomind_private_citation_findings(document))
    findings.extend(_holomind_mixed_producer_findings(document))
    findings.extend(_holomind_dangling_reference_findings(document))
    if store is not None:
        active_authorisations = {entry.manifestation_id: entry for entry in (authorisations or ())}
        findings.extend(_holomind_unresolvable_manifestation_findings(document, store, active_authorisations))
    verdict: Literal["ACCEPTED", "REFUSED"] = "ACCEPTED" if not findings else "REFUSED"
    return VerificationReport(verdict=verdict, findings=tuple(findings))
