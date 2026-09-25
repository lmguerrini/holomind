/** The renderer-agnostic controller behind every mounted explorer: selection, path replay, lens
 *  comparison and precomputed neighbourhood expansion, all read straight from the one `Engine`-derived
 *  scene and the document it came from. Nothing here touches a canvas or a DOM node, so `mount` can
 *  layer drawing on top of it and the acceptance suite can exercise the same state machine headlessly,
 *  with no browser and no fake rendering surface required. */

import { Engine } from "./engine.mjs";
import { nodeSourceReferences, relationSourceReferences } from "./provenance.mjs";

export const NOT_IN_DATASET_NOTICE = "not in this dataset";

/** The other limit the same notice element carries, and the one a page whose controls offer only a
 *  document's own seeds can actually reach: the selected node is a real node of the scene, and this
 *  document records no precomputed neighbourhood for it (`presentation.visible_clusters` carries no
 *  `expansion:<seed>:<layer>` record for it). It is the same wording family as `NOT_IN_DATASET_NOTICE`
 *  -- what was asked for is not in this dataset -- said precisely, so a reader is told which limit they
 *  hit rather than that their node does not exist. */
export const NO_RECORDED_NEIGHBOURHOOD_NOTICE = "not in this dataset: this document records no neighbourhood for";

function describeSourceReferences(sources) {
  return sources.map((source) => ({
    id: source.id,
    work: source.work,
    edition: source.edition,
    manifestationId: source.manifestation_id,
    locator: { ...source.locator },
  }));
}

/** Builds one controller over `document`. `select`, `selectRelation`, `expand`, `collapse`, `replay`,
 *  `stopReplay` and `compare` are exactly the capabilities `mount`'s own return value exposes -- each
 *  action and, where an action can be undone, the one that undoes it; `mount` wraps each one with the
 *  drawing calls the same action implies, but the decision of what happened is made here, once. */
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
    if (layers.length === 0) {
      // A node of this document's own scene that this document records no neighbourhood for. Nothing is
      // invented to fill the step -- no neighbour, no layer -- and the limit is stated in the same notice
      // the refusals above use, so a page whose expand control can only ever name a real node still has a
      // reachable way to say that what it was asked for is not in this document.
      state.datasetLimitNotice = `${NO_RECORDED_NEIGHBOURHOOD_NOTICE} ${seedId}`;
      return { found: true, id: seedId, layer: null, nodeIds: [], exhausted: true, notice: state.datasetLimitNotice };
    }
    const currentLayer = state.expandedLayerBySeed.get(seedId) ?? 0;
    if (currentLayer >= layers.length) {
      return { found: true, id: seedId, layer: null, nodeIds: [], exhausted: true };
    }
    const layer = layers[currentLayer];
    state.expandedLayerBySeed.set(seedId, currentLayer + 1);
    state.lastExpansion = { seedId, layer: layer.layer, nodeIds: [...layer.nodeIds] };
    return { found: true, id: seedId, layer: layer.layer, nodeIds: [...layer.nodeIds], truncated: layer.truncated, exhausted: false };
  }

  /** The other half of `expand`, and the reason it exists as its own function: `expand` opens one layer of
   *  a seed's precomputed neighbourhood at a time, and only a step that closes what those steps opened can
   *  leave the frame as it was found. Every layer this session opened for `seedId` is closed -- the count
   *  per seed is this controller's own (`expandedLayerBySeed`), never a layer the document records -- and
   *  the emphasis `mount` draws from it goes with them, so a collapse is visible in the frame and not only
   *  in a panel. A seed with nothing open is not an error and not a refusal: nothing was open, nothing is
   *  closed, and the returned `layersClosed` is `0`. */
  function collapse(seedId) {
    if (!nodeIds.has(seedId)) {
      state.datasetLimitNotice = `${NOT_IN_DATASET_NOTICE}: ${seedId}`;
      return { found: false, id: seedId, layersClosed: 0, notice: state.datasetLimitNotice };
    }
    state.datasetLimitNotice = null;
    const opened = state.expandedLayerBySeed.get(seedId) ?? 0;
    if (opened > 0) {
      state.expandedLayerBySeed.delete(seedId);
      if (state.lastExpansion !== null && state.lastExpansion.seedId === seedId) state.lastExpansion = null;
    }
    return { found: true, id: seedId, layersClosed: opened };
  }

  /** Stops a replay: the path's own emphasis goes out of the controller's state and out of the frame with
   *  it. `replay` records what it walked in `lastReplay` and nothing else keeps it, so stopping is exactly
   *  clearing that -- no path is un-walked, no node is moved, and the replay stays replayable. The path it
   *  stopped is named in the result (`pathId`, `null` when nothing was being replayed) so a caller can say
   *  which one it was rather than only that something stopped. */
  function stopReplay() {
    const pathId = state.lastReplay?.pathId ?? null;
    state.lastReplay = null;
    return { stopped: pathId !== null, pathId };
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

  return { document, scene, state, select, selectRelation, expand, collapse, replay, stopReplay, compare };
}
