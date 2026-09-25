import { test } from "node:test";
import assert from "node:assert/strict";

import { mount, EMPTY_STATE_SENTENCE } from "graph-explorer/src/mount.mjs";
import { CLUSTER_OUTLINE_HUE, LABEL_LEADER_HUE } from "graph-explorer/src/marks.mjs";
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
  // A host without layout gets the bare canvases and the one deck every panel lives in: the legend, the
  // drawer, the dataset-limit notice, the sentence about what the document kept back and the three control
  // panels all travel inside the deck, so the root's own element set is the two views, the deck and the
  // deck's own scroll marker and nothing else -- which is what keeps the host's own two grid rows still
  // whatever a panel says (the marker takes no row: the stylesheet puts it in the deck's own cell). The
  // legend of node kinds and relation families is one more element of the same scaffold, present for every
  // document drawn; so is the sentence about omitted evidence, which an empty element takes out of the
  // layout for a document that reports none rather than taking the element out of the scaffold.
  assert.deepEqual(tags.sort(), ["canvas", "canvas", "div", "div"].sort());
  assert.equal(root.children[2].className, "graph-explorer-panels");
  assert.equal(root.children[3].className, "graph-explorer-scroll-marker");
  const panelTags = root.children[2].children.map((child) => child.tagName);
  assert.deepEqual(panelTags, Array.from({ length: 7 }, () => "div"));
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
  // No relation exists, so not one relation stroke is drawn -- nothing is invented to fill the gap. What the
  // frame does stroke is its annotation: the document's own clusters as enclosures, and the leader of any
  // label the placement pass had to push away from its mark. Those are the only two hues a frame with no
  // relation in it may carry, and the check is written as that, not as a count.
  const annotationHues = new Set([CLUSTER_OUTLINE_HUE, LABEL_LEADER_HUE]);
  assert.ok(context.strokes.length > 0, "the frame drew no stroke at all, so the check below proves nothing");
  for (const stroke of context.strokes) {
    assert.ok(
      annotationHues.has(stroke.strokeStyle),
      `a document with no relations drew a ${stroke.strokeStyle} stroke, which is neither an enclosure nor a leader`,
    );
  }
});

test("keyboard navigation cycles selection with ArrowRight", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  mount(container, { document });
  const root = container.children[0];
  root.dispatch("keydown", { key: "ArrowRight" });
  const drawer = findByClass(container, "graph-explorer-provenance-drawer");
  assert.ok(drawer.textContent.length > 0);
});

test("Enter opens the selected node's neighbourhood, and on a selected relation opens nothing and claims nothing", async () => {
  // The key does one thing, on one kind of selection. A relation is not a seed -- the mark table, the
  // engine and the controller all agree on that -- so an Enter that handed the controller a relation's id
  // would have it refuse, in the dataset-limit notice, a request this frame should never have made about
  // an id no neighbourhood belongs to. The guard is that the seed is `selectedNodeId`, and the two halves
  // below are what makes it a guard rather than a coincidence: the same key, the same page, one selection
  // that opens and one that is left alone.
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });
  const root = container.children[0];
  const noticeText = () => findByClass(container, "graph-explorer-dataset-limit-notice").textContent;

  const relationId = document.semantic.relations[0].id;
  explorer.selectRelation(relationId);
  assert.equal(explorer.state.selectedRelationId, relationId, "the fixture selected no relation, so the refusal below would be vacuous");
  assert.equal(noticeText(), "", "selecting a relation inside the dataset is not itself a refusal");
  root.dispatch("keydown", { key: "Enter" });
  assert.equal(explorer.state.lastExpansion, null, "Enter expanded something for a selected relation");
  assert.equal(
    noticeText(),
    "",
    `Enter on a selected relation asked the controller to expand it, and the notice refused: ${noticeText()}`,
  );
  assert.equal(
    findByClass(container, "graph-explorer-expansion-controls").textContent.includes("private"),
    false,
    "the neighbourhood panel offered a relation the private evidence it never had",
  );

  // The record's own seed: the same key opens the first of the layers the document recorded for it.
  const seedId = "hm.primitive.yijing.trigrams.qian";
  assert.ok(document.presentation.node_positions[seedId], "the fixture's seed is not a node of this document");
  explorer.select(seedId);
  root.dispatch("keydown", { key: "Enter" });
  assert.equal(explorer.state.lastExpansion?.seedId, seedId, "Enter on a selected node opened no neighbourhood");
  assert.ok(explorer.state.lastExpansion.nodeIds.length > 0, "the opened layer singled out no node");
  assert.equal(explorer.state.expandedLayerBySeed.get(seedId), 1, "the opened layer is not the record's own first layer");
  assert.equal(noticeText(), "", "opening a recorded layer is not a refusal");
  explorer.unmount();
});

test("the page states the document's own omitted private-evidence count in words, and says nothing when it is none", async () => {
  // The count is the document's and only the document's: it is not recomputed, not inferred from the scene
  // (there is nothing in the scene to count -- the whole of what the count names is what the document did
  // not hand over), and not restated as a bare number. A reader is owed the sentence in words, and a
  // document reporting none is owed the absence of a sentence rather than one about nothing.
  const document = await loadGoldenDocument();
  const reported = document.provenance.omitted_private_evidence_count;
  assert.equal(reported, 1, "the golden document's omitted count moved, so this test no longer pins the singular reading");

  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });
  const sentence = findByClass(container, "graph-explorer-omitted-evidence");
  assert.ok(sentence, "the page carries no element for the document's omitted-evidence count");
  assert.equal(
    sentence.textContent,
    `This document reports ${reported} private-evidence item omitted: the viewer draws what it was given and never restores what the document kept back.`,
  );
  // In words, and in words the count alone does not carry: the sentence names what was omitted, and what
  // the viewer does about it -- which is nothing. The number is the document's; the rest is the promise.
  assert.match(sentence.textContent, /^This document reports 1 private-evidence item omitted/);
  assert.match(sentence.textContent, /never restores what the document kept back/);
  assert.ok(!/\bomitted_private_evidence_count\b/.test(sentence.textContent), "the page printed the field's own name at the reader");
  explorer.unmount();

  // A document reporting none: the element stays (it is part of the scaffold, and the stylesheet takes an
  // empty panel out of the layout), and it carries no text at all.
  const none = structuredClone(document);
  none.provenance.omitted_private_evidence_count = 0;
  const { container: second } = createFakeContainer();
  const other = mount(second, { document: none, reducedMotion: true });
  assert.equal(
    findByClass(second, "graph-explorer-omitted-evidence").textContent,
    "",
    "a document reporting no omitted evidence still told the reader about it",
  );
  other.unmount();
});
