/** The two halves of the controller's new undo surface, and the one notice a page can now reach.
 *
 *  `expand` and `replay` each had a state they left behind and nothing that took it back: an expansion
 *  opened a precomputed layer for the session and kept it open, and a replay emphasised a path until the
 *  next one. `collapse` and `stopReplay` are the other halves -- the same controller's own state, cleared
 *  by the controller's own rules, with the document untouched throughout, since every layer is precomputed
 *  and stays precomputed and a stopped replay is as replayable as it ever was.
 *
 *  The third subject is the sentence a page whose controls can only name the document's own ids can
 *  finally reach: a real node of the scene that this document records no precomputed neighbourhood for.
 *  Asking to expand it is not a refusal of an unknown id and is not an empty step either -- it is a limit
 *  of the document, and it is stated in the notice the controller's refusals already use, in words that
 *  say which limit was hit.
 *
 *  Everything here is read off the controller and the document it was built from: no scene is rendered,
 *  no element is built, and no id, layer or path below is invented -- each is one this document carries.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { NOT_IN_DATASET_NOTICE, NO_RECORDED_NEIGHBOURHOOD_NOTICE, createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { emphasisFromState } from "graph-explorer/src/marks.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

const SEED_ID = "hm.primitive.yijing.trigrams.qian";

async function controllerOver() {
  const document_ = await loadGoldenDocument();
  return { document_, controller: createExplorerController(document_) };
}

test("the handle carries every action with the one that undoes it", async () => {
  const { controller } = await controllerOver();
  assert.deepEqual(
    Object.keys(controller).sort(),
    ["collapse", "compare", "document", "expand", "replay", "scene", "select", "selectRelation", "state", "stopReplay"].sort(),
  );
  assert.equal(typeof controller.collapse, "function");
  assert.equal(typeof controller.stopReplay, "function");
});

test("collapse closes every layer this session opened for a seed, and only that seed's", async () => {
  const { controller } = await controllerOver();
  const seed = SEED_ID;
  const layers = controller.scene.clusters.expansions.get(seed);
  assert.ok(layers.length >= 2, "the seed of this suite no longer carries the two layers the steps below count");
  // An id collapse may be asked about that is not the seed: a node of the scene is enough, whether or not
  // this document records a neighbourhood for it, and the golden document's layers all hang off one seed.
  const otherId = controller.scene.nodes.map((node) => node.id).find((id) => id !== seed);
  assert.ok(otherId, "the scene has one node, so there is no second id to ask about");

  controller.expand(seed);
  controller.expand(seed);
  assert.equal(controller.state.expandedLayerBySeed.get(seed), 2, "two expand steps did not open the seed's two layers");
  const seedExpansion = controller.state.lastExpansion;
  assert.equal(seedExpansion.layer, layers[1].layer);

  // Asked about another node, collapse closes nothing and leaves the seed's open layers -- and the frame's
  // emphasis, which is that expansion -- exactly where they were.
  assert.deepEqual(controller.collapse(otherId), { found: true, id: otherId, layersClosed: 0 });
  assert.equal(controller.state.expandedLayerBySeed.get(seed), 2, "collapse closed a layer of a seed it was not asked about");
  assert.deepEqual(controller.state.lastExpansion, seedExpansion, "collapse cleared an expansion that belongs to another seed");

  assert.deepEqual(controller.collapse(seed), { found: true, id: seed, layersClosed: 2 });
  assert.equal(controller.state.expandedLayerBySeed.has(seed), false, "collapse left the seed's opened layers in the session's state");
  assert.equal(controller.state.lastExpansion, null, "collapse left the seed's own expansion emphasised");

  // A second collapse has nothing left to close, and says so with a count rather than an error.
  assert.deepEqual(controller.collapse(seed), { found: true, id: seed, layersClosed: 0 });

  // The document is untouched: the layers are as precomputed as they were, and the seed expands again.
  const reopened = controller.expand(seed);
  assert.equal(reopened.layer, layers[0].layer);
  assert.deepEqual(reopened.nodeIds, [...layers[0].nodeIds]);
});

test("collapse refuses an id that is not a node of the scene, in the notice the refusals use", async () => {
  const { controller } = await controllerOver();
  const unknown = "hm.concept.not-in-this-document";
  const result = controller.collapse(unknown);
  assert.equal(result.found, false);
  assert.equal(result.layersClosed, 0);
  assert.equal(controller.state.datasetLimitNotice, `${NOT_IN_DATASET_NOTICE}: ${unknown}`);
});

test("stopReplay clears the replay and nothing else: the path stays replayable and the frame's other emphasis stays", async () => {
  const { document_, controller } = await controllerOver();
  const path = controller.scene.paths[0];
  controller.select(SEED_ID);
  controller.replay(path.id);
  assert.deepEqual(emphasisFromState(controller.state).pathNodeIds, [...path.orderedNodeIds]);

  const stopped = controller.stopReplay();
  assert.deepEqual(stopped, { stopped: true, pathId: path.id });
  assert.equal(controller.state.lastReplay, null);
  const emphasis = emphasisFromState(controller.state);
  assert.deepEqual(emphasis.pathNodeIds, [], "stopping the replay left the path's nodes emphasised");
  assert.deepEqual(emphasis.pathRelationIds, [], "stopping the replay left the path's relations emphasised");
  assert.equal(emphasis.selectedId, SEED_ID, "stopping the replay cleared a selection that is not the replay's");

  // Nothing about the document changed: the same path replays again, with the same nodes and relations.
  const again = controller.replay(path.id);
  assert.deepEqual(again.orderedNodeIds, [...path.orderedNodeIds]);
  assert.deepEqual(controller.state.lastReplay.relationIds, [...path.relations]);
  assert.ok(document_.paths.some((candidate) => candidate.id === path.id));
});

test("stopping what is not being replayed is not an error, and names no path", async () => {
  const { controller } = await controllerOver();
  assert.deepEqual(controller.stopReplay(), { stopped: false, pathId: null });
  const path = controller.scene.paths[0];
  controller.replay(path.id);
  controller.stopReplay();
  assert.deepEqual(controller.stopReplay(), { stopped: false, pathId: null });
});

test("expanding a node this document records no neighbourhood for states the limit, in the notice, and opens nothing", async () => {
  const { controller } = await controllerOver();
  const bareId = controller.scene.nodes.map((node) => node.id).find((id) => (controller.scene.clusters.expansions.get(id) ?? []).length === 0);
  assert.ok(bareId, "every node of the golden document carries a recorded neighbourhood, so this limit is unreachable");

  const result = controller.expand(bareId);
  assert.equal(result.found, true, "a node of the document's own scene is not an unknown id");
  assert.equal(result.layer, null);
  assert.deepEqual(result.nodeIds, [], "a neighbourhood was invented for a node that has none");
  assert.equal(result.exhausted, true);
  assert.equal(controller.state.datasetLimitNotice, `${NO_RECORDED_NEIGHBOURHOOD_NOTICE} ${bareId}`);
  assert.equal(controller.state.expandedLayerBySeed.has(bareId), false, "the refused step recorded a layer as opened");
  assert.equal(controller.state.lastExpansion, null, "the refused step recorded an expansion");

  // The notice is the current state of the frame, not a latch: the next thing that succeeds clears it.
  controller.expand(SEED_ID);
  assert.equal(controller.state.datasetLimitNotice, null);
});

test("the limit sentence names the node it was asked about, so two different bare nodes are told apart", async () => {
  const { controller } = await controllerOver();
  const bare = controller.scene.nodes.map((node) => node.id).filter((id) => (controller.scene.clusters.expansions.get(id) ?? []).length === 0);
  assert.ok(bare.length >= 2, "the golden document carries fewer than two nodes with no recorded neighbourhood");
  controller.expand(bare[0]);
  const first = controller.state.datasetLimitNotice;
  controller.expand(bare[1]);
  assert.equal(first, `${NO_RECORDED_NEIGHBOURHOOD_NOTICE} ${bare[0]}`);
  assert.equal(controller.state.datasetLimitNotice, `${NO_RECORDED_NEIGHBOURHOOD_NOTICE} ${bare[1]}`);
});
