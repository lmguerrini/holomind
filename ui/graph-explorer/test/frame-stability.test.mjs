/** The two halves of the frame's life a reader never sees: the signal it listens to while it is mounted,
 *  and the size it holds while it is.
 *
 *  The first test is R4. `unmount` stops four signals; three of them are pinned by removal in the feedback
 *  suite, and the fourth -- `ResizeObserver.disconnect()` -- was asserted by nothing at all: deleting the
 *  line passed the whole suite. What is checked here is the observer's own life, read off the double that
 *  owns it: it is attached while the mount stands, it is gone the moment the mount is torn down, and a
 *  delivery that arrives after the teardown draws nothing. Both halves matter -- a `disconnect` that ran
 *  before any delivery would pass the count and fail the draw, and a mount that never disconnected would
 *  fail the count -- so the check fails either way round.
 *
 *  The second is R5. The composition exists so a panel growing never moves a frame: the two canvases are
 *  parts of the host's layout, not of the deck. The CSS model tests say so arithmetically, which is a
 *  restatement of the stylesheet's own sums. This says it dynamically instead: a node is selected (the
 *  provenance drawer fills), a recorded layer is opened (the frame draws more), a path is replayed and a
 *  lens pair is compared, and after each one the two canvases' CSS sizes are read back off the elements
 *  and required to be identical to the byte. Each step is first shown to have changed something -- the
 *  deck's own text or the marks on the canvas -- so a step that quietly did nothing cannot make the
 *  check below pass.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The seed the rest of the suite expands: a node the golden document records two neighbourhood layers
 *  for, so the deck really does grow. */
const SEED_ID = "hm.primitive.yijing.trigrams.qian";

/** The box the host's own stylesheet gives each frame here. It is a function of the element the host is
 *  laying out and of nothing else -- exactly what the stylesheet is -- so a frame whose box changed under
 *  one of the triggers below would be a frame this module resized from its content. */
const VIEW_BOX = Object.freeze({ width: 620, height: 420 });

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

async function mountedAt(container, document_) {
  const explorer = mount(container, { document: document_, reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  const canvas3D = findByClass(container, "graph-explorer-view-3d");
  return { explorer, canvas2D, canvas3D, context: canvas2D.getContext("2d") };
}

test("unmount disconnects the resize observer, and nothing it delivers afterwards draws", async () => {
  const { container, document: fakeDocument, observerCount } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? VIEW_BOX : null,
  });
  container.clientWidth = 1264;
  const { explorer, context } = await mountedAt(container, await loadGoldenDocument());

  assert.ok(observerCount() > 0, "the mount attached no resize observer, so there is nothing for unmount to disconnect");
  const drawn = context.arcs.length;
  assert.ok(drawn > 0, "the mount drew nothing, so a later draw would not be visible to this check");

  explorer.unmount();
  assert.equal(observerCount(), 0, "unmount left a resize observer attached to the page it was torn out of");
  // The delivery a disconnected observer must never receive: every observer the double still holds is told
  // its element's box, and a mount that survived would redraw its canvas.
  fakeDocument.flushResizeObservers();
  assert.equal(context.arcs.length, drawn, "a resize delivery reached the mount after unmount");
  // The window's own signal is the other half of the same teardown, checked the same way.
  fakeDocument.defaultView.dispatch("resize", {});
  assert.equal(context.arcs.length, drawn, "a window resize reached the mount after unmount");

  // Calling it again is the host's privilege and changes nothing: a second teardown has no observer left
  // to disconnect and no node left to remove.
  explorer.unmount();
  assert.equal(observerCount(), 0, "a second unmount left a resize observer attached");
  assert.equal(container.children.length, 0, "a second unmount left an element in the host");
});

test("selecting, expanding, replaying and comparing change what is drawn, and no canvas's CSS size", async () => {
  const document_ = await loadGoldenDocument();
  const scene = createExplorerController(document_).scene;
  const path = scene.paths[0];
  const relationId = scene.edges[0]?.id;
  assert.ok(path, "the golden document records no path to replay");
  assert.ok(relationId, "the golden document records no relation to select");

  const { container } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? VIEW_BOX : null,
  });
  container.clientWidth = 1264;
  const { explorer, canvas2D, canvas3D, context } = await mountedAt(container, document_);
  try {
    const labelLayer = findByClass(container, "graph-explorer-label-layer");
    const deck = findByClass(container, "graph-explorer-panels");
    assert.ok(labelLayer && deck, "the mount built no label layer or no deck, so the sizes below would be about nothing");

    /** The CSS size of every frame the mount sizes, as the elements themselves report it. */
    const sizes = () => ({
      canvas2D: [canvas2D.style.width, canvas2D.style.height],
      canvas3D: [canvas3D.style.width, canvas3D.style.height],
      labelLayer: [labelLayer.style.width, labelLayer.style.height],
    });
    /** Something a reader would see change: the deck's own text, and the marks on the canvas. */
    const visible = () => `${deck.textContent.length}:${context.arcs.length}`;

    const before = sizes();
    for (const frame of Object.values(before)) {
      assert.ok(frame[1].endsWith("px"), "the mount sized no canvas in CSS pixels at all, so this check is about nothing");
    }

    const chosen = scene.lensStates.slice(0, 2).map((lens) => lens.lensId);
    const triggers = [
      ["selecting a node", () => explorer.select(SEED_ID)],
      ["opening a recorded layer", () => explorer.expand(SEED_ID)],
      ["selecting a relation", () => explorer.selectRelation(relationId)],
      ["replaying a path", () => explorer.replay(path.id)],
      ["comparing a lens pair", () => explorer.compare(chosen)],
      ["stopping the replay", () => explorer.stopReplay()],
      ["collapsing what was opened", () => explorer.collapse(SEED_ID)],
    ];
    for (const [name, trigger] of triggers) {
      const wasVisible = visible();
      trigger();
      assert.notEqual(visible(), wasVisible, `${name} changed nothing a reader could see, so the size check below proves nothing`);
      assert.deepEqual(sizes(), before, `${name} changed a canvas's CSS size`);
    }
  } finally {
    explorer.unmount();
  }
});
