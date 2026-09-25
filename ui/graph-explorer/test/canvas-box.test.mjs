/** No canvas lies about its size.
 *
 *  A `<canvas>` is born with a 300x150 backing store whatever box it is laid out in, and it stays that size
 *  until something writes `width`/`height` on it. The 2D view's canvas is written by every draw, so it is
 *  always the size of its box -- but the 3D panel has a state in which nothing is drawn through it at all:
 *  a document that records no camera preset (`presentation.camera_presets: []`, legal, and the case
 *  `no-camera-preset.test.mjs` covers). There the WebGL canvas and the label layer over it were left at
 *  the size they were born with, inside a box the host had laid out at 620x420 -- a canvas whose own
 *  reported box is 300x150 in a 620x420 frame, at every device pixel ratio.
 *
 *  The choice made here, and why: **the canvas is sized to its box anyway**. The alternative -- not
 *  rendering the canvas at all -- was rejected because it would change the panel's own element set with the
 *  shape of the document: a host styling, measuring or capturing the 3D panel would get a different tree
 *  for one document than for another that differs only in whether a camera was recorded, and the scaffold
 *  `mount` builds is documented as the same scaffold for every document (`mount.test.mjs` pins the golden
 *  document's children). A canvas that is present and truthful costs nothing -- nothing is drawn through it
 *  either way -- and it keeps the two promises a `<canvas>` makes: the box it reports and the bitmap it
 *  owns are the same size. The notice that says why the panel is empty is unaffected, and is still there.
 *
 *  Measured at device pixel ratios 1, 2 and 3, because the defect is a ratio-shaped one: a backing store
 *  left at 300x150 is wrong at ratio 1 and wrong by a factor of three at ratio 3, while a backing store
 *  written from the box is right at all three.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount, NO_CAMERA_PRESET_SENTENCE } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const BOX = Object.freeze({ width: 620, height: 420 });
const RATIOS = [1, 2, 3];

async function documentWithoutCameraPresets() {
  const mutated = structuredClone(await loadGoldenDocument());
  mutated.presentation.camera_presets = [];
  return mutated;
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** Runs `body` with `globalThis.devicePixelRatio` set to `ratio`, and puts back whatever was there. The
 *  module reads the ratio off the global at every draw, exactly as a browser's `window.devicePixelRatio`. */
function atPixelRatio(ratio, body) {
  const previous = globalThis.devicePixelRatio;
  globalThis.devicePixelRatio = ratio;
  try {
    return body();
  } finally {
    if (previous === undefined) delete globalThis.devicePixelRatio;
    else globalThis.devicePixelRatio = previous;
  }
}

test("with no camera preset the 3D canvas and its label layer are the size of the box they sit in, at every ratio", async () => {
  const document_ = await documentWithoutCameraPresets();
  for (const ratio of RATIOS) {
    atPixelRatio(ratio, () => {
      const { container } = createFakeContainer({ hostBox: () => BOX });
      const explorer = mount(container, { document: document_, reducedMotion: true });
      try {
        const frame3D = findByClass(container, "graph-explorer-view-3d-frame");
        const canvas3D = findByClass(container, "graph-explorer-view-3d");
        const labelLayer = findByClass(container, "graph-explorer-label-layer");
        assert.ok(frame3D && canvas3D && labelLayer, "the 3D panel was not built at all");
        assert.equal(frame3D.clientWidth, BOX.width, "the host model gave the frame a different box: the check below would prove nothing");

        for (const [what, element] of [
          ["the 3D canvas", canvas3D],
          ["the label layer", labelLayer],
        ]) {
          assert.equal(
            element.style.width,
            `${BOX.width}px`,
            `${what} at ratio ${ratio} has no CSS size of its own, so it reports the size it was born with (${element.width}px) inside a ${BOX.width}px box`,
          );
          assert.equal(element.style.height, `${BOX.height}px`, `${what} at ratio ${ratio} is not the height of its box`);
          assert.equal(element.width, Math.round(BOX.width * ratio), `${what} at ratio ${ratio} is drawn ${element.width}px wide inside a ${BOX.width}px box`);
          assert.equal(element.height, Math.round(BOX.height * ratio), `${what} at ratio ${ratio} is drawn ${element.height}px tall inside a ${BOX.height}px box`);
          // The promise in the terms a reader of the page can check: the box the canvas reports is the box
          // it occupies, and it is never wider than the frame that holds it.
          const reported = element.getBoundingClientRect();
          assert.equal(reported.width, BOX.width, `${what} at ratio ${ratio} reports a box that is not the box it occupies`);
          assert.ok(reported.width <= frame3D.clientWidth, `${what} at ratio ${ratio} is wider than its own frame`);
        }

        // The panel still says why it is empty: sizing the canvas did not silence the notice.
        const notice = findByClass(container, "graph-explorer-view-3d-notice");
        assert.ok(notice, "sizing the 3D canvas took the notice with it");
        assert.equal(notice.textContent, NO_CAMERA_PRESET_SENTENCE);
        assert.ok(walk(frame3D).includes(notice), "the notice is no longer inside the 3D frame");
      } finally {
        explorer.unmount();
      }
    });
  }
});

test("sizing the undrawn 3D canvas changes nothing about the 2D view or the scaffold", async () => {
  const withPresets = await loadGoldenDocument();
  const withoutPresets = await documentWithoutCameraPresets();

  for (const [what, document_, expectedPanels] of [
    // The two frames, the panel deck, and the deck's own scroll marker; inside the deck, the legend, the
    // provenance drawer, the dataset-limit notice, the omitted-evidence sentence and the three control
    // panels. A framed host moves the no-camera notice out of the deck and into the 3D frame it is the
    // explanation for, so the deck holds the same seven panels for both documents and the root the same
    // four children either way.
    ["a document with a camera preset", withPresets, 7],
    ["a document with no camera preset", withoutPresets, 7],
  ]) {
    const { container } = createFakeContainer({ hostBox: () => BOX });
    const explorer = mount(container, { document: document_, reducedMotion: true });
    try {
      const root = container.children[0];
      assert.equal(root.className, "graph-explorer", `${what}: the root moved`);
      // A host that reports a box gets the framed scaffold: the two frames in the views' own row, then the
      // one deck every panel lives in, then the marker the deck shows when its content outgrows it. The
      // root's element set is the same four children for both documents -- which is the point of sizing the
      // undrawn canvas rather than leaving it out -- and the no-camera notice a framed host moves into the
      // 3D frame never enters the deck at all.
      assert.equal(root.children.length, 4, `${what}: the root carries more than its two views, the panel deck and the deck's own scroll marker`);
      assert.equal(root.children[0].className, "graph-explorer-view-2d-frame", `${what}: the first cell is not the 2D view`);
      assert.equal(root.children[1].className, "graph-explorer-view-3d-frame", `${what}: the second cell is not the 3D view`);
      assert.equal(root.children[2].className, "graph-explorer-panels", `${what}: the third cell is not the panel deck`);
      assert.equal(root.children[3].className, "graph-explorer-scroll-marker", `${what}: the fourth cell is not the deck's own scroll marker`);
      assert.deepEqual(
        root.children.map((child) => child.tagName),
        ["div", "div", "div", "div"],
        `${what}: a canvas escaped its frame into the root's own grid`,
      );
      const panels = root.children[2];
      assert.equal(panels.children.length, expectedPanels, `${what}: the deck does not carry the panels it always carried`);
      assert.deepEqual(
        panels.children.map((child) => child.tagName),
        Array.from({ length: expectedPanels }, () => "div"),
        `${what}: something other than a panel entered the deck`,
      );
      const canvas2D = findByClass(container, "graph-explorer-view-2d");
      assert.equal(canvas2D.style.width, `${BOX.width}px`, `${what}: the 2D view is not the size of its box`);
      assert.ok(canvas2D.getContext("2d").arcs.length > 0, `${what}: the 2D view drew nothing`);
    } finally {
      explorer.unmount();
    }
  }
});

test("the same promise holds on a re-measure: the canvas follows the box it is given, not the one it had", async () => {
  const document_ = await documentWithoutCameraPresets();
  const host = { ...BOX };
  const { container, document: fakeDocument } = createFakeContainer({ hostBox: () => host });
  const explorer = mount(container, { document: document_, reducedMotion: true });
  try {
    const canvas3D = findByClass(container, "graph-explorer-view-3d");
    const labelLayer = findByClass(container, "graph-explorer-label-layer");
    host.width = 612;
    host.height = 400;
    fakeDocument.flushResizeObservers?.();
    for (const [what, element] of [
      ["the 3D canvas", canvas3D],
      ["the label layer", labelLayer],
    ]) {
      assert.equal(element.style.width, "612px", `${what} kept the box it had before the host changed`);
      assert.equal(element.style.height, "400px", `${what} kept the height it had before the host changed`);
      assert.equal(element.width, 612, `${what}'s backing store did not follow the box the host now reports`);
      assert.equal(element.height, 400);
    }
  } finally {
    explorer.unmount();
  }
});
