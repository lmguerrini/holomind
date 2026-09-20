/** The `Engine`: a pure, deterministic derivation of the renderer-neutral scene model from one
 *  GraphSnapshotV1 document's `semantic`, `presentation`, `lens_states` and `paths`. It never lays out
 *  (positions come only from `presentation.node_positions`, A-05), never invents a node or a relation
 *  (every scene id traces back to a `semantic` id, A-01/A-06), and never carries an epistemic field into
 *  the scene (A-09): a scene node knows its id, label, kind, position, cluster memberships, lens
 *  membership and per-lens emphasis, and nothing about why an assertion earned the claim it did. */

import { GRAPH_NODE_KINDS, GRAPH_RELATION_FAMILIES, requireVocabularyMember } from "./vocabularies.mjs";

const EXPANSION_CLUSTER_ID = /^expansion:(.+):(\d+)$/;

function parseProvenanceFromNarration(narration) {
  if (typeof narration !== "string") return "UNKNOWN";
  if (narration.startsWith("CURATED — ")) return "CURATED";
  if (narration.startsWith("DERIVED — ")) return "DERIVED";
  return "UNKNOWN";
}

function requireArray(value, description) {
  if (!Array.isArray(value)) throw new Error(`${description} must be an array to derive a scene`);
  return value;
}

function deriveNodes(document) {
  const positions = document.presentation.node_positions;
  const nodesById = new Map();
  for (const node of requireArray(document.semantic.nodes, "semantic.nodes")) {
    const position = positions[node.id];
    if (!Array.isArray(position) || position.length !== 3) {
      throw new Error(`node ${JSON.stringify(node.id)} has no recorded three-number position; the engine never lays out`);
    }
    nodesById.set(node.id, {
      id: node.id,
      label: node.label,
      kind: requireVocabularyMember(GRAPH_NODE_KINDS, node.kind, `node ${node.id} kind`),
      position: [position[0], position[1], position[2]],
      clusters: [],
      lensMembership: [...(node.lens_membership ?? [])],
      emphasisByLens: {},
    });
  }
  return nodesById;
}

function deriveEdges(document) {
  return requireArray(document.semantic.relations, "semantic.relations").map((relation) => {
    const edge = {
      id: relation.id,
      family: requireVocabularyMember(GRAPH_RELATION_FAMILIES, relation.family, `relation ${relation.id} family`),
      source: relation.source,
      target: relation.target,
      controlPoint: Array.isArray(relation.control_point) ? [...relation.control_point] : null,
    };
    return edge;
  });
}

function deriveClusters(document, nodesById) {
  const contexts = [];
  const bridges = [];
  const expansionsBySeed = new Map();
  const all = [];
  for (const cluster of requireArray(document.presentation.visible_clusters, "presentation.visible_clusters")) {
    const nodeIds = requireArray(cluster.node_ids, `cluster ${cluster.id} node_ids`);
    const record = { id: cluster.id, label: cluster.label, nodeIds: [...nodeIds] };
    all.push(record);
    for (const nodeId of nodeIds) {
      const node = nodesById.get(nodeId);
      if (node) node.clusters.push(cluster.id);
    }
    const expansionMatch = EXPANSION_CLUSTER_ID.exec(cluster.id);
    if (expansionMatch) {
      const [, seedId, layerText] = expansionMatch;
      const layer = Number.parseInt(layerText, 10);
      const bucket = expansionsBySeed.get(seedId) ?? [];
      bucket.push({ layer, clusterId: cluster.id, label: cluster.label, nodeIds: [...nodeIds], truncated: cluster.label.toLowerCase().includes("truncated") });
      expansionsBySeed.set(seedId, bucket);
    } else if (cluster.id.startsWith("context:")) {
      contexts.push(record);
    } else if (cluster.id.startsWith("bridge:")) {
      bridges.push(record);
    }
  }
  for (const bucket of expansionsBySeed.values()) bucket.sort((a, b) => a.layer - b.layer);
  return { contexts, bridges, expansions: expansionsBySeed, all };
}

function deriveLensStates(document, nodesById) {
  return requireArray(document.lens_states, "lens_states").map((lensState) => {
    const membership = requireArray(lensState.membership, `lens ${lensState.lens_id} membership`);
    const emphasis = { ...(lensState.emphasis ?? {}) };
    for (const [nodeId, value] of Object.entries(emphasis)) {
      if (typeof value !== "number" || value < 0 || value > 1) {
        throw new Error(`lens ${lensState.lens_id} emphasis for ${nodeId} is not within the unit interval: ${value}`);
      }
      const node = nodesById.get(nodeId);
      if (node) node.emphasisByLens[lensState.lens_id] = value;
    }
    return {
      lensId: lensState.lens_id,
      version: lensState.version,
      activationReason: lensState.activation_reason,
      membership: [...membership],
      emphasis,
    };
  });
}

function derivePaths(document) {
  return requireArray(document.paths, "paths").map((path) => ({
    id: path.id,
    title: path.title,
    orderedNodeIds: [...requireArray(path.ordered_node_ids, `path ${path.id} ordered_node_ids`)],
    relations: [...requireArray(path.relations, `path ${path.id} relations`)],
    citations: [...requireArray(path.citations, `path ${path.id} citations`)],
    narration: path.narration ?? "",
    provenance: parseProvenanceFromNarration(path.narration),
  }));
}

/** The one pure derivation this module exists for: `document` in, scene model out, with no side effect
 *  and no dependency on anything but the document's own bytes. Calling it twice on the same document
 *  produces two deep-equal, byte-serialisable scenes (A-05's determinism). */
export function deriveScene(document) {
  const nodesById = deriveNodes(document);
  const edges = deriveEdges(document);
  const clusters = deriveClusters(document, nodesById);
  const lensStates = deriveLensStates(document, nodesById);
  const paths = derivePaths(document);

  return {
    snapshotId: document.snapshot_id,
    schemaVersion: document.schema_version,
    layoutSeed: document.presentation.layout_seed,
    cameraPresets: requireArray(document.presentation.camera_presets, "presentation.camera_presets").map((preset) => ({
      id: preset.id,
      label: preset.label ?? preset.id,
      position: [...preset.position],
      target: [...preset.target],
    })),
    nodes: [...nodesById.values()],
    edges,
    clusters,
    lensStates,
    paths,
    reducedMotionPath: document.accessibility.reduced_motion_path ?? null,
    textEquivalent: document.accessibility.text_equivalent,
    omittedEvidenceCount: document.provenance.omitted_private_evidence_count,
  };
}

/** A thin, stateful convenience around `deriveScene` for callers -- `mount`, the acceptance suite --
 *  that want to hold a document and its one derived scene together. */
export class Engine {
  constructor(document) {
    this.document = document;
    this.scene = deriveScene(document);
  }
}
