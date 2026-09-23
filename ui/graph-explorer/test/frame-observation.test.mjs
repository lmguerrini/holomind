/** The two halves of one promise: the frames are measured from the first mount, and what they measure is
 *  the frame's own box rather than a rounded reading of it.
 *
 *  The frames exist so that a view is sized by the box the host's stylesheet lays out, not by a size an
 *  earlier draw latched onto the canvas. That only works if the frames are watched: a frame built at the
 *  first mount and never observed is a frame whose later box changes reach nothing, and a view that keeps
 *  the size it was first given. So the first test pins what the observer is given -- the container and both
 *  frames, in that order -- and that a box change reported for a frame is what re-measures the views.
 *
 *  The second is the sub-pixel case the frames make reachable. Above the stylesheet's breakpoint the two
 *  view columns are equal halves of the container, so at an odd viewport width a frame's box is a whole
 *  number of pixels plus a half -- and `clientWidth`, which a browser rounds to an integer, reports that
 *  half *up*. A canvas written from the rounded reading is half a CSS pixel wider than the frame it sits
 *  in; a canvas written from the box itself is exactly its frame's width, never more. The double models
 *  both readings at once: `clientWidth` answers the rounded number, `getBoundingClientRect` the true one,
 *  exactly as a browser does.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const FRAME_2D = "graph-explorer-view-2d-frame";
const FRAME_3D = "graph-explorer-view-3d-frame";

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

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

/** A container whose window's `ResizeObserver` records every target it is handed, so a test can see what
 *  `mount` registered rather than infer it from a later delivery. */
function containerWithRecordingObserver(hostBox) {
  const made = createFakeContainer({ hostBox });
  const observed = [];
  const RealObserver = made.document.defaultView.ResizeObserver;
  let latest = null;
  made.document.defaultView.ResizeObserver = class extends RealObserver {
    constructor(callback) {
      super(callback);
      latest = this;
    }
    observe(target) {
      observed.push(target);
      super.observe(target);
    }
  };
  return { ...made, observed, observer: () => latest };
}

test("both frames are observed from the first mount, not only from a later re-measure", async () => {
  const document_ = await loadGoldenDocument();
  const { container, observed } = containerWithRecordingObserver(() => ({ width: 620, height: 420 }));
  const explorer = mount(container, { document: document_, reducedMotion: true });
  try {
    const frame2D = findByClass(container, FRAME_2D);
    const frame3D = findByClass(container, FRAME_3D);
    assert.ok(frame2D && frame3D, "the host reported a box and got no frames");
    assert.deepEqual(
      observed,
      [container, frame2D, frame3D],
      "the observer was not given the container and both frames, in that order, at the first mount",
    );
  } finally {
    explorer.unmount();
  }

  // And a box change reported for a frame is what re-measures the views inside it: the frame is the
  // element this module measures, and it is the element the host tells.
  {
    const host = { box: { width: 620, height: 420 } };
    const second = containerWithRecordingObserver(() => host.box);
    const explorer2 = mount(second.container, { document: document_, reducedMotion: true });
    try {
      const secondFrame = findByClass(second.container, FRAME_2D);
      const secondCanvas = findByClass(second.container, "graph-explorer-view-2d");
      assert.equal(secondCanvas.style.width, "620px");
      host.box = { width: 512, height: 384 };
      second.observer().callback([{ target: secondFrame, contentRect: { width: 512, height: 384 } }], second.observer());
      assert.equal(secondCanvas.style.width, "512px", "a box change reported for the frame did not reach the view it holds");
      assert.equal(secondCanvas.style.height, "384px");
      assert.deepEqual([secondCanvas.width, secondCanvas.height], [512, 384]);
    } finally {
      explorer2.unmount();
    }
  }
});

test("a canvas is exactly its frame's box, never the rounded reading of it", async () => {
  const document_ = await loadGoldenDocument();
  // The frame's true box is 620.5 x 420.5; its `clientWidth`, as a browser rounds it, is 621.
  const { container, document: fakeDocument } = createFakeContainer({ hostBox: () => ({ width: 621, height: 421 }) });
  for (const ratio of [1, 2]) {
    atPixelRatio(ratio, () => {
      const explorer = mount(container, { document: document_, reducedMotion: true });
      try {
        const frame2D = findByClass(container, FRAME_2D);
        const frame3D = findByClass(container, FRAME_3D);
        const trueBox = { width: 620.5, height: 420.5 };
        for (const frame of [frame2D, frame3D]) {
          frame.getBoundingClientRect = () => ({ left: 0, top: 0, right: trueBox.width, bottom: trueBox.height, ...trueBox });
        }
        assert.equal(frame2D.clientWidth, 621, "the double's rounded reading moved: the check below would prove nothing");
        fakeDocument.flushResizeObservers?.();

        for (const [what, canvas] of [
          ["the 2D canvas", findByClass(container, "graph-explorer-view-2d")],
          ["the 3D canvas", findByClass(container, "graph-explorer-view-3d")],
          ["the label layer", findByClass(container, "graph-explorer-label-layer")],
        ]) {
          const cssWidth = Number.parseFloat(canvas.style.width);
          assert.equal(canvas.style.width, `${trueBox.width}px`, `${what} at ratio ${ratio} was sized from the rounded reading`);
          assert.equal(canvas.style.height, `${trueBox.height}px`, `${what} at ratio ${ratio} was sized from the rounded reading`);
          assert.ok(
            cssWidth <= frame2D.getBoundingClientRect().width,
            `${what} at ratio ${ratio} is ${cssWidth}px wide inside a ${trueBox.width}px frame`,
          );
          assert.equal(canvas.width, Math.round(trueBox.width * ratio), `${what} at ratio ${ratio} has the wrong backing-store width`);
          assert.equal(canvas.height, Math.round(trueBox.height * ratio), `${what} at ratio ${ratio} has the wrong backing-store height`);
        }
      } finally {
        explorer.unmount();
      }
    });
  }
});
