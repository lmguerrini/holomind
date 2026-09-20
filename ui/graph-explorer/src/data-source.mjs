/** `GraphDataSource`: the one interface every consumer of a GraphSnapshotV1 document loads through.
 *  `StaticGraphDataSource` is the only implementation this capability builds -- a snapshot object
 *  handed in directly, a file read with `fs` under Node, or a same-origin static file `fetch`ed in a
 *  browser -- and it never reaches past that: no live query, no network call to anything but the one
 *  declared same-origin file. Before handing a document to an engine, it validates the shape the engine
 *  actually depends on and refuses, by name, anything that shape does not hold -- a private-only piece
 *  of evidence that should never have left the projector, a document that mixes producers, or a
 *  document that simply is not a GraphSnapshotV1 at all. */

import { PRODUCER_KINDS } from "./vocabularies.mjs";

export class GraphDataSource {
  // eslint-disable-next-line class-methods-use-this
  async load() {
    throw new Error("GraphDataSource.load is not implemented; use a concrete data source such as StaticGraphDataSource");
  }
}

function refuse(reason) {
  throw new Error(`StaticGraphDataSource refuses this document: ${reason}`);
}

function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Validates the shape `Engine.deriveScene` depends on and the public-safety invariants a viewer must
 *  never trust blindly from the bytes it was handed: every source reference actually marked exported,
 *  and one truthful, internally consistent producer. Nothing here recomputes the document's own digest
 *  or re-runs the contract verifier -- that is the projector and the contract suite's own job; this is
 *  the last, cheap refusal a static consumer owes itself before it ever derives a scene from the bytes. */
function validateSnapshotShape(document) {
  if (!isPlainObject(document)) refuse("the document is not an object");
  if (document.schema_version !== "1.0") refuse(`unsupported schema_version ${JSON.stringify(document.schema_version)}`);
  if (typeof document.snapshot_id !== "string" || document.snapshot_id.length === 0) refuse("snapshot_id is missing");

  const semantic = document.semantic;
  if (!isPlainObject(semantic)) refuse("semantic is missing");
  for (const key of ["nodes", "relations", "source_references", "assertions"]) {
    if (!Array.isArray(semantic[key])) refuse(`semantic.${key} is not an array`);
  }

  const presentation = document.presentation;
  if (!isPlainObject(presentation)) refuse("presentation is missing");
  if (!Number.isInteger(presentation.layout_seed) || presentation.layout_seed < 0) refuse("presentation.layout_seed is not a non-negative integer");
  if (!isPlainObject(presentation.node_positions)) refuse("presentation.node_positions is missing");
  if (!Array.isArray(presentation.camera_presets)) refuse("presentation.camera_presets is not an array");
  if (!Array.isArray(presentation.visible_clusters)) refuse("presentation.visible_clusters is not an array");

  if (!Array.isArray(document.lens_states)) refuse("lens_states is not an array");
  if (!Array.isArray(document.paths)) refuse("paths is not an array");

  const provenance = document.provenance;
  if (!isPlainObject(provenance)) refuse("provenance is missing");
  if (!PRODUCER_KINDS.includes(provenance.producer)) refuse(`provenance.producer ${JSON.stringify(provenance.producer)} is not a recognised producer`);
  if (!Number.isInteger(provenance.omitted_private_evidence_count) || provenance.omitted_private_evidence_count < 0) {
    refuse("provenance.omitted_private_evidence_count is not a non-negative integer");
  }
  const holomindRunRef = provenance.holomind_run_ref;
  if (provenance.producer === "PLAN_A_HOLOMIND") {
    if (typeof holomindRunRef !== "string" || holomindRunRef.length === 0) {
      refuse("a PLAN_A_HOLOMIND document must carry its own holomind_run_ref");
    }
    if (typeof provenance.corpus_revision_id !== "string" || provenance.corpus_revision_id.length === 0) {
      refuse("a PLAN_A_HOLOMIND document must carry its own corpus_revision_id");
    }
  } else if (provenance.producer === "PLAN_B_CURATED" && holomindRunRef !== undefined) {
    refuse("a PLAN_B_CURATED document must not carry a holomind_run_ref; mixed producers are refused");
  }

  const accessibility = document.accessibility;
  if (!isPlainObject(accessibility)) refuse("accessibility is missing");
  if (typeof accessibility.text_equivalent !== "string" || accessibility.text_equivalent.trim() === "") {
    refuse("accessibility.text_equivalent is missing");
  }

  for (const source of semantic.source_references) {
    if (source.public_export_allowed !== true) {
      refuse(`source reference ${JSON.stringify(source.id)} is not marked for public export; a private-only citation must never reach the viewer`);
    }
  }
  for (const node of semantic.nodes) {
    if (node.public_export_allowed !== true) {
      refuse(`node ${JSON.stringify(node.id)} is not marked for public export`);
    }
  }

  return document;
}

/** A snapshot handed to the viewer from a static origin only: an in-memory document object, a file path
 *  read once with `node:fs`, or a same-origin URL `fetch`ed once. Every route ends at the same
 *  validation, so no caller can hand the engine a document that skipped it. */
export class StaticGraphDataSource extends GraphDataSource {
  constructor({ document, filePath, url } = {}) {
    super();
    const routes = [document, filePath, url].filter((value) => value !== undefined);
    if (routes.length !== 1) {
      throw new Error("StaticGraphDataSource takes exactly one of document, filePath or url");
    }
    this.document = document;
    this.filePath = filePath;
    this.url = url;
  }

  async load() {
    let raw;
    if (this.document !== undefined) {
      raw = this.document;
    } else if (this.filePath !== undefined) {
      const { readFile } = await import("node:fs/promises");
      raw = JSON.parse(await readFile(this.filePath, "utf8"));
    } else {
      if (typeof fetch !== "function") {
        throw new Error("StaticGraphDataSource.load(url) requires a fetch implementation; none is available in this environment");
      }
      const response = await fetch(this.url);
      if (!response.ok) {
        throw new Error(`StaticGraphDataSource refuses this document: fetching ${this.url} returned status ${response.status}`);
      }
      raw = await response.json();
    }
    return validateSnapshotShape(raw);
  }
}
