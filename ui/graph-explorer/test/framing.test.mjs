/** The 3D view frames the scene the document's own camera sees, so the marks fill the panel instead of a
 *  small cloud in the middle of it. The two views fit their frames by two different rules, and the
 *  difference is the subject of the first paragraph below: the 2D view's own projection fits each axis
 *  independently to its padded frame -- a per-axis fit, which is why a 2D drawing fills both axes whatever
 *  the cloud's aspect -- while the 3D fit is uniform, one scale on both axes (the smaller of the two the
 *  frame can afford) plus a centring translation, because the 3D drawing is a camera's view of the scene
 *  and a per-axis stretch would change the shape that camera sees. The uniform fit's guarantee is on the
 *  dimension that limits it, and that is the dimension the threshold is read in. The audit measured the
 *  complaint exactly -- at one 620x420 frame the 2D marks occupied 84.5% x 77.1% of the frame and the 3D
 *  marks 40.0% x 47.8% -- and these are the two promises that replace it: the 3D view uses at least the
 *  80% of its frame the capability asks for in the dimension that limits the fit, and it does so without
 *  the one thing the invariants forbid.
 *
 *  What it may not do is as much of the subject as what it may: the fit is a change of framing and never of
 *  viewpoint. It is one scale and one translation applied to every point alike -- no rotation, no
 *  reflection, no per-axis stretch -- so a node is never moved relative to another, two nodes that project
 *  to the same point still do, and the camera is the document's own: read from `camera_presets`, never
 *  moved, never replaced by one derived from where the nodes happen to sit, and a view that names a preset
 *  the document does not carry is refused rather than answered with a camera of the renderer's own. (The
 *  2D view stretches per axis inside the frozen projection module and always has; that is a fact about a
 *  top-down map, whose axes are the page's own, and not a licence for the 3D view to do the same to a
 *  camera's view.)
 *
 *  The capability's threshold is stated in the module that applies the fit (`viewport-fit.mjs`), and the
 *  reading is pinned there: the fraction of frame in the dimension the fit is limited by. The smaller of the
 *  two fractions is deliberately not the number, and the 2D view is the reason -- at the audited frame the
 *  reference view the capability names is itself at 77.1% in its smaller dimension, so a threshold read that
 *  way would fail the very behaviour the 3D view is being asked to match. */

import { test } from "node:test";
import assert from "node:assert/strict";

import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import {
  VIEWPORT_FIT_MARGIN_FRACTION,
  fitMarginReference,
  fitProjectedToViewport,
  frameUsageOf,
  projectedBoundsOf,
} from "graph-explorer/src/viewport-fit.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

/** The frames a host lays the 3D view out at: the column and the definite top row of a 1280x800 and a
 *  1400x1400 page, as `explorer.css` sizes them. */
const FRAMES = [
  { name: "1280x800 columns", viewport: { width: 620, height: 420 } },
  { name: "1400x1400 columns", viewport: { width: 684, height: 420 } },
];

/** The capability's own threshold, and the projections a 3D view may select. */
const THRESHOLD = 0.8;
const PROJECTIONS = ["perspective", "orthographic"];

/** The audit's own measurement of the unframed 3D view at the 620x420 frame, kept as the regression the
 *  fit exists to answer: `marksBoxFractionOfFrame` read 0.400 x 0.478 for the perspective projection. */
const AUDITED_UNFRAMED = { widthFraction: 0.4, heightFraction: 0.478 };

function percent(fraction) {
  return `${(fraction * 100).toFixed(1)}%`;
}

async function goldenScene() {
  return createExplorerController(await loadGoldenDocument()).scene;
}

function inside(actual, expected, tolerance, what) {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `${what}: ${actual} is not within ${tolerance} of ${expected}`,
  );
}

test("the 3D view fills its frame from the document's own camera preset, past the threshold and past the raw projection", async () => {
  const scene = await goldenScene();
  assert.ok(scene.cameraPresets.length > 0, "the golden document records no camera preset to frame");
  for (const { name, viewport } of FRAMES) {
    for (const projection of PROJECTIONS) {
      for (const preset of scene.cameraPresets) {
        const where = `${name}, ${projection}, preset ${preset.id}`;
        const view = { mode: "3d", projection, cameraPresetId: preset.id, viewport };
        const { screenPositions } = projectSceneToScreen(scene, view);
        const framed = fitProjectedToViewport(screenPositions, viewport);
        const usage = frameUsageOf(framed, viewport);
        const raw = frameUsageOf(screenPositions, viewport);
        assert.equal(
          projectedBoundsOf(screenPositions).count,
          scene.nodes.length,
          `${where}: the projection this preset draws does not carry every node, so the frame usage below is of a partial scene`,
        );
        assert.ok(
          usage.limitingFraction >= THRESHOLD,
          `${where}: the framed 3D view uses ${percent(usage.limitingFraction)} of its frame ${usage.limitingDimension}-wise, under the ${percent(THRESHOLD)} the capability asks for`,
        );
        // The check has teeth: the unframed projection is what the audit measured, and it does not pass.
        assert.ok(
          raw.limitingFraction < usage.limitingFraction,
          `${where}: framing the projection filled no more of the frame than leaving it alone (${percent(raw.limitingFraction)} -> ${percent(usage.limitingFraction)})`,
        );
      }
    }
  }

  // The audited numbers themselves, at the frame they were measured at: the unframed perspective view of
  // this document occupies 40.0% across and 47.8% down, exactly as the audit reported.
  const viewport = FRAMES[0].viewport;
  const { screenPositions } = projectSceneToScreen(await goldenScene(), { mode: "3d", projection: "perspective", viewport });
  const raw = frameUsageOf(screenPositions, viewport);
  inside(raw.widthFraction, AUDITED_UNFRAMED.widthFraction, 0.001, "the unframed 3D view's width fraction");
  inside(raw.heightFraction, AUDITED_UNFRAMED.heightFraction, 0.001, "the unframed 3D view's height fraction");
});

test("the fit puts the drawn scene inside the frame's margin, touching it in the dimension that limits it", async () => {
  const scene = await goldenScene();
  for (const { name, viewport } of FRAMES) {
    for (const projection of PROJECTIONS) {
      const where = `${name}, ${projection}`;
      const { screenPositions } = projectSceneToScreen(scene, { mode: "3d", projection, viewport });
      const framed = fitProjectedToViewport(screenPositions, viewport);
      const bounds = projectedBoundsOf(framed);
      // The margin the fit itself used, read from the fit's own rule rather than from the frame's smaller
      // dimension: on a frame that letterboxes the two differ, and a check that read the frame's own
      // smaller dimension would fail a fit that leaves exactly the margin it promises.
      const unframed = projectedBoundsOf(screenPositions);
      const margin =
        VIEWPORT_FIT_MARGIN_FRACTION *
        fitMarginReference(viewport, unframed.maxX - unframed.minX, unframed.maxY - unframed.minY);
      // Every drawn mark is inside the frame with the margin left around it: a mark on the boundary is not
      // flush against the edge, and nothing the camera saw is drawn outside the panel.
      assert.ok(
        bounds.minX >= margin - 1e-6 && bounds.minY >= margin - 1e-6,
        `${where}: a framed mark is drawn inside the frame's own margin (${bounds.minX}, ${bounds.minY} against ${margin})`,
      );
      assert.ok(
        bounds.maxX <= viewport.width - margin + 1e-6 && bounds.maxY <= viewport.height - margin + 1e-6,
        `${where}: a framed mark is drawn outside the frame's margin (${bounds.maxX}, ${bounds.maxY} against ${viewport.width - margin}, ${viewport.height - margin})`,
      );
      // And the margin is not wasted in the dimension that limits the fit: there the scene reaches it, which
      // is what makes the framing the tightest one that still leaves the margin.
      const usage = frameUsageOf(framed, viewport);
      const used = usage.limitingDimension === "width" ? bounds.maxX - bounds.minX : bounds.maxY - bounds.minY;
      const frame = usage.limitingDimension === "width" ? viewport.width : viewport.height;
      inside(used, frame - 2 * margin, 1e-6, `${where}: the framed extent in its limiting dimension (${usage.limitingDimension})`);
      assert.equal(
        usage.limitingFraction,
        usage.limitingDimension === "width" ? usage.widthFraction : usage.heightFraction,
        `${where}: the reported limiting fraction is not the fraction of the limiting dimension`,
      );
    }
  }
});

test("the framing is one scale and one translation: no rotation, no reflection, no stretch, no position re-derived", async () => {
  const scene = await goldenScene();
  for (const { name, viewport } of FRAMES) {
    for (const projection of PROJECTIONS) {
      const where = `${name}, ${projection}`;
      const { screenPositions } = projectSceneToScreen(scene, { mode: "3d", projection, viewport });
      const framed = fitProjectedToViewport(screenPositions, viewport);
      // The same nodes are drawn before and after: framing adds no node the camera did not see and drops
      // none it did, and the unframed projection is left untouched for a caller that wants it.
      assert.deepEqual([...framed.keys()], [...screenPositions.keys()], `${where}: framing changed the set of drawn nodes`);
      const drawn = [...screenPositions].filter(([, p]) => Number.isFinite(p[0]) && Number.isFinite(p[1]));
      assert.ok(drawn.length > 1, `${where}: too few drawn points to tell a similarity from a stretch`);
      // The two probes each scale is read from: the widest pair across for the one, the tallest pair down
      // for the other, so neither ratio is read off a denominator that is nearly zero.
      const widest = (axis) =>
        drawn.reduce(
          ([low, high], entry) => [
            entry[1][axis] < low[1][axis] ? entry : low,
            entry[1][axis] > high[1][axis] ? entry : high,
          ],
          [drawn[0], drawn[0]],
        );
      const [acrossLow, acrossHigh] = widest(0);
      const [downLow, downHigh] = widest(1);
      const scaleAcross = (framed.get(acrossHigh[0])[0] - framed.get(acrossLow[0])[0]) / (acrossHigh[1][0] - acrossLow[1][0]);
      const scaleDown = (framed.get(downHigh[0])[1] - framed.get(downLow[0])[1]) / (downHigh[1][1] - downLow[1][1]);
      assert.ok(Number.isFinite(scaleAcross) && Number.isFinite(scaleDown), `${where}: the probe points do not separate across and down`);
      inside(scaleAcross, scaleDown, 1e-9, `${where}: the framing stretches one axis against the other`);
      assert.ok(scaleAcross > 0, `${where}: the framing mirrors the scene (scale ${scaleAcross})`);
      const [anchorId, anchor] = drawn[0];
      const anchorMoved = framed.get(anchorId);
      for (const [id, position] of drawn) {
        const moved = framed.get(id);
        inside(moved[0], anchorMoved[0] + (position[0] - anchor[0]) * scaleAcross, 1e-6, `${where}: ${id} x under the framing`);
        inside(moved[1], anchorMoved[1] + (position[1] - anchor[1]) * scaleDown, 1e-6, `${where}: ${id} y under the framing`);
      }
      // Two nodes the camera put at the same point are still at the same point, and two it separated are
      // still separated: the framing re-derives no position and collapses none.
      for (const [id, position] of drawn) {
        const distance = Math.hypot(position[0] - anchor[0], position[1] - anchor[1]);
        inside(
          Math.hypot(framed.get(id)[0] - anchorMoved[0], framed.get(id)[1] - anchorMoved[1]),
          distance * scaleAcross,
          1e-6,
          `${where}: ${id}'s distance from ${anchorId} under the framing`,
        );
      }
      // The scene is drawn about the same centre: the fit centres the projection in the frame, which is the
      // one placement that is not a statement about the document.
      const bounds = projectedBoundsOf(framed);
      inside((bounds.minX + bounds.maxX) / 2, viewport.width / 2, 1e-6, `${where}: the framed scene's centre across`);
      inside((bounds.minY + bounds.maxY) / 2, viewport.height / 2, 1e-6, `${where}: the framed scene's centre down`);
    }
  }
});

test("the camera is the document's own: read, never moved, and never answered for by another", async () => {
  const scene = await goldenScene();
  const presetsBefore = structuredClone(scene.cameraPresets);
  const positionsBefore = structuredClone(scene.nodes.map((node) => [node.id, node.position]));
  const viewport = FRAMES[0].viewport;
  for (const projection of PROJECTIONS) {
    for (const preset of scene.cameraPresets) {
      const { screenPositions } = projectSceneToScreen(scene, {
        mode: "3d",
        projection,
        cameraPresetId: preset.id,
        viewport,
      });
      fitProjectedToViewport(screenPositions, viewport);
    }
  }
  assert.deepEqual(scene.cameraPresets, presetsBefore, "framing moved the document's own camera");
  assert.deepEqual(
    scene.nodes.map((node) => [node.id, node.position]),
    positionsBefore,
    "framing recomputed a node's recorded position",
  );

  // A view that names a preset the document does not carry is refused: there is no fallback camera derived
  // from where the nodes happen to sit, because that would be a viewpoint invented at render time.
  assert.throws(
    () => projectSceneToScreen(scene, { mode: "3d", projection: "perspective", cameraPresetId: "invented", viewport }),
    /is not one of this scene's own presets/,
  );

  // The frame follows the recorded camera and nothing else: the same nodes under a different recorded
  // viewpoint frame differently at the same frame. A camera derived from the nodes would not move here.
  const elsewhere = { id: "elsewhere", position: [12000, 900, 300], target: [0, 0, 0] };
  const other = { ...scene, cameraPresets: [elsewhere] };
  const own = fitProjectedToViewport(projectSceneToScreen(scene, { mode: "3d", viewport }).screenPositions, viewport);
  const moved = fitProjectedToViewport(projectSceneToScreen(other, { mode: "3d", viewport }).screenPositions, viewport);
  const differs = [...own.keys()].some(
    (id) => Math.hypot(moved.get(id)[0] - own.get(id)[0], moved.get(id)[1] - own.get(id)[1]) > 1,
  );
  assert.ok(differs, "the framed scene did not change when the document's own camera did, so the frame is not read from the camera");
});

test("a projection with nothing to frame comes back exactly as it came in", async () => {
  const viewport = FRAMES[0].viewport;
  // Nothing at all: an empty projection is returned empty, not filled with a NaN the empty-view notices
  // would have to tell apart from a drawn mark.
  assert.deepEqual(fitProjectedToViewport(new Map(), viewport), new Map());

  // One point: a projection with no extent has no fit, and the point is carried through as it was.
  const single = new Map([["only", [37, 11]]]);
  assert.deepEqual(fitProjectedToViewport(single, viewport), single);

  // Every point lost to the near plane: the non-finite coordinates are the projection's own answer about
  // what it drew, and the framing does not turn them into a drawn position at NaN.
  const degenerate = new Map([
    ["a", [Number.NaN, Number.NaN]],
    ["b", [Number.POSITIVE_INFINITY, 4]],
  ]);
  const carried = fitProjectedToViewport(degenerate, viewport);
  assert.deepEqual([...carried.keys()], ["a", "b"], "a projection with no finite point lost a node");
  assert.ok(Number.isNaN(carried.get("a")[0]) && Number.isNaN(carried.get("a")[1]), "a non-finite point was given a position");
  assert.equal(carried.get("b")[0], Number.POSITIVE_INFINITY, "a non-finite point was given a position");
  assert.deepEqual(frameUsageOf(carried, viewport), { widthFraction: 0, heightFraction: 0, limitingDimension: null, limitingFraction: 0 });

  // A camera that sees nothing: every node is behind it, so the projection draws none. The framing of an
  // empty projection is empty too -- the empty-view notice is what says so, and a fit that invented a point
  // would take that notice away.
  const scene = await goldenScene();
  const lookingAway = { id: "away", position: [0, 0, 1e9], target: [0, 0, 2e9] };
  const blind = { ...scene, cameraPresets: [lookingAway] };
  const { screenPositions } = projectSceneToScreen(blind, { mode: "3d", projection: "perspective", viewport });
  assert.equal(screenPositions.size, 0, "a camera looking away from every node still projected one");
  const framed = fitProjectedToViewport(screenPositions, viewport);
  assert.equal(framed.size, 0, "the framing invented a point for a camera that saw none");
  assert.deepEqual(frameUsageOf(framed, viewport), { widthFraction: 0, heightFraction: 0, limitingDimension: null, limitingFraction: 0 });
});
