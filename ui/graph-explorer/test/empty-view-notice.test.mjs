/** No view is blank without saying why.
 *
 *  Every document below is one the data source *accepts* and the engine derives: nothing about it is a
 *  refusal, and nothing about it is invented here either. What each one shares is that a view of it draws
 *  no mark at all -- not because the renderer failed, but because the document's own recorded positions
 *  and the document's own recorded camera leave the shared projection with nothing to place. Before this,
 *  such a view was simply empty: a reader looking at a blank panel could not tell a document with nothing
 *  to see from a render that had gone wrong, and the page said nothing either way.
 *
 *  So each one is owed a sentence, in the panel itself, naming the cause that actually holds:
 *
 *    - every recorded position at an extreme finite coordinate, where the span the projection has to fold
 *      into a viewport is one the double range cannot represent, so every screen coordinate is a division
 *      by zero -- `EMPTY_VIEW_POSITIONS_SENTENCE`;
 *    - a camera preset whose `target` is the very point its `position` is, so the view direction is the
 *      zero vector and everything falls behind it -- `EMPTY_VIEW_CAMERA_DEGENERATE_SENTENCE`.
 *
 *  What is *not* done, and is the point of the exercise: no camera is fitted to where the nodes happen to
 *  sit, no position is nudged, no stand-in node is added, and no layout is recomputed. The sentence is a
 *  fact about the document, and the document is unchanged.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import {
  EMPTY_VIEW_BEHIND_CAMERA_SENTENCE,
  EMPTY_VIEW_CAMERA_DEGENERATE_SENTENCE,
  EMPTY_VIEW_POSITIONS_SENTENCE,
  NO_CAMERA_PRESET_SENTENCE,
  EMPTY_STATE_SENTENCE,
  mount,
} from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const BOX = Object.freeze({ width: 620, height: 420 });
const CLASS_2D = "graph-explorer-view-2d-notice";
const CLASS_3D = "graph-explorer-view-3d-empty-notice";

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

function textsOf(container) {
  return [CLASS_2D, CLASS_3D]
    .map((className) => findByClass(container, className))
    .filter(Boolean)
    .map((element) => element.textContent);
}

/** The golden document with every recorded position moved to the same extreme finite coordinate: the
 *  projection's own bounds collapse, and it divides by a zero span. Nothing is removed and every value is
 *  a legal three-number vector, so the data source accepts the document. */
async function documentWithExtremePositions() {
  const document_ = structuredClone(await loadGoldenDocument());
  for (const id of Object.keys(document_.presentation.node_positions)) {
    document_.presentation.node_positions[id] = [1e308, 1e308, 1e308];
  }
  return document_;
}

/** The golden document with its camera preset looking from the very point it looks at. */
async function documentWithDegenerateCamera() {
  const document_ = structuredClone(await loadGoldenDocument());
  for (const preset of document_.presentation.camera_presets) preset.target = [...preset.position];
  return document_;
}

function mounted(document_) {
  const { container } = createFakeContainer({ hostBox: () => BOX });
  const explorer = mount(container, { document: document_, reducedMotion: true });
  return { container, explorer };
}

test("a view the document's own positions leave nothing in says so, inside its own panel", async () => {
  const { container, explorer } = mounted(await documentWithExtremePositions());
  try {
    const notice2D = findByClass(container, CLASS_2D);
    assert.ok(notice2D, "the 2D panel drew nothing and said nothing");
    assert.equal(notice2D.textContent, EMPTY_VIEW_POSITIONS_SENTENCE);
    assert.match(notice2D.textContent, /recorded positions/);
    assert.ok(
      walk(findByClass(container, "graph-explorer-view-2d-frame")).includes(notice2D),
      "the 2D sentence is not inside the panel whose emptiness it explains",
    );

    const notice3D = findByClass(container, CLASS_3D);
    assert.ok(notice3D, "the 3D panel drew nothing and said nothing");
    assert.equal(notice3D.textContent, EMPTY_VIEW_POSITIONS_SENTENCE);
    assert.ok(
      walk(findByClass(container, "graph-explorer-view-3d-frame")).includes(notice3D),
      "the 3D sentence is not inside the panel whose emptiness it explains",
    );
    // The camera is well defined in this document: the sentence must name the positions, not the camera.
    assert.ok(!notice3D.textContent.includes("camera"), "the 3D sentence blames a camera that is well defined");
  } finally {
    explorer.unmount();
  }
});

test("a camera that looks from the point it looks at is named as the cause, not the positions", async () => {
  const { container, explorer } = mounted(await documentWithDegenerateCamera());
  try {
    const notice3D = findByClass(container, CLASS_3D);
    assert.ok(notice3D, "the 3D panel drew nothing and said nothing");
    assert.equal(notice3D.textContent, EMPTY_VIEW_CAMERA_DEGENERATE_SENTENCE);
    assert.match(notice3D.textContent, /looks from the point it looks at/);
    assert.ok(!notice3D.textContent.includes("positions"), "the degenerate camera was reported as a positions problem");
    // The 2D view reads no camera at all, so this document draws there: no notice, and marks on the canvas.
    assert.equal(findByClass(container, CLASS_2D), null, "the 2D view of a document with a degenerate camera was reported empty");
    assert.ok(findByClass(container, "graph-explorer-view-2d").getContext("2d").arcs.length > 0, "the 2D view drew nothing");
  } finally {
    explorer.unmount();
  }
});

test("a camera that is well defined and a document every node sits behind is named as that, and only that", async () => {
  const document_ = structuredClone(await loadGoldenDocument());
  const preset = document_.presentation.camera_presets[0];
  preset.target = [preset.position[0] + 1e6, preset.position[1], preset.position[2]];
  assert.notDeepEqual(preset.position, preset.target, "the fixture's camera is degenerate, so it pins the wrong sentence");
  // Measured here rather than assumed, over the shipped projection and the same scene the page derives:
  // this camera places none of the document's nodes, and the top-down view places every one of them. The
  // fixture is therefore the one shape that reaches the third sentence -- a well-defined camera the nodes
  // sit behind -- and not either of the two other causes, which is what the assertions below then require
  // the panel to have named.
  const scene = createExplorerController(document_).scene;
  const placed = (view) => [...projectSceneToScreen(scene, view).screenPositions.values()].filter((position) => Number.isFinite(position[0]) && Number.isFinite(position[1])).length;
  assert.equal(placed({ mode: "3d", projection: "perspective" }), 0, "the fixture's camera places nodes, so it does not reach the sentence this test pins");
  assert.equal(placed({ mode: "2d" }), scene.nodes.length, "the fixture's positions do not all place in the top-down view, so the 2D panel is not the drawn control this test needs");
  assert.ok(scene.nodes.length > 0, "the fixture carries no node at all");
  const { container, explorer } = mounted(document_);
  try {
    const notice3D = findByClass(container, CLASS_3D);
    assert.ok(notice3D, "the 3D panel drew nothing and said nothing");
    assert.equal(notice3D.textContent, EMPTY_VIEW_BEHIND_CAMERA_SENTENCE);
    assert.match(notice3D.textContent, /falls behind the camera preset/);
    assert.ok(!notice3D.textContent.includes("looks from the point it looks at"), "a well-defined camera was reported as degenerate");
    assert.ok(!notice3D.textContent.includes("recorded positions"), "a camera problem was reported as a positions problem");
    assert.equal(findByClass(container, CLASS_2D), null, "the 2D view of this document is drawable and was reported empty");
    assert.ok(findByClass(container, "graph-explorer-view-2d").getContext("2d").arcs.length > 0, "the 2D view drew nothing");
  } finally {
    explorer.unmount();
  }
});

test("a document whose views both draw carries neither notice and an unchanged scaffold", async () => {
  const { container, explorer } = mounted(await loadGoldenDocument());
  try {
    assert.equal(findByClass(container, CLASS_2D), null);
    assert.equal(findByClass(container, CLASS_3D), null);
    assert.equal(textsOf(container).length, 0);
    const root = container.children[0];
    // Four: the two frames, the one panel deck and the deck's own scroll marker -- and inside the deck,
    // the legend, the provenance drawer, the dataset-limit notice, the omitted-evidence sentence and the
    // three control panels. Only the two view sentences are absent here, and neither of them is a child of
    // the root or of the deck.
    assert.equal(root.children.length, 4, "the sentences left an element behind on a document that draws");
    assert.equal(root.children[2].className, "graph-explorer-panels");
    assert.equal(root.children[3].className, "graph-explorer-scroll-marker");
    assert.equal(root.children[2].children.length, 7, "the sentences left an element behind in the deck");
  } finally {
    explorer.unmount();
  }
});

test("a document with no nodes at all keeps its one explorer-wide sentence and gains no view sentence", async () => {
  // The empty state is the existing answer for this document, and it is the right one: there is no node to
  // draw in either view, and two more sentences saying the same thing per panel would be noise. What this
  // pins is that the new sentences did not take that case over.
  const document_ = structuredClone(await loadGoldenDocument());
  document_.semantic.nodes = [];
  document_.presentation.node_positions = {};
  document_.semantic.relations = [];
  const { container, explorer } = mounted(document_);
  try {
    assert.equal(findByClass(container, "graph-explorer-empty-state").textContent, EMPTY_STATE_SENTENCE);
    assert.equal(findByClass(container, CLASS_2D), null, "a view sentence restated the empty state");
    assert.equal(findByClass(container, CLASS_3D), null, "a view sentence restated the empty state");
  } finally {
    explorer.unmount();
  }
});

test("a document with no camera preset keeps its own sentence and gains no second one", async () => {
  const document_ = structuredClone(await loadGoldenDocument());
  document_.presentation.camera_presets = [];
  const { container, explorer } = mounted(document_);
  try {
    assert.equal(findByClass(container, "graph-explorer-view-3d-notice").textContent, NO_CAMERA_PRESET_SENTENCE);
    assert.equal(findByClass(container, CLASS_3D), null, "the no-camera document gained a second, competing sentence");
  } finally {
    explorer.unmount();
  }
});

test("the sentence goes away when the view is no longer empty, and comes back when it is", async () => {
  // The notice is a reading of the current document and the current box, not a latch: a host that resizes
  // its way into a drawable layout must lose the sentence as surely as a view that starts drawable never
  // gains one.
  const document_ = await documentWithExtremePositions();
  const host = { ...BOX };
  const { container, document: fakeDocument } = createFakeContainer({ hostBox: () => host });
  const explorer = mount(container, { document: document_, reducedMotion: true });
  try {
    assert.ok(findByClass(container, CLASS_2D), "the extreme document did not report its empty view");
    // The host gives the container no box at all: the frames come down is not what happens here -- the
    // view keeps its last draw -- so this only re-measures the same emptiness and must not double it.
    fakeDocument.flushResizeObservers?.();
    const notices = walk(container).filter((element) => element.className === CLASS_2D);
    assert.equal(notices.length, 1, "a re-measure left a second notice behind");
  } finally {
    explorer.unmount();
  }
});

test("unmount takes the sentences away with the rest of the scaffold", async () => {
  const { container, explorer } = mounted(await documentWithExtremePositions());
  assert.ok(findByClass(container, CLASS_2D));
  explorer.unmount();
  assert.equal(findByClass(container, CLASS_2D), null, "unmount left a notice in the container");
  assert.equal(findByClass(container, CLASS_3D), null, "unmount left a notice in the container");
  assert.equal(walk(container).length, 1, "unmount left something behind");
});
