import { test } from "node:test";
import assert from "node:assert/strict";

import { createRenderer3D } from "graph-explorer/src/renderer3d.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { BARRIER_CALLS, completionBarrierOf, createRecordingContext } from "./support/gl-completion-barrier.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

/** The source change this port waits for, named where the skip that records it is: two calls at the end of
 *  `createRenderer3D`'s `draw()`, after its last `uploadAndDraw` and before it returns, in the order a
 *  completion barrier is made of (`readPixels` to drain the frame, `finish` to wait for the rest). Nothing
 *  in the test tree can issue those calls for it, which is why this stays a skip rather than a pass. */
const NEEDS_SRC = [
  "NEEDS_SRC (EX-003 port P-5): a frame the 3D renderer draws is complete before draw() returns only if",
  "draw() asks its context for a completion barrier -- readPixels then finish -- as the last thing it asks",
  "for, and src/renderer3d.mjs asks for neither: its draw() returns straight after its last uploadAndDraw and",
  "its teardown, so on this tree the pin reads `draw() issued 0 frame-completion barrier(s) after 12 draw",
  "call(s), and the last thing the context was asked for was deleteVertexArray` (the run with the skip",
  "removed is §5.11 of the report). Issuing those two calls is a change to src/, which this port does not",
  "make, so the pin stays skipped with that named rather than passing vacuously.",
].join(" ");

const VIEW_3D = Object.freeze({ mode: "3d", projection: "perspective", viewport: { width: 640, height: 480 } });

/** Wraps the recording double's `gl` as a canvas-like host, the way `test/renderer3d.test.mjs` does. */
function canvasOf(gl) {
  return { width: 0, height: 0, getContext: (kind) => (kind === "webgl2" ? gl : null) };
}

/** The checker's own stand-in for a renderer that does end its draws in a barrier: it asks the context for
 *  `count` draws and then for the two barrier calls, in that order -- exactly the shape the pin below
 *  requires of `createRenderer3D`'s own `draw()`. It exists so the checker can be seen to accept the
 *  correct shape, and not only to refuse the incorrect ones. */
function drawWithBarrier(context, count) {
  for (let index = 0; index < count; index += 1) context.gl.drawArrays(context.gl.POINTS, 0, 1);
  context.gl.readPixels(0, 0, 1, 1, context.gl.FLOAT, context.gl.FLOAT, new Float32Array(4));
  context.gl.finish();
}

test("the checker accepts the shape it asks for: draws followed by readPixels then finish, last of all", () => {
  const context = createRecordingContext();
  drawWithBarrier(context, 3);
  const verdict = completionBarrierOf(context.calls);
  assert.equal(verdict.draws, 3);
  assert.equal(verdict.barriers, 1, "a barrier pair asked for once was counted more than once");
  assert.equal(verdict.barrierAfterLastDraw, true, "the barrier was not read as sitting after the last draw");
  assert.equal(verdict.complete, true, verdict.detail);
});

test("the checker refuses the shapes that leave a frame half-composited, and says which", () => {
  // No barrier at all -- the shape the shipped renderer is in.
  const unbarriered = createRecordingContext();
  unbarriered.gl.drawArrays(unbarriered.gl.POINTS, 0, 1);
  const unbarrieredVerdict = completionBarrierOf(unbarriered.calls);
  assert.equal(unbarrieredVerdict.complete, false);
  assert.equal(unbarrieredVerdict.barrierAfterLastDraw, false);
  assert.match(unbarrieredVerdict.detail, /0 frame-completion barrier\(s\) after 1 draw call\(s\)/);
  assert.match(unbarrieredVerdict.detail, /asked for was drawArrays$/);

  // Half a barrier: a readPixels no finish follows, so nothing waits for what is still in flight.
  const halfBarrier = createRecordingContext();
  halfBarrier.gl.drawArrays(halfBarrier.gl.POINTS, 0, 1);
  halfBarrier.gl.readPixels(0, 0, 1, 1, halfBarrier.gl.FLOAT, halfBarrier.gl.FLOAT, new Float32Array(4));
  const halfVerdict = completionBarrierOf(halfBarrier.calls);
  assert.equal(halfVerdict.barriers, 0, "a readPixels with no finish after it was counted as a barrier");
  assert.equal(halfVerdict.complete, false, halfVerdict.detail);

  // The barrier in the wrong place: the context draws again after it, so the last frame is not covered.
  const lateBarrier = createRecordingContext();
  drawWithBarrier(lateBarrier, 1);
  lateBarrier.gl.drawArrays(lateBarrier.gl.POINTS, 0, 1);
  const lateVerdict = completionBarrierOf(lateBarrier.calls);
  assert.equal(lateVerdict.complete, false, lateVerdict.detail);
  assert.equal(lateVerdict.barrierAfterLastDraw, false, "a barrier from an earlier frame was read as covering a later one");
});

test("the checker refuses a log with no draw in it, so a renderer that draws nothing cannot pass as complete", () => {
  const idle = createRecordingContext();
  drawWithBarrier(idle, 0);
  const verdict = completionBarrierOf(idle.calls);
  assert.equal(idle.calls.length, BARRIER_CALLS.length, "the log carries more than the two barrier calls");
  assert.equal(verdict.barriers, 1, "the barrier pair was not read off the log");
  assert.equal(verdict.complete, false, "a context that drew nothing was judged to have completed a frame");
  assert.match(verdict.detail, /asked to draw nothing/);
});

test(
  "the 3D renderer's draw() ends in a frame-completion barrier, so no caller can read a half-composited frame",
  { skip: NEEDS_SRC },
  async () => {
    const scene = createExplorerController(await loadGoldenDocument()).scene;
    assert.ok(scene.edges.length > 0 && scene.nodes.length > 0, "the golden scene drew nothing to wait for");

    const context = createRecordingContext();
    const renderer = createRenderer3D(canvasOf(context.gl));
    for (const projection of ["perspective", "orthographic"]) {
      for (const preset of scene.cameraPresets) {
        renderer.draw(scene, { ...VIEW_3D, cameraPresetId: preset.id, projection });
      }
    }

    const verdict = completionBarrierOf(context.calls);
    assert.ok(verdict.draws > 0, "the renderer asked the context to draw nothing, so the check proved nothing");
    assert.equal(verdict.complete, true, `draw() issued no frame-completion barrier: ${verdict.detail}`);
  },
);
