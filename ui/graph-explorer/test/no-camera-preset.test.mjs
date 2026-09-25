/** `presentation.camera_presets: []` is a legal document -- the pinned schema requires the array and does
 *  not require it to be non-empty, and the repository's own suite builds one -- and it is the document
 *  that threw inside `mount` and left a half-mounted explorer behind. These are the two promises that
 *  replace that: the document mounts, and the 3D panel says why it is not drawn while the 2D view is
 *  drawn exactly as it is for any other document.
 *
 *  The alternative -- deriving a camera from where the nodes happen to sit -- is the one thing `mount`
 *  may not do: a viewpoint fitted to the document's own points is a layout recomputed at render
 *  time, and the invariant is that the engine never lays out. So `mount` draws no 3D view at all and names
 *  the reason instead. */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount, NO_CAMERA_PRESET_SENTENCE } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The golden document with its camera presets taken away and nothing else changed -- the document the
 *  contract permits and the 3D view has no viewpoint for. */
async function loadDocumentWithoutCameraPresets() {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  mutated.presentation.camera_presets = [];
  return mutated;
}

/** A host that reports a real box, so `mount` builds its frames and the label layer: the shape a browser
 *  gives it, and the only shape in which "the 3D view was not drawn" can be told apart from "there was no
 *  layout to draw into". */
function hostWithLayout() {
  return createFakeContainer({ hostBox: () => ({ width: 620, height: 420 }) });
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

function arcsOn2DCanvas(container) {
  const canvas = findByClass(container, "graph-explorer-view-2d");
  return canvas.getContext("2d").arcs;
}

test("a document that records no camera preset mounts, and its 3D panel carries the notice", async () => {
  const document = await loadDocumentWithoutCameraPresets();
  const { container } = hostWithLayout();
  const explorer = mount(container, { document, reducedMotion: true });
  const notice = findByClass(container, "graph-explorer-view-3d-notice");
  assert.ok(notice, "the 3D panel carries no notice");
  assert.equal(notice.textContent, NO_CAMERA_PRESET_SENTENCE);
  assert.match(notice.textContent, /camera preset/);
  explorer.unmount();
});

test("the notice sits inside the 3D panel's own frame, not merely somewhere in the explorer", async () => {
  const document = await loadDocumentWithoutCameraPresets();
  const { container } = hostWithLayout();
  const explorer = mount(container, { document, reducedMotion: true });
  const frame = findByClass(container, "graph-explorer-view-3d-frame");
  assert.ok(frame, "the host reported a box, so the 3D frame was built");
  assert.ok(walk(frame).includes(findByClass(container, "graph-explorer-view-3d-notice")), "the notice is outside the 3D frame");
  explorer.unmount();
});

test("the 2D view is drawn as it is for any other document, while the 3D view is not drawn at all", async () => {
  const withPresets = await loadGoldenDocument();
  const withoutPresets = await loadDocumentWithoutCameraPresets();

  const good = hostWithLayout();
  const goodExplorer = mount(good.container, { document: withPresets, reducedMotion: true });
  const goodArcs = arcsOn2DCanvas(good.container).length;
  const goodLabels = findByClass(good.container, "graph-explorer-label-layer").getContext("2d").textRuns.length;
  goodExplorer.unmount();

  const bare = hostWithLayout();
  const bareExplorer = mount(bare.container, { document: withoutPresets, reducedMotion: true });
  const bareArcs = arcsOn2DCanvas(bare.container).length;
  const bareLabels = findByClass(bare.container, "graph-explorer-label-layer").getContext("2d").textRuns.length;
  bareExplorer.unmount();

  assert.ok(goodArcs > 0, "the golden document drew no 2D marks at all");
  assert.equal(bareArcs, goodArcs, "the 2D view of a document with no camera preset differs from the same document's 2D view with one");
  assert.ok(goodLabels > 0, "the golden document drew no 3D labels at all");
  assert.equal(bareLabels, 0, "labels were painted over a 3D view that has no camera to draw through");
});

test("a document that does record a camera preset carries no notice and an unchanged scaffold", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });
  assert.equal(findByClass(container, "graph-explorer-view-3d-notice"), null);
  const root = container.children[0];
  // The two bare canvases, the one panel deck every panel lives in, and the deck's own scroll marker --
  // and inside the deck, the legend of node kinds and relation families, the provenance drawer, the
  // dataset-limit notice, the sentence about what the document kept back and the three control panels. A
  // camera preset changes neither the root's element set nor the deck's.
  assert.deepEqual(
    root.children.map((child) => child.tagName).sort(),
    ["canvas", "canvas", "div", "div"].sort(),
  );
  assert.equal(root.children[2].className, "graph-explorer-panels");
  assert.equal(root.children[3].className, "graph-explorer-scroll-marker");
  assert.equal(root.children[2].children.length, 7, "the deck does not carry the seven panels it always carried");
  assert.deepEqual(
    root.children[2].children.map((child) => child.tagName),
    Array.from({ length: 7 }, () => "div"),
  );
  explorer.unmount();
});
