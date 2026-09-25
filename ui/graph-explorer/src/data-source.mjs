/** `GraphDataSource`: the one interface every consumer of a GraphSnapshotV1 document loads through.
 *  `StaticGraphDataSource` is the only implementation this capability builds -- a snapshot object
 *  handed in directly, a file read with `fs` under Node, or a same-origin static file `fetch`ed in a
 *  browser -- and it never reaches past that: no live query, no network call to anything but the one
 *  declared same-origin file. Before handing a document to an engine, it validates the shape the engine
 *  actually depends on and refuses, by name, anything that shape does not hold: a private-only piece of
 *  evidence that should never have left the projector, a document that mixes producers, a document that
 *  simply is not a GraphSnapshotV1 at all. Bytes that are not JSON are refused before any shape is looked
 *  at, and on the bytes rather than on a content-type header. */

import { CLOSED_KEY_SETS, findUndeclaredKey } from "./closed-key-sets.mjs";
import { GRAPH_NODE_KINDS, GRAPH_RELATION_FAMILIES, PRODUCER_KINDS } from "./vocabularies.mjs";

export class GraphDataSource {
  // eslint-disable-next-line class-methods-use-this
  async load() {
    throw new Error("GraphDataSource.load is not implemented; use a concrete data source such as StaticGraphDataSource");
  }
}

function refuse(reason) {
  throw new Error(`StaticGraphDataSource refuses this document: ${reason}`);
}

/** How the schema_version refusal names what the document carried, so the sentence a reader reads is a
 *  sentence: a field that is absent says it is absent, a value JSON can spell is spelled as JSON spells
 *  it, and the degenerate renderings -- the bare words a template interpolation prints when it is handed
 *  nothing -- never reach the page. The three spellings that cannot name a version (`undefined` from an
 *  absent field or an unstringifiable value, `null` from JSON's own null or a non-finite number, `NaN`
 *  from arithmetic no sentence should render) each get the words that say what they are instead. */
function describeCarriedSchemaVersion(value) {
  if (value === undefined || typeof value === "function" || typeof value === "symbol") {
    return "carries no schema_version at all";
  }
  if (value === null) return "carries an explicit empty value where its schema_version belongs";
  if (typeof value === "number" && !Number.isFinite(value)) {
    return "carries a number that is not a finite number where its schema_version belongs";
  }
  return `carries ${JSON.stringify(value)} as its schema_version`;
}

function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A slot's own name in a refusal sentence: the id a producer recorded for it when that id is a readable
 *  string, and the indexed position in the array otherwise -- so a sentence always names the one entry it
 *  is about, whether or not the entry turned out to carry a usable id of its own. */
function slot(id, path, index) {
  return typeof id === "string" && id.length > 0 ? `${path} entry ${JSON.stringify(id)}` : `${path}[${index}]`;
}

/** Three finite numbers, or not: the one vector shape every renderer reads -- a node's recorded position,
 *  a camera preset's own `position` and `target`, a relation's `control_point`. `[4006, 4755]` and
 *  `[4006, 4755, null]` and `[4006, 4755, "4799"]` are each refused here, by name, rather than folded into
 *  `NaN` by a spread and handed to a canvas that would paint nothing and say nothing about it. */
function isVector3(value) {
  return (
    Array.isArray(value) &&
    value.length === 3 &&
    value.every((component) => typeof component === "number" && Number.isFinite(component))
  );
}

function requireVector3(value, description) {
  if (!isVector3(value)) refuse(`${description} is not three finite numbers`);
}

function requireName(value, description) {
  if (typeof value !== "string" || value.length === 0) refuse(`${description} is not a non-empty string`);
}

function requireString(value, description) {
  if (typeof value !== "string") refuse(`${description} is not a string`);
}

/** A value the pinned contract types against one of its closed vocabularies, checked here, before mount,
 *  against the same set the engine checks it against. `node.kind` and `relation.family` are the two fields
 *  the engine reads and refuses in its own sentence (`engine.mjs`, `requireVocabularyMember`); a document
 *  that carries a value outside those sets is refused here first, in this module's sentence, so the
 *  engine's sentence is unreachable from a page that loads through this data source. The third answer each
 *  vocabulary declares (`UNKNOWN`) is a member like any other, never a reason to refuse. */
function requireVocabularyMember(vocabulary, value, description) {
  if (typeof value !== "string" || !vocabulary.includes(value)) {
    refuse(`${description} is not a member of the closed vocabulary this contract declares for it: ${JSON.stringify(value)}`);
  }
}

/** A list of identifiers, as the engine spreads it: `lens_membership`, a cluster's `node_ids`, a lens's
 *  `membership`, a path's three id lists, an assertion's `evidence`. A member that is not a string is not
 *  an identifier of this document, and a value that is not a list at all is refused rather than spread. */
function requireIdentifierList(value, description) {
  if (!Array.isArray(value)) refuse(`${description} is not an array`);
  for (const member of value) {
    if (typeof member !== "string" || member.length === 0) {
      refuse(`${description} carries ${JSON.stringify(member)}, which is not an identifier`);
    }
  }
}

/** The one place a document's bytes become a value: a body that is not JSON is refused by the same typed
 *  refusal every other unusable input gets, before any shape check and with no trace of the parser's own
 *  message -- never a raw `SyntaxError` escaping `JSON.parse`, and no excerpt, URL or status code smuggled
 *  into the sentence. The bytes decide; a header never does. */
function parseDocumentText(text) {
  try {
    return JSON.parse(text);
  } catch {
    refuse("document is not JSON");
  }
}

/** A `fetch` response's own body, parsed once. `text()` is preferred where the response offers it, because
 *  the body -- not the content type -- is what a static consumer tests; a response that only offers
 *  `json()` still has its own parse failure turned into the same refusal rather than leaking out. */
async function parseResponseBody(response) {
  if (typeof response.text === "function") {
    let body;
    try {
      body = await response.text();
    } catch {
      // A body that could not be *read* is not a body that failed to parse: the two are different
      // facts about the response, and the sentence a reader gets names the one that happened.
      refuse("the response body could not be read");
    }
    return parseDocumentText(body);
  }
  try {
    return await response.json();
  } catch {
    refuse("document is not JSON");
  }
}

/** Refuses a document carrying an own key outside the closed key set of the object that carries it, or an
 *  own key that object does not enumerate -- the two shapes `closed-key-sets.mjs` derives from the pinned
 *  `GraphSnapshotV1` schema, applied here, before an engine or a renderer sees anything. The walk is
 *  recursive over every object the schema closes, so the refused key is named by the route it sits at
 *  rather than by its own value: an undeclared key is a field no producer in this contract declared, and
 *  nothing in this module decides whether such a field would have been harmless. */
function validateClosedKeySets(document) {
  const offender = findUndeclaredKey(document, CLOSED_KEY_SETS);
  if (!offender) return;
  const carries = offender.enumerable
    ? `carries ${JSON.stringify(offender.key)}, a key outside its own closed key set`
    : `carries ${JSON.stringify(offender.key)}, a key it does not enumerate as its own`;
  refuse(`${offender.route} ${carries}; the pinned GraphSnapshotV1 schema declares every field of that object and no others`);
}

/** Validates every field a renderer or the drawer actually reads, so a document that would draw a blank
 *  panel, a folded-away node or a raw runtime error is refused here -- by the data source's own sentence,
 *  naming the field and the entry -- long before `mount` is called. This is the layer the engine's own
 *  guards can no longer speak for: those run inside `deriveScene`, i.e. after the explorer has already
 *  been built into its container, and their text is an engine `TypeError`'s, not a refusal. Nothing here
 *  re-checks what `validateSnapshotShape` already refused; it checks the *contents* of the arrays that
 *  check only proved were arrays. */
function validateRendererReadFields(document) {
  const { semantic, presentation } = document;

  for (const [index, node] of semantic.nodes.entries()) {
    if (!isPlainObject(node)) refuse(`semantic.nodes[${index}] is not an object`);
    const where = slot(node.id, "node", index);
    requireName(node.id, `${where} id`);
    requireString(node.label, `${where} label`);
    // The mark table keys the whole visual vocabulary on `kind`, and the pinned schema `$ref`s it to
    // `vocabularies_v1.json#/$defs/graph_node_kind`. The engine refuses a value outside that set in its
    // own sentence; this refuses it first, in this module's, so no value the contract does not declare a
    // kind ever reaches a mark table -- and a document that carries one never reaches `mount` at all.
    requireVocabularyMember(GRAPH_NODE_KINDS, node.kind, `${where} kind`);
    if (node.lens_membership !== undefined) requireIdentifierList(node.lens_membership, `${where} lens_membership`);
    // The engine reads a node's position out of `presentation.node_positions` by the node's own id, and
    // spreads it onto the scene: a missing entry, a two-number entry and a non-numeric entry all reach a
    // projection that would place the node nowhere. The engine refuses the same absence in its own words;
    // this refuses it first, with the document's own field names in the sentence.
    requireVector3(presentation.node_positions[node.id], `${where} has no recorded three-number position at presentation.node_positions[${JSON.stringify(node.id)}]; the engine never lays out`);
  }

  for (const [index, relation] of semantic.relations.entries()) {
    if (!isPlainObject(relation)) refuse(`semantic.relations[${index}] is not an object`);
    const where = slot(relation.id, "relation", index);
    requireName(relation.id, `${where} id`);
    // As with a node's kind: the stroke table keys on `family`, the pinned schema `$ref`s it to
    // `vocabularies_v1.json#/$defs/graph_relation_family`, and the engine's own refusal for a value
    // outside it is pre-empted here.
    requireVocabularyMember(GRAPH_RELATION_FAMILIES, relation.family, `${where} family`);
    requireName(relation.source, `${where} source`);
    requireName(relation.target, `${where} target`);
    if (relation.n_ary_configuration_ref !== undefined) requireName(relation.n_ary_configuration_ref, `${where} n_ary_configuration_ref`);
    if (relation.control_point !== undefined) requireVector3(relation.control_point, `${where} control_point`);
  }

  for (const [index, cluster] of presentation.visible_clusters.entries()) {
    if (!isPlainObject(cluster)) refuse(`presentation.visible_clusters[${index}] is not an object`);
    const where = slot(cluster.id, "cluster", index);
    requireName(cluster.id, `${where} id`);
    requireString(cluster.label, `${where} label`); // the engine lower-cases this label to read "truncated" off it.
    requireIdentifierList(cluster.node_ids, `${where} node_ids`);
  }

  for (const [index, lensState] of document.lens_states.entries()) {
    if (!isPlainObject(lensState)) refuse(`lens_states[${index}] is not an object`);
    const where = slot(lensState.lens_id, "lens", index);
    requireName(lensState.lens_id, `${where} lens_id`);
    requireName(lensState.version, `${where} version`);
    requireName(lensState.activation_reason, `${where} activation_reason`);
    requireIdentifierList(lensState.membership, `${where} membership`);
    if (lensState.emphasis !== undefined) {
      if (!isPlainObject(lensState.emphasis)) refuse(`${where} emphasis is not an object`);
      for (const [nodeId, value] of Object.entries(lensState.emphasis)) {
        if (typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1) {
          refuse(`${where} emphasis for ${JSON.stringify(nodeId)} is not a finite number within the unit interval`);
        }
      }
    }
  }

  for (const [index, path] of document.paths.entries()) {
    if (!isPlainObject(path)) refuse(`paths[${index}] is not an object`);
    const where = slot(path.id, "path", index);
    requireName(path.id, `${where} id`);
    requireString(path.title, `${where} title`);
    requireIdentifierList(path.ordered_node_ids, `${where} ordered_node_ids`);
    requireIdentifierList(path.relations, `${where} relations`);
    requireIdentifierList(path.citations, `${where} citations`);
    if (path.narration !== undefined) requireString(path.narration, `${where} narration`);
  }

  // Camera presets: the fields a 3D render reads. The list itself is legal empty -- a document that
  // records no camera is a document whose 3D view `mount` answers with a notice, never a refusal.
  for (const [index, preset] of presentation.camera_presets.entries()) {
    if (!isPlainObject(preset)) refuse(`presentation.camera_presets[${index}] is not an object`);
    const where = slot(preset.id, "camera preset", index);
    requireName(preset.id, `${where} id`);
    requireVector3(preset.position, `${where} position`);
    requireVector3(preset.target, `${where} target`);
    if (preset.label !== undefined) requireString(preset.label, `${where} label`);
  }

  for (const [index, source] of semantic.source_references.entries()) {
    if (!isPlainObject(source)) refuse(`semantic.source_references[${index}] is not an object`);
    const where = slot(source.id, "source reference", index);
    requireName(source.id, `${where} id`);
    requireString(source.work, `${where} work`);
    requireString(source.edition, `${where} edition`);
    if (source.manifestation_id !== undefined) requireName(source.manifestation_id, `${where} manifestation_id`);
    if (!isPlainObject(source.locator)) refuse(`${where} locator is missing`);
    requireString(source.locator.kind, `${where} locator kind`);
    if (source.locator.kind === "byte_range") {
      requireString(source.locator.content_digest, `${where} locator content_digest`);
      for (const edge of ["start_byte", "end_byte"]) {
        const value = source.locator[edge];
        if (!Number.isInteger(value) || value < 0) refuse(`${where} locator ${edge} is not a non-negative integer`);
      }
    }
    // A `human_anchor` is the one locator payload the drawer renders field by field, and the pinned
    // schema closes it to four string fields. A payload that is not an object, or whose own fields are
    // not strings, is refused here rather than stringified into `[object Object]` in the drawer.
    if (source.locator.human_anchor !== undefined) {
      if (!isPlainObject(source.locator.human_anchor)) refuse(`${where} locator human_anchor is not an object`);
      for (const [field, value] of Object.entries(source.locator.human_anchor)) {
        requireString(value, `${where} locator human_anchor ${field}`);
      }
    }
  }

  for (const [index, assertion] of semantic.assertions.entries()) {
    if (!isPlainObject(assertion)) refuse(`semantic.assertions[${index}] is not an object`);
    const where = slot(assertion.id, "assertion", index);
    requireName(assertion.id, `${where} id`);
    if (assertion.evidence !== undefined) requireIdentifierList(assertion.evidence, `${where} evidence`);
  }

  if (document.accessibility.reduced_motion_path !== undefined) {
    requireName(document.accessibility.reduced_motion_path, "accessibility.reduced_motion_path");
  }
}

/** Validates the shape `Engine.deriveScene` depends on and the public-safety invariants a viewer must
 *  never trust blindly from the bytes it was handed: every source reference actually marked exported,
 *  and one truthful, internally consistent producer. Nothing here recomputes the document's own digest
 *  or re-runs the contract verifier -- that is the projector and the contract suite's own job; this is
 *  the last, cheap refusal a static consumer owes itself before it ever derives a scene from the bytes. */
function validateSnapshotShape(document) {
  if (!isPlainObject(document)) refuse("the document is not an object");
  if (document.schema_version !== "1.0") {
    refuse(`unsupported schema_version: this document ${describeCarriedSchemaVersion(document.schema_version)}, and the viewer reads 1.0 only`);
  }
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

  // Last, and in this order: first the document's own contract (which keys its objects declare), then the
  // contents of the arrays the checks above only proved were arrays. Both are still the data source's own
  // refusals, and both land before `load` hands anything to an engine.
  validateClosedKeySets(document);
  validateRendererReadFields(document);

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
      raw = parseDocumentText(await readFile(this.filePath, "utf8"));
    } else {
      if (typeof fetch !== "function") {
        throw new Error("StaticGraphDataSource.load(url) requires a fetch implementation; none is available in this environment");
      }
      // A `fetch` that rejects -- an offline host, a connection the server drops, a request the browser
      // itself refuses -- is the one failure whose own text is the browser's ("Failed to fetch") rather
      // than this module's. It is turned into this module's sentence here, naming the path that could not
      // be reached and never the transport's own words, so every sentence the page can show for a failed
      // load is the data source's.
      let response;
      try {
        response = await fetch(this.url);
      } catch {
        refuse(`fetching ${this.url} did not reach the server; no response arrived`);
      }
      if (!response.ok) {
        throw new Error(`StaticGraphDataSource refuses this document: fetching ${this.url} returned status ${response.status}`);
      }
      raw = await parseResponseBody(response);
    }
    return validateSnapshotShape(raw);
  }
}
