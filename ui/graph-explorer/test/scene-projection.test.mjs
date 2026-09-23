/** Camera framing (audit port P-4): what a camera is asked to frame is actually inside the view.
 *
 *  A-16 pins relation *identity* across cameras; nothing pinned that the drawn geometry stays in frame.
 *  These tests read `presentation.camera_presets` and `presentation.node_positions` through the scene and
 *  assert containment of what each projection of the viewer actually draws, over every preset the
 *  document records and every projection it ships. Nothing is computed that reaches the scene: the only
 *  radius used is the largest the mark table can give any node, `nodeRadiusPx(1)`, taken as a bound so a
 *  mark is never half off-screen at its own centre's expense. A node a perspective camera leaves out is
 *  not a containment failure -- the projection omits it rather than drawing it out of frame -- so the
 *  check runs over the ids the projection chose to draw.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { deriveScene } from "graph-explorer/src/engine.mjs";
import { nodeRadiusPx, projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The sentences in which `screenPositions` draws outside the rectangle `viewport` declares, with the
 *  mark's own widest possible radius taken into account. Empty means everything drawn is in frame. */
function outsideTheFrame(viewport, screenPositions, label) {
  const reach = nodeRadiusPx(1);
  const failures = [];
  for (const [id, [x, y]] of screenPositions) {
    if (x - reach < 0 || y - reach < 0 || x + reach > viewport.width || y + reach > viewport.height) {
      failures.push(`${label} drew ${id} at (${x}, ${y}), which with a ${reach}px mark is outside the ${viewport.width}x${viewport.height} viewport`);
    }
  }
  return failures;
}

/** The sentences in which `screenPositions` draws outside the padding box of the viewport that declares
 *  it: the frame a fitted projection promises, with a margin of `viewport.padding` on every side. */
function outsideThePaddingBox(viewport, screenPositions, label) {
  const { padding } = viewport;
  const failures = [];
  for (const [id, [x, y]] of screenPositions) {
    if (x < padding || y < padding || x > viewport.width - padding || y > viewport.height - padding) {
      failures.push(`${label} drew ${id} at (${x}, ${y}), outside the padding box of ${padding}px the viewport declares`);
    }
  }
  return failures;
}

test("every recorded camera preset keeps everything it draws inside the viewport, mark radius included", async () => {
  const scene = deriveScene(await loadGoldenDocument());
  assert.ok(scene.cameraPresets.length > 0, "the golden document records no camera preset to check framing against");

  const failures = [];
  for (const preset of scene.cameraPresets) {
    for (const projection of ["perspective", "orthographic"]) {
      const view = { mode: "3d", cameraPresetId: preset.id, projection };
      const { viewport, screenPositions } = projectSceneToScreen(scene, view);
      failures.push(
        ...outsideTheFrame(viewport, screenPositions, `camera ${preset.id} (${projection})`),
      );
    }
  }
  assert.equal(failures.length, 0, `a camera preset drew outside its own viewport: ${failures.slice(0, 3).join(" | ")}`);
});

test("the 2D view and every preset's orthographic view keep every drawn node inside the declared padding box", async () => {
  const scene = deriveScene(await loadGoldenDocument());
  const views = [{ mode: "2d", label: "the 2D view" }];
  for (const preset of scene.cameraPresets) {
    views.push({ mode: "3d", cameraPresetId: preset.id, projection: "orthographic", label: `camera ${preset.id} (orthographic)` });
  }

  const failures = [];
  for (const { label, ...view } of views) {
    const { viewport, screenPositions } = projectSceneToScreen(scene, view);
    failures.push(...outsideThePaddingBox(viewport, screenPositions, label));
  }
  assert.equal(failures.length, 0, `a fitted projection drew outside the padding box it declares: ${failures.slice(0, 3).join(" | ")}`);
});

test("the framing assertion detects a camera that draws outside the frame", () => {
  // A scene of the suite's own making, never a document: two nodes either side of the origin and a
  // camera standing one world unit in front of them, which throws both of them far off the viewport.
  // The same assertion that passes on the golden document has to fail here, or it would be a check that
  // could not fail and so proved nothing.
  const scene = {
    snapshotId: "framing-negative-control",
    schemaVersion: "1.0",
    layoutSeed: 0,
    cameraPresets: [{ id: "too-close", label: "too close", position: [0, 0, 1], target: [0, 0, 0] }],
    nodes: [
      { id: "left", label: "left", kind: "concept", position: [-10, 0, 0], clusters: [], lensMembership: [], emphasisByLens: {} },
      { id: "right", label: "right", kind: "concept", position: [10, 0, 0], clusters: [], lensMembership: [], emphasisByLens: {} },
    ],
    edges: [],
    clusters: { contexts: [], bridges: [], expansions: new Map(), all: [] },
    lensStates: [],
    paths: [],
    reducedMotionPath: null,
    textEquivalent: "",
    omittedEvidenceCount: 0,
  };
  const { viewport, screenPositions } = projectSceneToScreen(scene, { mode: "3d", cameraPresetId: "too-close", projection: "perspective" });
  const failures = outsideTheFrame(viewport, screenPositions, "the too-close camera");
  assert.ok(failures.length > 0, "no node was drawn outside the frame: the negative control proved nothing");
  assert.match(failures[0], /outside the \d+x\d+ viewport/);
});
