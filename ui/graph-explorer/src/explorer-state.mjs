/** The renderer-agnostic controller behind every mounted explorer: selection, path replay, lens
 *  comparison and precomputed neighbourhood expansion, all read straight from the one `Engine`-derived
 *  scene and the document it came from. Nothing here touches a canvas or a DOM node, so `mount` can
 *  layer drawing on top of it and the acceptance suite can exercise the same state machine headlessly,
 *  with no browser and no fake rendering surface required. */

import { Engine } from "./engine.mjs";
import { nodeSourceReferences, relationSourceReferences } from "./provenance.mjs";

export const NOT_IN_DATASET_NOTICE = "not in this dataset";

function describeSourceReferences(sources) {
  return sources.map((source) => ({
    id: source.id,
    work: source.work,
    edition: source.edition,
    manifestationId: source.manifestation_id,
    locator: { ...source.locator },
  }));
}

/** Builds one controller over `document`. `select`, `expand`, `replay` and `compare` are exactly the
 *  four capabilities `mount`'s own return value exposes; `mount` wraps each one with the drawing calls
 *  the same action implies, but the decision of what happened is made here, once. */
export function createExplorerController(document) {
  const engine = new Engine(document);
  const { scene } = engine;
  const nodeIds = new Set(scene.nodes.map((node) => node.id));
  const pathById = new Map(scene.paths.map((path) => [path.id, path]));
  const lensIds = new Set(scene.lensStates.map((lens) => lens.lensId));

  const state = {
    selectedId: null,
    selectedRelationId: null,
    activeLensId: null,
    comparisonLensIds: [],
    expandedLayerBySeed: new Map(),
    datasetLimitNotice: null,
    lastReplay: null,
    lastExpansion: null,
  };

  function select(id) {
    if (!nodeIds.has(id)) {
      state.datasetLimitNotice = `${NOT_IN_DATASET_NOTICE}: ${id}`;
      return { found: false, id, notice: state.datasetLimitNotice };
    }
    state.datasetLimitNotice = null;
    state.selectedId = id;
    state.selectedRelationId = null;
    return { found: true, id, sources: describeSourceReferences(nodeSourceReferences(document, id)) };
  }

  function selectRelation(id) {
    const knownRelationIds = new Set(scene.edges.map((edge) => edge.id));
    if (!knownRelationIds.has(id)) {
      state.datasetLimitNotice = `${NOT_IN_DATASET_NOTICE}: ${id}`;
      return { found: false, id, notice: state.datasetLimitNotice };
    }
    state.datasetLimitNotice = null;
    state.selectedId = id;
    state.selectedRelationId = id;
    return { found: true, id, sources: describeSourceReferences(relationSourceReferences(document, id)) };
  }

  function expand(seedId) {
    if (!nodeIds.has(seedId)) {
      state.datasetLimitNotice = `${NOT_IN_DATASET_NOTICE}: ${seedId}`;
      return { found: false, id: seedId, layer: null, notice: state.datasetLimitNotice };
    }
    state.datasetLimitNotice = null;
    const layers = scene.clusters.expansions.get(seedId) ?? [];
    const currentLayer = state.expandedLayerBySeed.get(seedId) ?? 0;
    if (currentLayer >= layers.length) {
      return { found: true, id: seedId, layer: null, nodeIds: [], exhausted: true };
    }
    const layer = layers[currentLayer];
    state.expandedLayerBySeed.set(seedId, currentLayer + 1);
    state.lastExpansion = { seedId, layer: layer.layer, nodeIds: [...layer.nodeIds] };
    return { found: true, id: seedId, layer: layer.layer, nodeIds: [...layer.nodeIds], truncated: layer.truncated, exhausted: false };
  }

  function replay(pathId, { reducedMotion = false } = {}) {
    const path = pathById.get(pathId);
    if (!path) throw new Error(`replay refuses an unknown path id: ${JSON.stringify(pathId)}`);
    state.lastReplay = {
      pathId,
      reducedMotion,
      finalStepIndex: path.orderedNodeIds.length - 1,
      nodeIds: [...path.orderedNodeIds],
      relationIds: [...path.relations],
    };
    return {
      pathId,
      provenance: path.provenance,
      narration: path.narration,
      orderedNodeIds: [...path.orderedNodeIds],
      reducedMotion,
    };
  }

  function compare(ids) {
    for (const lensId of ids) {
      if (!lensIds.has(lensId)) throw new Error(`compare refuses an unknown lens id: ${JSON.stringify(lensId)}`);
    }
    state.comparisonLensIds = [...ids];
    state.activeLensId = ids[0] ?? null;
    return {
      mode: ids.length <= 1 ? "toggled" : "side-by-side",
      lensIds: [...ids],
      primaryLensId: ids[0] ?? null,
      secondaryLensId: ids[1] ?? ids[0] ?? null,
    };
  }

  return { document, scene, state, select, selectRelation, expand, replay, compare };
}
