import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The two ways a host can report no box at the moment `mount` sizes its views, and what each one is
 *  owed: a container that is hidden and shown again (the collapsible-panel case, where the box comes
 *  back), and a container that had no box at all when it was mounted (the deferred-mount case, where the
 *  box arrives for the first time). Neither may leave a canvas drawn at a size no box ever reported.
 *
 *  The host is modelled the way the viewport fit test models one: a `hostBox` function standing in for
 *  the stylesheet, answering per element the box that stylesheet would give it. What is added here is the
 *  host's own act of changing those boxes, and -- where the box changes through the model rather than
 *  through an assignment -- the browser's own instrument for it, the observer `mount` registers. */

const VIEW_FRAME_CLASSES = ["graph-explorer-view-2d-frame", "graph-explorer-view-3d-frame"];

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

function canvasesOf(container) {
  return walk(container).filter((element) => element.tagName === "canvas");
}

/** Every canvas's drawn size against the box it actually occupies: a canvas with a CSS size of its own
 *  reports it, exactly as a browser's does, and `ratio` stands in for the host's `devicePixelRatio`. */
function assertEveryCanvasFillsItsBox(container, ratio, what) {
  for (const canvas of canvasesOf(container)) {
    const box = canvas.getBoundingClientRect();
    assert.equal(
      canvas.width,
      Math.round(box.width * ratio),
      `${what}: ${canvas.className} is drawn ${canvas.width}px wide inside a ${box.width}px box -- it is not drawn at the size of the box it occupies`,
    );
    assert.equal(
      canvas.height,
      Math.round(box.height * ratio),
      `${what}: ${canvas.className} is drawn ${canvas.height}px tall inside a ${box.height}px box -- it is not drawn at the size of the box it occupies`,
    );
  }
}

test("a container hidden and shown again is re-measured: every canvas is drawn at the box it is back inside", async () => {
  const document_ = await loadGoldenDocument();
  // A host that reports a box, loses it (hidden), and reports it again -- and whose later box is a
  // different one, so a view that keeps what it drew before hiding is caught too.
  const host = { column: 620, row: 420, visible: true };
  const { container, document: fakeDocument } = createFakeContainer({
    hostBox: (element) => (VIEW_FRAME_CLASSES.includes(element.className) && host.visible ? { width: host.column, height: host.row } : null),
  });
  container.clientWidth = 1264;
  container.clientHeight = 784;

  const previousRatio = globalThis.devicePixelRatio;
  globalThis.devicePixelRatio = 3; // the ratio at which the latch was most visible: a 3x display drawing at ratio 1
  let explorer = null;
  try {
    explorer = mount(container, { document: document_, reducedMotion: true });
    const frame2D = findByClass(container, "graph-explorer-view-2d-frame");
    const canvas2D = findByClass(container, "graph-explorer-view-2d");
    assert.ok(frame2D && canvas2D, "a host reporting a box got no frame to be measured through");
    assert.equal(canvas2D.width, 1860, "the first draw did not scale the backing store by the ratio the host reports");
    assertEveryCanvasFillsItsBox(container, 3, "freshly mounted");

    // The host hides its own container -- `display: none`, an unopened tab, a collapsed panel -- and the
    // window resize a browser sends in the meantime arrives while nothing has a box.
    host.visible = false;
    fakeDocument.defaultView.dispatch("resize", {});

    // Shown again: the box is back, and the observer is what says so.
    host.column = 612; // a narrower host than the one the first draw measured
    host.visible = true;
    fakeDocument.flushResizeObservers?.();

    // The host's own side of the model, so a failure below is the drawing and never the model: the frame
    // reports the box the host lays out for it (the canvas's own reported box is what `mount` wrote, and
    // is exactly what is under test).
    assert.equal(frame2D.clientWidth, 612, "the host model never gave the view its new box: the check below would prove nothing");
    assertEveryCanvasFillsItsBox(container, 3, "after the container was shown again");
    assert.equal(canvas2D.style.width, "612px", "the 2D canvas kept the box it was hidden with instead of following the host's own");
    assert.equal(canvas2D.style.height, "420px", "the 2D canvas's height did not follow the box it is back inside");
    assert.equal(canvas2D.width, 1836, "the 2D canvas's backing store did not follow the 612x420 box at ratio 3");
    assert.equal(canvas2D.height, 1260);
  } finally {
    if (explorer) explorer.unmount();
    if (previousRatio === undefined) delete globalThis.devicePixelRatio;
    else globalThis.devicePixelRatio = previousRatio;
  }
});

test("a host that reports no layout at mount gets its frames and its boxes the moment it has any", async () => {
  const document_ = await loadGoldenDocument();
  // The deferred mount: a 0px-wide container, exactly as a host that mounts into a hidden or not-yet-laid
  // out element reports itself. A frame there has no box; a canvas with no CSS size of its own reports the
  // 300x150 every canvas is born with, which is the size the latch would keep forever.
  const host = { width: 0, height: 0 };
  const { container, document: fakeDocument } = createFakeContainer({
    hostBox: (element) => {
      if (host.width > 0 && VIEW_FRAME_CLASSES.includes(element.className)) return { width: 612, height: 420 };
      if (element.tagName === "canvas" && !element.style.width) return { width: 300, height: 150 };
      return null;
    },
  });

  const explorer = mount(container, { document: document_, reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  assert.ok(canvas2D, "the mount built no 2D view at all");
  assert.equal(findByClass(container, "graph-explorer-view-2d-frame"), null, "a host with no box was given a frame to be measured through: the model below proves nothing");
  assert.equal(canvas2D.width, 300, "the bare canvas is no longer drawn at the size it reports before any box exists");

  // The host is given a layout -- the container is shown, the tab is opened, the element is appended for
  // real -- and says so the only way a host can: the box it reports changes.
  host.width = 1248;
  host.height = 600;
  container.clientWidth = 1248;
  container.clientHeight = 600;
  fakeDocument.flushResizeObservers?.();

  const frame2D = findByClass(container, "graph-explorer-view-2d-frame");
  const frame3D = findByClass(container, "graph-explorer-view-3d-frame");
  assert.ok(frame2D && frame3D, "a host that gained a layout got no frames: the views keep the size nothing ever reported for them");
  assert.equal(frame2D.children[0], canvas2D, "the frames were built without the canvases they are there to measure for");
  assert.equal(canvas2D.style.width, "612px", "the 2D canvas was not re-measured to the column the host now lays out");
  assert.equal(canvas2D.style.height, "420px", "the 2D canvas was not re-measured to the row the host now lays out");
  assert.deepEqual([canvas2D.width, canvas2D.height], [612, 420], "the 2D backing store did not follow the box the host now reports");
  assertEveryCanvasFillsItsBox(container, 1, "after the host gained a layout");

  explorer.unmount();
  assert.equal(findByClass(container, "graph-explorer-view-2d-frame"), null, "unmount left the frames behind");
});
