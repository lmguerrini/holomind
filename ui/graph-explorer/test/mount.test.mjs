import { test } from "node:test";
import assert from "node:assert/strict";

import { mount, EMPTY_STATE_SENTENCE } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** A document that carries no node at all, built from the golden one by taking its nodes (and the
 *  relations that pointed at them) away -- the scene derived from it is empty, and nothing else about
 *  the document changes. */
async function loadDocumentWithoutNodes() {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  mutated.semantic.nodes = [];
  mutated.semantic.relations = [];
  mutated.presentation.node_positions = {};
  mutated.presentation.visible_clusters = [];
  mutated.lens_states = [];
  mutated.paths = [];
  return mutated;
}

/** Every element in the subtree under `element`, `element` itself included. */
function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

test("mount refuses a container missing the minimal DOM contract", () => {
  assert.throws(() => mount({}), /appendChild and ownerDocument/);
});

test("the DOM double models a browser's precedence: an inline size wins over the host's own box", () => {
  // The contract `mount`'s frame-based sizing stands on, pinned on the double itself: an element that
  // inline-sizes itself measures its own latched value, not the box the host would otherwise lay out for
  // it -- which is exactly why `mount` measures frames it never inline-sizes instead of the canvases it
  // does.
  const { container } = createFakeContainer({
    hostBox: () => ({ width: 400, height: 300 }),
  });
  assert.equal(container.clientWidth, 400, "with no inline size, the host's own box answers");
  container.style.width = "250px";
  container.style.height = "180px";
  assert.equal(container.clientWidth, 250, "an inline size latches the element's own reported box");
  assert.equal(container.clientHeight, 180);
  container.style.width = "";
  assert.equal(container.clientWidth, 400, "clearing the inline size returns the host's own box");
  container.style.width = "50%"; // a length the double cannot resolve falls through to the host's model
  assert.equal(container.clientWidth, 400);
});

test("mount refuses to run without an already-loaded document", () => {
  const { container } = createFakeContainer();
  assert.throws(() => mount(container), /options\.document/);
});

test("mount builds its scaffold inside the given container and unmount tears it down", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });
  assert.equal(container.children.length, 1);
  const root = container.children[0];
  const tags = root.children.map((child) => child.tagName);
  assert.deepEqual(tags.sort(), ["canvas", "canvas", "div", "div", "div", "div", "div"].sort());
  explorer.unmount();
  assert.equal(container.children.length, 0);
});

test("select finds a real node and reports its provenance", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const result = explorer.select("hm.primitive.yijing.trigrams.qian");
  assert.equal(result.found, true);
  assert.ok(result.sources.length > 0);
});

test("selectRelation finds a real relation and reports its provenance", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const relationId = document.semantic.relations.find((relation) => relation.family !== "encodes").id;
  const result = explorer.selectRelation(relationId);
  assert.equal(result.found, true);
  assert.equal(result.id, relationId);
});

test("selecting a relation outside the dataset shows the explicit notice and invents nothing", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const result = explorer.selectRelation("not-a-real-relation-id");
  assert.equal(result.found, false);
  assert.match(result.notice, /not in this dataset/);
});

test("selecting a node outside the dataset shows the explicit notice and invents nothing", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const result = explorer.select("not-a-real-node-id");
  assert.equal(result.found, false);
  assert.match(result.notice, /not in this dataset/);
});

test("expand opens a seed's precomputed layers one at a time", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const first = explorer.expand("hm.primitive.yijing.trigrams.qian");
  const second = explorer.expand("hm.primitive.yijing.trigrams.qian");
  assert.equal(first.layer, 1);
  assert.equal(second.layer, 2);
});

test("replay labels a path CURATED or DERIVED from its own narration", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const curatedPathId = document.paths.find((path) => path.narration.startsWith("CURATED")).id;
  const result = explorer.replay(curatedPathId);
  assert.equal(result.provenance, "CURATED");
});

test("compare with an unknown lens id is refused", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  assert.throws(() => explorer.compare(["not-a-real-lens"]), /unknown lens id/);
});

test("a document carrying no nodes at all says so, in the fixed sentence, and draws no mark", async () => {
  const document = await loadDocumentWithoutNodes();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });

  const emptyState = findByClass(container, "graph-explorer-empty-state");
  assert.ok(emptyState, "no empty state was appended");
  assert.equal(emptyState.textContent, "this document carries no nodes");
  assert.equal(EMPTY_STATE_SENTENCE, "this document carries no nodes");

  const context = findByClass(container, "graph-explorer-view-2d").getContext("2d");
  assert.deepEqual(context.arcs, [], "a mark was drawn over a document with no nodes");
  assert.deepEqual(context.strokes, [], "a stroke was drawn over a document with no relations");
  assert.deepEqual(context.textRuns, [], "a label was drawn over a document with no nodes");

  explorer.unmount();
  assert.equal(findByClass(container, "graph-explorer-empty-state"), null, "unmount left the empty state behind");
  assert.equal(container.children.length, 0);
});

test("a document carrying nodes and no relations is not empty: it draws its nodes and says nothing", async () => {
  const document = await loadGoldenDocument();
  const nodesOnly = structuredClone(document);
  nodesOnly.semantic.relations = [];
  const { container } = createFakeContainer();
  mount(container, { document: nodesOnly, reducedMotion: true });

  assert.equal(findByClass(container, "graph-explorer-empty-state"), null, "a nodes-only document was called empty");
  const context = findByClass(container, "graph-explorer-view-2d").getContext("2d");
  assert.equal(context.arcs.length, document.semantic.nodes.length);
  assert.deepEqual(context.strokes, []);
});

test("keyboard navigation cycles selection with ArrowRight", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  mount(container, { document });
  const root = container.children[0];
  root.dispatch("keydown", { key: "ArrowRight" });
  const drawer = root.children.find((child) => child.className === "graph-explorer-provenance-drawer");
  assert.ok(drawer.textContent.length > 0);
});
