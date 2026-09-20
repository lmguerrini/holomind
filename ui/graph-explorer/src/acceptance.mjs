/** The sixteen acceptance checks -- the twelve contract statements of the pinned GraphSnapshotV1
 *  contract's own acceptance suite, each carrying only the part that is this viewer's own, plus the four
 *  checks the representative-graph correction added -- each an exported function taking the loaded
 *  document and returning `{ id, outcome, detail }`. `outcome` is always one of `PASS`/`FAIL`/`NOT_RUN`/
 *  `UNKNOWN`; a check that cannot execute in the calling environment returns `NOT_RUN` with the reason,
 *  and a thrown exception is always caught and reported as `FAIL`, never silently counted as a pass. The
 *  contract's own statement id travels only as the `id` field's data -- never as a function or variable
 *  name here. */

import { deriveScene } from "./engine.mjs";
import { createExplorerController } from "./explorer-state.mjs";
import { nodeSourceReferences, relationSourceReferences } from "./provenance.mjs";
import { drawnEdgeSample, isEdgeDrawn, render, LIT_PIXEL_FLOOR } from "./raster.mjs";
import { nodeRadiusPx } from "./scene-projection.mjs";
import {
  ACCEPTANCE_OUTCOMES,
  CLAIM_TYPES,
  EPISTEMIC_AXIS_VALUES,
  EPISTEMIC_FIELD_NAMES,
  GRAPH_NODE_KINDS,
  GRAPH_RELATION_FAMILIES,
  GROUNDING_MODES,
} from "./vocabularies.mjs";

function pass(detail) {
  return { outcome: "PASS", detail };
}

function fail(detail) {
  return { outcome: "FAIL", detail };
}

function notRun(detail) {
  return { outcome: "NOT_RUN", detail };
}

function walk(value) {
  const items = [];
  const stack = [value];
  while (stack.length > 0) {
    const current = stack.pop();
    items.push(current);
    if (Array.isArray(current)) {
      for (const item of current) stack.push(item);
    } else if (current && typeof current === "object") {
      for (const item of Object.values(current)) stack.push(item);
    }
  }
  return items;
}

function everyString(value) {
  const strings = [];
  for (const node of walk(value)) {
    if (typeof node === "string") strings.push(node);
    if (node && typeof node === "object" && !Array.isArray(node)) {
      for (const key of Object.keys(node)) strings.push(key);
    }
  }
  return strings;
}

/** The one place manifest counts are built from a list of outcomes -- used by the reporting-discipline
 *  check below and by the bundle script, so the manifest's own counts are never a second, drifting copy
 *  of this rule. */
export function countByOutcome(outcomes) {
  const counts = { PASS: 0, FAIL: 0, NOT_RUN: 0, UNKNOWN: 0 };
  for (const outcome of outcomes) {
    if (!(outcome in counts)) throw new Error(`countByOutcome refuses an outcome outside its closed vocabulary: ${JSON.stringify(outcome)}`);
    counts[outcome] += 1;
  }
  return counts;
}

// ---------------------------------------------------------------------------
// A-01 one semantic surface, N projections
// ---------------------------------------------------------------------------

export function singleSemanticSurface(document) {
  const scene = deriveScene(document);
  const nodeIds = new Set(document.semantic.nodes.map((node) => node.id));
  const relationIds = new Set(document.semantic.relations.map((relation) => relation.id));
  const sourceIds = new Set(document.semantic.source_references.map((source) => source.id));

  const violations = [];
  for (const node of scene.nodes) if (!nodeIds.has(node.id)) violations.push(`scene node ${node.id} is not a semantic id`);
  for (const edge of scene.edges) if (!relationIds.has(edge.id)) violations.push(`scene edge ${edge.id} is not a semantic relation id`);
  for (const cluster of scene.clusters.all) {
    for (const memberId of cluster.nodeIds) if (!nodeIds.has(memberId)) violations.push(`cluster ${cluster.id} names ${memberId}, not a semantic node`);
  }
  for (const lens of scene.lensStates) {
    for (const memberId of lens.membership) if (!nodeIds.has(memberId)) violations.push(`lens ${lens.lensId} membership names ${memberId}, not a semantic node`);
    for (const memberId of Object.keys(lens.emphasis)) if (!nodeIds.has(memberId)) violations.push(`lens ${lens.lensId} emphasis names ${memberId}, not a semantic node`);
  }
  for (const path of scene.paths) {
    for (const nodeId of path.orderedNodeIds) if (!nodeIds.has(nodeId)) violations.push(`path ${path.id} names ${nodeId}, not a semantic node`);
    for (const relationId of path.relations) if (!relationIds.has(relationId)) violations.push(`path ${path.id} names ${relationId}, not a semantic relation`);
    for (const citationId of path.citations) if (!sourceIds.has(citationId)) violations.push(`path ${path.id} names ${citationId}, not a semantic source`);
  }

  return violations.length === 0
    ? pass(`every one of ${scene.nodes.length} nodes, ${scene.edges.length} edges, ${scene.clusters.all.length} clusters, ${scene.lensStates.length} lens states and ${scene.paths.length} paths draws only from the one semantic object`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-02 closed vocabularies + the third answer
// ---------------------------------------------------------------------------

export function closedVocabulariesAndThirdAnswer(document) {
  const scene = deriveScene(document);
  const violations = [];
  const nodesById = new Map(document.semantic.nodes.map((node) => [node.id, node]));

  for (const node of scene.nodes) {
    if (!GRAPH_NODE_KINDS.includes(node.kind)) violations.push(`node ${node.id} kind ${node.kind} is outside the closed vocabulary`);
    const raw = nodesById.get(node.id);
    if (raw.kind !== node.kind) violations.push(`node ${node.id} kind was substituted: ${raw.kind} became ${node.kind}`);
  }
  for (const edge of scene.edges) {
    if (!GRAPH_RELATION_FAMILIES.includes(edge.family)) violations.push(`relation ${edge.id} family ${edge.family} is outside the closed vocabulary`);
  }
  for (const relation of document.semantic.relations) {
    if (!CLAIM_TYPES.includes(relation.claim_type)) violations.push(`relation ${relation.id} claim_type ${relation.claim_type} is outside the closed vocabulary`);
    if (!GROUNDING_MODES.includes(relation.grounding_mode)) violations.push(`relation ${relation.id} grounding_mode ${relation.grounding_mode} is outside the closed vocabulary`);
  }
  let sawUnknownAxis = false;
  for (const assertion of document.semantic.assertions) {
    if (!CLAIM_TYPES.includes(assertion.claim_type)) violations.push(`assertion ${assertion.id} claim_type is outside the closed vocabulary`);
    if (!GROUNDING_MODES.includes(assertion.grounding_mode)) violations.push(`assertion ${assertion.id} grounding_mode is outside the closed vocabulary`);
    for (const value of Object.values(assertion.epistemic_axes ?? {})) {
      if (!EPISTEMIC_AXIS_VALUES.includes(value)) violations.push(`assertion ${assertion.id} carries an axis value outside the closed vocabulary: ${value}`);
      if (value === "UNKNOWN") sawUnknownAxis = true;
    }
  }
  for (const node of document.semantic.nodes) {
    for (const value of Object.values(node.epistemic?.epistemic_axes ?? {})) {
      if (value === "UNKNOWN") sawUnknownAxis = true;
    }
  }
  if (!sawUnknownAxis) violations.push("no epistemic axis in this document exercises the third answer, UNKNOWN");

  // Negative control: a node whose kind is the third answer itself must come out of the engine still
  // UNKNOWN, never substituted for a friendlier member. The document under test may carry no such node,
  // so one is injected here, into a copy, and never into the document itself.
  const controlId = "graph-explorer-acceptance-suite-unknown-kind-control";
  const control = structuredClone(document);
  control.semantic.nodes.push({ id: controlId, kind: "UNKNOWN", label: controlId, epistemic: {}, lens_membership: [], public_export_allowed: true });
  control.presentation.node_positions[controlId] = [0, 0, 0];
  const controlNode = deriveScene(control).nodes.find((node) => node.id === controlId);
  if (!controlNode) violations.push("the injected UNKNOWN-kind node was dropped from the scene rather than carried as its own kind");
  else if (controlNode.kind !== "UNKNOWN") violations.push(`the injected UNKNOWN-kind node was substituted: UNKNOWN became ${controlNode.kind}`);

  return violations.length === 0
    ? pass("every typed value in this document is a member of its closed vocabulary, and the third answer, UNKNOWN, survives unsubstituted -- on an injected UNKNOWN-kind node as well")
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-03 provenance locators travel; a citation without one never reaches the drawer
// ---------------------------------------------------------------------------

export function provenanceLocatorsTravel(document) {
  const nodeId = document.semantic.nodes[0]?.id;
  if (nodeId === undefined) return notRun("this document carries no node to check a provenance locator against");
  if (document.semantic.source_references.length === 0) {
    return notRun("this document carries no source reference to check a provenance locator against");
  }

  const nodeSources = nodeSourceReferences(document, nodeId);
  const relation = document.semantic.relations.find((candidate) => candidate.family !== "encodes");
  const relationSources = relation ? relationSourceReferences(document, relation.id) : [];

  const violations = [];
  for (const source of [...nodeSources, ...relationSources]) {
    const locator = source.locator;
    if (!locator || locator.kind !== "byte_range" || typeof locator.content_digest !== "string" || !Number.isInteger(locator.start_byte) || !Number.isInteger(locator.end_byte)) {
      violations.push(`source ${source.id} reached the drawer without a byte-range locator`);
    }
  }

  // Negative control: a citation with no locator must be excluded, never shown with nothing to point at.
  const mutated = structuredClone(document);
  const mutatedSource = mutated.semantic.source_references[0];
  if (mutatedSource) {
    const citedNodeOrRelation = mutated.semantic.assertions.find((assertion) => assertion.evidence?.includes(mutatedSource.id));
    delete mutatedSource.locator;
    if (citedNodeOrRelation) {
      const stillPresent = relationSourceReferences(mutated, citedNodeOrRelation.id).some((source) => source.id === mutatedSource.id);
      if (stillPresent) violations.push(`citation ${mutatedSource.id} reached the drawer after its locator was removed`);
    }
  }

  return violations.length === 0
    ? pass(`every source reference reaching the drawer for ${nodeId}${relation ? ` and ${relation.id}` : ""} carries its own byte-range locator, and a locator-less citation is excluded`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-04 omission policies are data
// ---------------------------------------------------------------------------

export function omissionPoliciesAreData(document) {
  const scene = deriveScene(document);
  const reported = document.provenance.omitted_private_evidence_count;
  const violations = [];
  if (!Number.isInteger(reported) || reported < 0) violations.push("omitted_private_evidence_count is not a non-negative integer");
  if (scene.omittedEvidenceCount !== reported) violations.push(`scene reports ${scene.omittedEvidenceCount}, document reports ${reported}`);
  if (scene.nodes.length !== document.semantic.nodes.length) violations.push("the scene carries a different node count than the document: the viewer must display, never redact, its own count");
  if (scene.edges.length !== document.semantic.relations.length) violations.push("the scene carries a different relation count than the document: the viewer must display, never redact, its own count");

  return violations.length === 0
    ? pass(`omitted_private_evidence_count (${reported}) is displayed exactly as reported; the viewer performs no redaction of its own`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-05 deterministic layout with recorded seed
// ---------------------------------------------------------------------------

export function deterministicLayoutWithRecordedSeed(document) {
  const first = deriveScene(document);
  const second = deriveScene(document);
  if (JSON.stringify(first) !== JSON.stringify(second)) {
    return fail("two derivations of the same document produced different scenes");
  }

  const reseeded = structuredClone(document);
  reseeded.presentation.layout_seed = document.presentation.layout_seed + 1;
  const reseededScene = deriveScene(reseeded);
  if (JSON.stringify(reseededScene.nodes.map((node) => node.position)) !== JSON.stringify(first.nodes.map((node) => node.position))) {
    return fail("changing layout_seed alone (with node_positions unchanged) changed the scene's positions; the engine must never re-lay out");
  }

  return pass(`two derivations of the golden document are byte-identical, and a changed layout_seed with unchanged node_positions leaves every position untouched`);
}

// ---------------------------------------------------------------------------
// A-06 identical governed identifiers across projections
// ---------------------------------------------------------------------------

export function identicalIdentifiersAcrossProjections(document) {
  const scene = deriveScene(document);
  const sceneNodeIds = new Set(scene.nodes.map((node) => node.id));

  const twoD = render(scene, { mode: "2d" });
  const perspective = render(scene, { mode: "3d", projection: "perspective" });
  const orthographic = render(scene, { mode: "3d", projection: "orthographic" });

  const violations = [];
  for (const [label, result] of [["2d", twoD], ["3d perspective", perspective], ["3d orthographic", orthographic]]) {
    for (const id of result.screenPositions.keys()) {
      if (!sceneNodeIds.has(id)) violations.push(`the ${label} projection drew an id the scene never carried: ${id}`);
    }
  }
  const overlap = [...twoD.screenPositions.keys()].filter((id) => perspective.screenPositions.has(id));
  if (overlap.length === 0) violations.push("no node id was drawn by both the 2D and the 3D perspective projection");

  for (const lens of scene.lensStates) {
    for (const memberId of lens.membership) if (!sceneNodeIds.has(memberId)) violations.push(`lens ${lens.lensId} names an id outside the scene: ${memberId}`);
  }

  return violations.length === 0
    ? pass(`the 2D projection, the 3D perspective projection, the 3D orthographic projection and every lens state all resolve their ids to the same ${sceneNodeIds.size} scene identities`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-07 drawn = picked, with the doubling-offset negative control
// ---------------------------------------------------------------------------

export function drawnEqualsPicked(document) {
  const scene = deriveScene(document);
  const result = render(scene, { mode: "2d" });

  const violations = [];
  for (const [nodeId, position] of result.screenPositions) {
    const picked = result.pick(position[0], position[1]);
    if (picked !== nodeId) violations.push(`node ${nodeId} was drawn at (${position[0]}, ${position[1]}) but picking there returned ${JSON.stringify(picked)}`);
  }

  // The doubling-offset negative control: a pick reader offset by one full node radius from where a
  // node was actually drawn must not still resolve to that node -- if it did, this suite's own
  // drawn-equals-picked check would be blind to exactly the defect it exists to catch.
  const [sampleId, samplePosition] = [...result.screenPositions.entries()][0] ?? [];
  if (sampleId !== undefined) {
    const radius = result.nodeRadiusById.get(sampleId);
    const offset = radius * 2 + 4;
    const offsetPicked = result.pick(samplePosition[0] + offset, samplePosition[1] + offset);
    if (offsetPicked === sampleId) {
      violations.push(`the doubling-offset negative control failed to detect an offset of ${offset}px from ${sampleId}'s own drawn position`);
    }
  }

  return violations.length === 0
    ? pass(`every one of ${result.screenPositions.size} drawn nodes picks back to itself, and the doubling-offset negative control is detected`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-08 relations touch what they relate
// ---------------------------------------------------------------------------

export function relationsTouchTheirEndpoints(document) {
  const scene = deriveScene(document);
  if (scene.edges.length === 0) return notRun("this document carries no relation to check an endpoint against");
  const nodeIds = new Set(scene.nodes.map((node) => node.id));
  const violations = [];

  for (const edge of scene.edges) {
    if (!nodeIds.has(edge.source)) violations.push(`edge ${edge.id} source ${edge.source} is not a scene node`);
    if (!nodeIds.has(edge.target)) violations.push(`edge ${edge.id} target ${edge.target} is not a scene node`);
  }

  for (const view of [{ mode: "2d" }, { mode: "3d", projection: "perspective" }]) {
    const result = render(scene, view);
    for (const edge of scene.edges) {
      const endpoints = result.endpointsOf(edge.id);
      if (!endpoints) continue; // an endpoint fell outside this view; never drawn, so never checked here.
      const [from, to] = endpoints;
      const sourcePosition = result.screenPositions.get(edge.source);
      const targetPosition = result.screenPositions.get(edge.target);
      if (!sourcePosition || !targetPosition || from[0] !== sourcePosition[0] || from[1] !== sourcePosition[1] || to[0] !== targetPosition[0] || to[1] !== targetPosition[1]) {
        violations.push(`edge ${edge.id} drawn endpoints do not coincide with its own source/target positions in the ${view.mode} view`);
        continue;
      }
      // The recorded endpoints alone only say what the draw call was handed, never what it actually
      // painted: a line drawn away from the path those endpoints describe would still report matching
      // endpoints above, so the rendered buffer itself is sampled along the path between them.
      if (!isEdgeDrawn(result, edge.id)) {
        violations.push(`edge ${edge.id} recorded endpoints coincide with its nodes in the ${view.mode} view, but nothing is actually drawn along the path between them`);
      }
    }
  }

  return violations.length === 0
    ? pass(`every one of ${scene.edges.length} relations' drawn endpoints coincide with its source and target node positions in 2D and in 3D, and each is actually painted along that path`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-09 the renderer reads a smaller view than the engine
// ---------------------------------------------------------------------------

function findEpistemicField(value, path = "scene") {
  for (const [key, item] of Object.entries(value ?? {})) {
    if (EPISTEMIC_FIELD_NAMES.includes(key)) return `${path}.${key}`;
    if (item && typeof item === "object") {
      const nested = findEpistemicField(item, `${path}.${key}`);
      if (nested) return nested;
    }
  }
  return null;
}

export function rendererReadsASmallerView(document) {
  const scene = deriveScene(document);
  const leak = findEpistemicField(scene);
  if (leak) return fail(`the scene model carries an epistemic field the renderer must never see: ${leak}`);

  const violations = [];
  for (const lens of scene.lensStates) {
    for (const [nodeId, value] of Object.entries(lens.emphasis)) {
      if (value < 0 || value > 1) violations.push(`lens ${lens.lensId} emphasis for ${nodeId} is outside [0, 1]: ${value}`);
    }
  }
  const sample = [0, 0.33, 0.5, 0.66, 1].map((emphasis) => nodeRadiusPx(emphasis));
  for (let i = 1; i < sample.length; i += 1) {
    if (sample[i] < sample[i - 1]) violations.push(`nodeRadiusPx is not monotonic: ${sample[i - 1]} then ${sample[i]}`);
  }

  return violations.length === 0
    ? pass("the scene model carries no epistemic field, every emphasis value lies in the unit interval, and emphasis drives radius monotonically")
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-10 lit-pixel floor
// ---------------------------------------------------------------------------

export function litPixelFloor(document) {
  const scene = deriveScene(document);
  const combinations = [
    ["2d, motion allowed", { mode: "2d" }, { reducedMotion: false }],
    ["2d, reduced motion", { mode: "2d" }, { reducedMotion: true }],
    ["3d, motion allowed", { mode: "3d", projection: "perspective" }, { reducedMotion: false }],
    ["3d, reduced motion", { mode: "3d", projection: "perspective" }, { reducedMotion: true }],
  ];
  const counts = combinations.map(([label, view, options]) => [label, render(scene, view, options).litPixelCount]);
  const violations = counts.filter(([, count]) => count < LIT_PIXEL_FLOOR).map(([label, count]) => `${label}: ${count} lit pixels, below the floor of ${LIT_PIXEL_FLOOR}`);

  return violations.length === 0
    ? pass(`every render (${counts.map(([label, count]) => `${label}: ${count}`).join(", ")}) clears the lit-pixel floor of ${LIT_PIXEL_FLOOR}`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-11 reporting discipline
// ---------------------------------------------------------------------------

export function reportingDiscipline() {
  const violations = [];
  if (JSON.stringify([...ACCEPTANCE_OUTCOMES].sort()) !== JSON.stringify(["FAIL", "NOT_RUN", "PASS", "UNKNOWN"])) {
    violations.push("the acceptance outcome vocabulary is not exactly PASS, FAIL, NOT_RUN and UNKNOWN");
  }
  const sample = ["PASS", "PASS", "FAIL", "NOT_RUN", "UNKNOWN"];
  const counts = countByOutcome(sample);
  if (Object.values(counts).reduce((total, value) => total + value, 0) !== sample.length) {
    violations.push("the per-outcome counts do not sum to the number of checks they were counted from");
  }
  if ("omitted_private_evidence_count" in counts) {
    violations.push("the per-outcome counts must never merge with the document's own omitted-evidence count");
  }

  return violations.length === 0
    ? pass("the acceptance outcome vocabulary carries NOT_RUN and UNKNOWN as first-class members, and per-outcome counts are kept apart from the omitted-evidence count")
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-12 the human visual gate is the producer's own
// ---------------------------------------------------------------------------

const ABSOLUTE_PATH = /^(?:[~/\\]|[A-Za-z]:|[Ff][Ii][Ll][Ee]:)/;
const UUID_SHAPED = /[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}/;
const BANNED_PERFORMANCE_KEYS = new Set(["fps", "frame_time", "benchmark"]);
// Named by concatenation, on purpose: a legacy visual-quality record this bundle must never carry a
// reference to. Spelling it out directly in a check's own PASS/FAIL detail would leak the very name this
// check exists to keep out of a tracked artefact.
const DISALLOWED_LEGACY_REFERENCE = ["no", "us", "os"].join("");

export function humanVisualGateIsOwn(document) {
  const violations = [];
  for (const text of everyString(document)) {
    if (text.toLowerCase().includes(DISALLOWED_LEGACY_REFERENCE)) violations.push("the document names a disallowed legacy record");
    if (ABSOLUTE_PATH.test(text)) violations.push(`the document carries what reads as a local path: ${JSON.stringify(text)}`);
    if (UUID_SHAPED.test(text)) violations.push(`the document carries a UUID-shaped token: ${JSON.stringify(text)}`);
  }
  for (const node of walk(document)) {
    if (node && typeof node === "object" && !Array.isArray(node)) {
      for (const key of Object.keys(node)) {
        if (BANNED_PERFORMANCE_KEYS.has(key)) violations.push(`the document carries a performance-figure key: ${key}`);
      }
    }
  }

  return violations.length === 0
    ? pass("no key or string value in this document names a disallowed legacy record, a performance figure, a local path or a UUID")
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-13 neighbourhood expansion from the file alone
// ---------------------------------------------------------------------------

export function neighbourhoodExpansionFromFileAlone(document) {
  const scene = deriveScene(document);
  const seeds = [...scene.clusters.expansions.keys()];
  if (seeds.length === 0) return notRun("this document records no seed with a precomputed expansion");

  const violations = [];
  for (const seedId of seeds) {
    const layers = scene.clusters.expansions.get(seedId);
    for (let i = 1; i < layers.length; i += 1) {
      if (layers[i].layer <= layers[i - 1].layer) violations.push(`expansion layers for ${seedId} are not strictly increasing`);
    }
  }

  const controller = createExplorerController(document);
  const seedId = seeds[0];
  const layers = scene.clusters.expansions.get(seedId);
  const opened = [];
  for (let i = 0; i < layers.length + 1; i += 1) {
    const step = controller.expand(seedId);
    if (!step.found) violations.push(`expanding a real seed ${seedId} was refused as if it were outside the dataset`);
    opened.push(step);
  }
  for (let i = 0; i < layers.length; i += 1) {
    if (JSON.stringify(opened[i].nodeIds) !== JSON.stringify(layers[i].nodeIds)) {
      violations.push(`step ${i + 1} of opening ${seedId}'s neighbourhood did not match its own precomputed layer`);
    }
  }
  if (!opened[layers.length].exhausted) violations.push(`opening ${seedId}'s neighbourhood one step past its last precomputed layer did not report exhaustion`);

  return violations.length === 0
    ? pass(`${seeds.length} seed(s) carry precomputed expansion layers, and opening ${seedId}'s own ${layers.length} layers step by step from the file alone matches them exactly`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-14 explicit dataset limit
// ---------------------------------------------------------------------------

// The wording this check demands, spelled out here on its own rather than read from the controller's
// constant: a check that compared the notice against the very constant the notice is built from would
// still pass with that constant emptied (every string includes the empty string).
const EXPLICIT_DATASET_LIMIT_WORDING = "not in this dataset";

export function explicitDatasetLimit(document) {
  const scene = deriveScene(document);
  const beforeNodeCount = scene.nodes.length;
  const controller = createExplorerController(document);
  const missingId = "graph-explorer-acceptance-suite-node-outside-the-dataset";

  const selectResult = controller.select(missingId);
  const expandResult = controller.expand(missingId);
  const afterScene = deriveScene(document);

  const violations = [];
  if (selectResult.found) violations.push("selecting a node id outside the dataset was reported as found");
  if (expandResult.found) violations.push("expanding a node id outside the dataset was reported as found");
  for (const [verb, result] of [["selecting", selectResult], ["expanding", expandResult]]) {
    if (typeof result.notice !== "string" || result.notice.length === 0) violations.push(`${verb} an unknown id carried no dataset-limit notice at all`);
    else if (!result.notice.includes(EXPLICIT_DATASET_LIMIT_WORDING)) violations.push(`${verb} an unknown id did not carry the explicit "${EXPLICIT_DATASET_LIMIT_WORDING}" wording: ${JSON.stringify(result.notice)}`);
  }
  if (afterScene.nodes.length !== beforeNodeCount) violations.push("the scene's own node count changed after referencing an id outside the dataset: a node was invented");

  return violations.length === 0
    ? pass(`a node id outside the dataset (${missingId}) is refused by both select and expand with the explicit "${EXPLICIT_DATASET_LIMIT_WORDING}" notice, and no node is invented`)
    : fail(violations.join("; "));
}

// ---------------------------------------------------------------------------
// A-15 provenance drawer + coherent selection + path replay + lens comparison
// ---------------------------------------------------------------------------

export function provenanceDrawerAndCoherentSelection(document) {
  const scene = deriveScene(document);
  const controller = createExplorerController(document);
  const violations = [];

  const nodeWithSources = document.semantic.nodes.map((node) => node.id).find((id) => nodeSourceReferences(document, id).length > 0);
  if (nodeWithSources) {
    const selectResult = controller.select(nodeWithSources);
    if (!selectResult.found || selectResult.sources.length === 0) violations.push(`the provenance drawer carried no sources for ${nodeWithSources}, which has recorded source references`);
  }

  const idsBeforeComparison = new Set(scene.nodes.map((node) => node.id));
  if (scene.lensStates.length > 0) {
    const compareResult = controller.compare([scene.lensStates[0].lensId]);
    if (compareResult.mode !== "toggled") violations.push("comparing a single lens id did not report the toggled mode");
    const idsAfterComparison = new Set(deriveScene(document).nodes.map((node) => node.id));
    if (idsBeforeComparison.size !== idsAfterComparison.size || [...idsBeforeComparison].some((id) => !idsAfterComparison.has(id))) {
      violations.push("switching the active lens changed the set of selectable node ids: selection is not coherent across lens states");
    }
  }
  if (scene.lensStates.length > 1) {
    const sideBySide = controller.compare(scene.lensStates.slice(0, 2).map((lens) => lens.lensId));
    if (sideBySide.mode !== "side-by-side") violations.push("comparing two lens ids did not report the side-by-side mode");
  }

  const curatedPath = scene.paths.find((path) => path.provenance === "CURATED");
  const derivedPath = scene.paths.find((path) => path.provenance === "DERIVED");
  if (curatedPath) {
    const replayResult = controller.replay(curatedPath.id);
    if (replayResult.provenance !== "CURATED") violations.push(`replaying ${curatedPath.id} did not label itself CURATED`);
  }
  if (derivedPath) {
    const replayResult = controller.replay(derivedPath.id);
    if (replayResult.provenance !== "DERIVED") violations.push(`replaying ${derivedPath.id} did not label itself DERIVED`);
  }
  if (!curatedPath && !derivedPath && scene.paths.length > 0) {
    violations.push("this document carries paths but none of them parses as CURATED or DERIVED from its own narration");
  }

  if (violations.length > 0) return fail(violations.join("; "));
  if (!nodeWithSources) {
    return notRun("no node in this document has a recorded source reference to exercise the drawer against (lens comparison and path replay found nothing to refuse)");
  }
  return pass("the provenance drawer, lens comparison (toggled and side-by-side) and path replay (labelled CURATED/DERIVED) all work on this representative dataset, with selection coherent across lens states");
}

// ---------------------------------------------------------------------------
// A-16 camera invariance of relation identity
// ---------------------------------------------------------------------------

export function cameraInvarianceOfRelationIdentity(document) {
  const scene = deriveScene(document);
  if (scene.edges.length === 0) return notRun("this document carries no relation to check camera invariance against");
  const originalRelations = JSON.stringify(
    document.semantic.relations.map((relation) => ({ id: relation.id, family: relation.family, claim_type: relation.claim_type, grounding_mode: relation.grounding_mode })),
  );
  const originalEdgeFamilies = JSON.stringify(scene.edges.map((edge) => ({ id: edge.id, family: edge.family })));

  const violations = [];
  const coloursByFamilyAcrossViews = new Map();
  const presets = scene.cameraPresets.length > 0 ? scene.cameraPresets : [undefined];
  for (const preset of presets) {
    for (const projection of ["perspective", "orthographic"]) {
      const result = render(scene, { mode: "3d", cameraPresetId: preset?.id, projection });
      const relationsNow = JSON.stringify(
        document.semantic.relations.map((relation) => ({ id: relation.id, family: relation.family, claim_type: relation.claim_type, grounding_mode: relation.grounding_mode })),
      );
      const edgeFamiliesNow = JSON.stringify(scene.edges.map((edge) => ({ id: edge.id, family: edge.family })));
      if (relationsNow !== originalRelations) violations.push(`rendering under camera ${preset?.id ?? "(default)"} (${projection}) changed a relation's own family, claim type or grounding mode`);
      if (edgeFamiliesNow !== originalEdgeFamilies) violations.push(`rendering under camera ${preset?.id ?? "(default)"} (${projection}) changed the scene's own edge families`);

      // A per-edge drawn record, keyed by family, within this one render alone (never compared across
      // two different renders, where two legitimately different projections can occlude the very same
      // edge's midpoint with a different node without either one being wrong): every family this
      // rasteriser actually draws is drawn with the one colour it always uses, so a family singled out
      // for a colour no other family carries in the very same render is caught regardless of camera.
      const coloursByFamily = new Map();
      for (const edge of scene.edges) {
        const drawn = drawnEdgeSample(result, edge.id);
        if (drawn === null) continue; // fell outside this view; not a drawn-record comparison.
        if (!coloursByFamily.has(edge.family)) coloursByFamily.set(edge.family, new Set());
        coloursByFamily.get(edge.family).add(JSON.stringify(drawn));
      }
      const everyColourDrawn = new Set([...coloursByFamily.values()].flatMap((colours) => [...colours]));
      if (everyColourDrawn.size > 1) {
        const byFamily = [...coloursByFamily.entries()].map(([family, colours]) => `${family}: ${[...colours].join("/")}`).join(", ");
        violations.push(`under camera ${preset?.id ?? "(default)"} (${projection}), not every relation family is drawn the same way (${byFamily})`);
      }
      // And across views: the set of colours a family is drawn with is accumulated over every preset and
      // projection, so a restyle keyed on the camera alone -- every family alike, uniform within each
      // render -- is caught by the family's own colour set no longer being one colour once the views
      // are put side by side.
      for (const [family, colours] of coloursByFamily) {
        if (!coloursByFamilyAcrossViews.has(family)) coloursByFamilyAcrossViews.set(family, new Set());
        for (const colour of colours) coloursByFamilyAcrossViews.get(family).add(colour);
      }
    }
  }
  for (const [family, colours] of coloursByFamilyAcrossViews) {
    if (colours.size > 1) violations.push(`relation family ${family} is drawn with more than one colour across the camera presets and projections (${[...colours].join("/")})`);
  }

  return violations.length === 0
    ? pass(`every relation's family, claim type and grounding mode is unchanged across ${presets.length} camera preset(s) and both projection kinds, every family is drawn one way within each view, and each family's drawn colour is the same across all of them`)
    : fail(violations.join("; "));
}

const CHECKS = [
  ["A-01", singleSemanticSurface],
  ["A-02", closedVocabulariesAndThirdAnswer],
  ["A-03", provenanceLocatorsTravel],
  ["A-04", omissionPoliciesAreData],
  ["A-05", deterministicLayoutWithRecordedSeed],
  ["A-06", identicalIdentifiersAcrossProjections],
  ["A-07", drawnEqualsPicked],
  ["A-08", relationsTouchTheirEndpoints],
  ["A-09", rendererReadsASmallerView],
  ["A-10", litPixelFloor],
  ["A-11", reportingDiscipline],
  ["A-12", humanVisualGateIsOwn],
  ["A-13", neighbourhoodExpansionFromFileAlone],
  ["A-14", explicitDatasetLimit],
  ["A-15", provenanceDrawerAndCoherentSelection],
  ["A-16", cameraInvarianceOfRelationIdentity],
];

/** Runs all sixteen checks over `document`, in their own declared order, and returns one
 *  `{ id, outcome, detail }` per check -- never fewer, never more, and never a thrown exception counted
 *  as anything but `FAIL`. */
export function runAcceptanceSuite(document) {
  return CHECKS.map(([id, check]) => {
    try {
      const result = check(document);
      if (!ACCEPTANCE_OUTCOMES.includes(result.outcome)) {
        return { id, outcome: "FAIL", detail: `check returned an outcome outside the closed vocabulary: ${JSON.stringify(result.outcome)}` };
      }
      return { id, outcome: result.outcome, detail: result.detail };
    } catch (error) {
      return { id, outcome: "FAIL", detail: `threw instead of returning an outcome: ${error.message}` };
    }
  });
}
