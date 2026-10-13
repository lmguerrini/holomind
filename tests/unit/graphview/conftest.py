"""Shared fixtures: the synthetic HM KB, built with the package's own TS adapter.

The public fixture (`fixtures/hm/kb-public.json` + `ext-public.json`) is checked
in; the internal variant is derived from it exactly the way the W1 exporter's
two modes differ (ADR-D427 §7): the internal dataset additionally carries the
non-exportable citation, the citation a public assertion holds but may not
export, the no-text inventory citation, the internal-only assertion and the
source's `tier`/`status`/`rights_note` and the works' description and aliases,
none of which are ever built into the public one. The public sidecar's evidence
columns name only the citations public exports; the internal one keeps every HM
citation id, and each `passages` section carries each passage's own citation.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
PACKAGE_DIR = REPO_ROOT / "ui" / "graph-nousos"
ADAPTER_CLI = PACKAGE_DIR / "adapter" / "src" / "cli.ts"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "hm"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from holomind.projection.graphview.dataset_ext import apply_extension  # noqa: E402

DATASET_FILES = ("index.json", "details.jsonl", "details-offsets.json", "manifest.json")

CITATION_INTERNAL_ONLY = {
    "source_id": "src-nock",
    "snapshot_digest": "b2" * 32,
    "start_byte": 300,
    "end_byte": 420,
    "span": "Il passo interno riservato nomina i tre prototipi con la terminologia della scuola.",
    "source_date": "2026-01-11",
    "role": "human",
}
CITATION_PRIVATE_ASSERTION = {
    "source_id": "src-nock",
    "snapshot_digest": "e5" * 32,
    "start_byte": 700,
    "end_byte": 860,
    "span": "Nota interna: il colloquio riservato conferma la stessa tradizione.",
    "source_date": "2026-01-18",
    "role": "human",
}
# The citation `ass:a-registry` holds in HM: not publicly exportable, so the public
# dataset never builds it, while the internal one carries it (ADR-D427 §7).
CITATION_REGISTRY_HELD = {
    "source_id": "src-nock",
    "snapshot_digest": "f6" * 32,
    "start_byte": 900,
    "end_byte": 1040,
    "span": "Il registro interno attesta che il raggruppamento segue la forma dell'identificativo.",
    "source_date": "2026-01-13",
    "role": "human",
}
# HM's first citation of `ass:a-record-ref`: the inventory rows localised by bytes
# only, with no transcribed text. It is not publicly exportable either, so the
# public dataset holds only the quoted citation — as its passage ordinal 1.
CITATION_RECORD_NO_TEXT = {
    "source_id": "src-nock",
    "snapshot_digest": "e7" * 32,
    "start_byte": 0,
    "end_byte": 38,
    "span": "",
    "source_date": "2026-01-04",
    "role": "human",
}


def _run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True, **kwargs)
    assert result.returncode == 0, (
        f"command failed ({result.returncode}): {' '.join(str(part) for part in command)}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    return result


def build_dataset(kb_path: Path, out_dir: Path) -> Path:
    """Build a `nousos.review-graph/2` dataset from a KbSnapshot with the TS adapter."""
    _run(["node", "--experimental-strip-types", str(ADAPTER_CLI), "build",
          "--kb", str(kb_path), "--out", str(out_dir)], cwd=PACKAGE_DIR)
    return out_dir


def internal_kb(public: dict) -> dict:
    kb = json.loads(json.dumps(public))
    for node in kb["nodes"]:
        if node["id"] == "ass:a-tre-prot":
            node["citations"].append(json.loads(json.dumps(CITATION_INTERNAL_ONLY)))
        elif node["id"] == "ass:a-registry":
            node["citations"] = [json.loads(json.dumps(CITATION_REGISTRY_HELD))]
        elif node["id"] == "ass:a-record-ref":
            # The no-text citation precedes the quoted one in HM's evidence order,
            # so the quoted citation is the internal dataset's second.
            node["citations"].insert(0, json.loads(json.dumps(CITATION_RECORD_NO_TEXT)))
    kb["nodes"].append({
        "id": "ass:a-interna",
        "kind": "proposal",
        "parent": "work:w-herm",
        "title": "Asserzione · colloquio riservato",
        "date": "2026-01-19",
        "status": "canon",
        "statement": "Il colloquio riservato conferma la continuità della tradizione ermetica.",
        "citations": [json.loads(json.dumps(CITATION_PRIVATE_ASSERTION))],
        "record": {"date": "2026-01-19", "role": "human"},
    })
    for relation in kb["relations"]:
        if relation["id"].startswith("rel:ass:a-tre-prot:"):
            relation["evidence"].append(json.loads(json.dumps(CITATION_INTERNAL_ONLY)))
        elif relation["id"].startswith("rel:ass:a-registry:"):
            relation["evidence"].append(json.loads(json.dumps(CITATION_REGISTRY_HELD)))
        elif relation["id"].startswith("rel:ass:a-record-ref:"):
            relation["evidence"].insert(0, json.loads(json.dumps(CITATION_RECORD_NO_TEXT)))
    citation = json.loads(json.dumps(CITATION_PRIVATE_ASSERTION))
    kb["relations"].extend([
        {"id": "rel:ass:a-interna:target:1", "source": "ass:a-interna", "target": "work:w-herm",
         "type": "cites:target", "directed": True, "class": "attested",
         "evidence": [json.loads(json.dumps(citation))]},
        {"id": "rel:ass:a-interna:source:2", "source": "ass:a-interna", "target": "source:src-nock",
         "type": "cites:source", "directed": True, "class": "attested",
         "evidence": [json.loads(json.dumps(citation))]},
    ])
    # The quoted citation of a-record-ref becomes the internal dataset's second
    # passage; the no-text one takes ordinal 1.
    for passage in kb["passages"]:
        if passage["node"] == "ass:a-record-ref":
            passage["n"] = 2
    kb["passages"].extend([
        {"node": "ass:a-tre-prot", "n": 2,
         "citation": json.loads(json.dumps(CITATION_INTERNAL_ONLY)),
         "record": {"kind": "message", "role": "human", "date": "2026-01-23", "source_id": "src-nock"},
         "context_before": "nel passo riservato si legge:",
         "context_after": "e la scuola ne tace pubblicamente."},
        {"node": "ass:a-interna", "n": 1,
         "citation": json.loads(json.dumps(CITATION_PRIVATE_ASSERTION)),
         "record": {"kind": "message", "role": "human", "date": "2026-01-24", "source_id": "src-nock"},
         "context_before": "dal colloquio riservato:",
         "context_after": "resta alla consultazione interna."},
        {"node": "ass:a-registry", "n": 1,
         "citation": json.loads(json.dumps(CITATION_REGISTRY_HELD)),
         "record": {"kind": "message", "role": "human", "date": "2026-01-25", "source_id": "src-nock"},
         "context_before": "come attesta il registro interno:",
         "context_after": "e la forma resta la regola."},
        {"node": "ass:a-record-ref", "n": 1,
         "citation": json.loads(json.dumps(CITATION_RECORD_NO_TEXT)),
         "record": {"kind": "message", "role": "human", "date": "2026-01-26", "source_id": "src-nock"},
         "context_before": "l'inventario apre per byte:",
         "context_after": "senza trascrizione del testo."},
    ])
    return kb


def internal_ext(public_ext: dict) -> dict:
    ext = json.loads(json.dumps(public_ext))
    ext["mode"] = "internal"
    ext["counts"] = {
        "nodes": 15,
        "relations": 12,
        "passages": 7,
        "by_subkind": {**public_ext["counts"]["by_subkind"], "assertion": 5},
    }
    ext["nodes"]["source:src-nock"]["hm"].update({
        "tier": "primary",
        "status": "verified",
        "rights_note": "Edizione critica acquisita; consultazione interna autorizzata.",
    })
    # Public work metadata stops at the name (ADR-D427 §7); internal adds the rest.
    ext["nodes"]["work:w-herm"]["hm"].update({
        "description": "Corpo di testi ermetici della tradizione, in più trattati e redazioni.",
        "aliases": ["CH", "Poimandres (per estensione)"],
    })
    ext["nodes"]["work:w-ignotus"]["hm"].update({
        "description": "Opera nominata dalle asserzioni del grafo, senza record canonico di opera.",
        "aliases": [],
    })
    # The public evidence columns name only the citations public exports (W1f
    # audit); the internal sidecar carries every HM citation id, verbatim.
    ext["nodes"]["ass:a-tre-prot"]["hm"]["evidence"] = ["cit:a-tre-prot:1", "cit:a-tre-prot:2"]
    ext["nodes"]["ass:a-registry"]["hm"]["evidence"] = ["cit:a-registry:1"]
    ext["nodes"]["ass:a-record-ref"]["hm"]["evidence"] = ["cit:a-record-ref:1", "cit:a-record-ref:2"]
    ext["nodes"]["ass:a-interna"] = {
        "subkind": "assertion",
        "hm": {
            "id": "ass:a-interna",
            "statement": "Il colloquio riservato conferma la continuità della tradizione ermetica.",
            "predicate": {"relation_family": "cites", "historical_operator": "conferma",
                          "normalized_operator": "cites"},
            "participants": [
                {"role": "target", "position": None, "entity_id": "work:w-herm"},
                {"role": "source", "position": None, "entity_id": "source:src-nock"},
            ],
            "claim_type": "testimonial",
            "reading_layer": "l2",
            "grounding_mode": "conversational",
            "axes": {
                "lens_relevance": "MEDIUM",
                "noetic_authority": "HIGH",
                "creative_potential": "MEDIUM",
                "symbolic_resonance": "MEDIUM",
                "historical_evidence": "UNKNOWN",
                "perennial_resonance": "HIGH",
            },
            "noetic_facet": "dialogica",
            "evidence": ["cit:a-interna:1"],
            "status": "approved",
            "interpretation_boundary": "Attestazione di un colloquio riservato; nessuna pretesa storica.",
            "visibility": "internal",
            "rights_class": "internal_consult",
            "public_export_allowed": False,
            "temporal_answer": "storico",
            "valid_from": "2026-01-19",
            "valid_to": None,
            "recorded_at": "2026-02-05T16:20:00Z",
        },
    }
    ext["relations"]["rel:ass:a-interna:target:1"] = {
        "hm": {"assertion_id": "ass:a-interna", "role": "target", "position": None,
               "index": 1, "relation_family": "cites"}}
    ext["relations"]["rel:ass:a-interna:source:2"] = {
        "hm": {"assertion_id": "ass:a-interna", "role": "source", "position": None,
               "index": 2, "relation_family": "cites"}}
    # The passages the public projection never built, plus the ordinal the no-text
    # citation shifts the quoted one of a-record-ref to.
    ext["passages"]["passage:ass:a-tre-prot:2"] = {"hm": {
        "citation_id": "cit:a-tre-prot:2", "rights_class": "internal_consult",
        "public_export_allowed": False}}
    ext["passages"]["passage:ass:a-registry:1"] = {"hm": {
        "citation_id": "cit:a-registry:1", "rights_class": "internal_consult",
        "public_export_allowed": False}}
    ext["passages"]["passage:ass:a-record-ref:1"] = {"hm": {
        "citation_id": "cit:a-record-ref:1", "rights_class": "internal_consult",
        "public_export_allowed": False}}
    ext["passages"]["passage:ass:a-record-ref:2"] = {"hm": {
        "citation_id": "cit:a-record-ref:2", "rights_class": "citation_allowed",
        "public_export_allowed": True}}
    ext["passages"]["passage:ass:a-interna:1"] = {"hm": {
        "citation_id": "cit:a-interna:1", "rights_class": "internal_consult",
        "public_export_allowed": False}}
    return ext


@pytest.fixture(scope="session")
def kb_public_path() -> Path:
    return FIXTURES / "kb-public.json"


#: The hand-built sidecar's Lens projection: signed, with no Lens selecting anything
#: (the builder requires a projection; these synthetic rows name no registry set).
NO_LENS_SELECTION = {"global_meta_topology": "indra_huayan", "mode": "NOETIC_PERENNIAL",
                     "lenses": {}}


def with_lenses(ext: dict) -> dict:
    ext.setdefault("lenses", json.loads(json.dumps(NO_LENS_SELECTION)))
    return ext


@pytest.fixture(scope="session")
def ext_public() -> dict:
    return with_lenses(json.loads((FIXTURES / "ext-public.json").read_text()))


@pytest.fixture(scope="session")
def kb_internal_path(tmp_path_factory) -> Path:
    kb = internal_kb(json.loads((FIXTURES / "kb-public.json").read_text()))
    path = tmp_path_factory.mktemp("hm-internal") / "kb-internal.json"
    path.write_text(json.dumps(kb, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def ext_internal() -> dict:
    return internal_ext(with_lenses(json.loads((FIXTURES / "ext-public.json").read_text())))


@pytest.fixture(scope="session")
def dataset_public(tmp_path_factory, kb_public_path) -> Path:
    return build_dataset(kb_public_path, tmp_path_factory.mktemp("hm-public") / "dataset")


@pytest.fixture(scope="session")
def dataset_internal(tmp_path_factory, kb_internal_path) -> Path:
    return build_dataset(kb_internal_path, tmp_path_factory.mktemp("hm-internal-build") / "dataset")


def _extended(tmp_path_factory, name: str, dataset: Path, hm_ext: dict) -> Path:
    target = tmp_path_factory.mktemp(name) / "dataset"
    shutil.copytree(dataset, target)
    apply_extension(target, hm_ext)
    return target


@pytest.fixture(scope="session")
def extended_public(tmp_path_factory, dataset_public, ext_public) -> Path:
    return _extended(tmp_path_factory, "hm-public-extended", dataset_public, ext_public)


@pytest.fixture(scope="session")
def extended_internal(tmp_path_factory, dataset_internal, ext_internal) -> Path:
    return _extended(tmp_path_factory, "hm-internal-extended", dataset_internal, ext_internal)


@pytest.fixture(scope="session")
def hm_drawer(extended_public) -> "HmDrawerData":  # noqa: F821
    from holomind.projection.graphview.drawer import HmDrawerData
    index = json.loads((extended_public / "index.json").read_bytes())
    offsets = json.loads((extended_public / "details-offsets.json").read_bytes())
    manifest = json.loads((extended_public / "manifest.json").read_bytes())
    return HmDrawerData(index, offsets, extended_public / "details.jsonl", manifest)


@pytest.fixture(scope="session")
def hm_drawer_internal(extended_internal):
    from holomind.projection.graphview.drawer import HmDrawerData
    index = json.loads((extended_internal / "index.json").read_bytes())
    offsets = json.loads((extended_internal / "details-offsets.json").read_bytes())
    manifest = json.loads((extended_internal / "manifest.json").read_bytes())
    return HmDrawerData(index, offsets, extended_internal / "details.jsonl", manifest)
