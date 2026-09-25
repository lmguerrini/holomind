import { test } from "node:test";
import assert from "node:assert/strict";

import { createRenderer3D } from "graph-explorer/src/renderer3d.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import { fitProjectedToViewport, frameUsageOf } from "graph-explorer/src/viewport-fit.mjs";
import {
  BACKGROUND_HUE,
  EMPTY_EMPHASIS,
  INNER_MARK_HUE,
  RELATION_EMPHASIS_HUE,
  hueToUnitRgb,
  markForNode,
  strokeForRelation,
} from "graph-explorer/src/marks.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

/** A WebGL2 context double that records what the renderer asks it to draw -- one entry per `drawArrays`
 *  call, with the vertex count and the colour last set -- and every `lineWidth` value it was given, so a
 *  test can read the strokes the GPU was actually asked for without a GPU. Nothing here computes
 *  anything; like the fake DOM's own contexts, it exists so the wiring can be exercised under Node. */
function createRecordingWebGL2Context() {
  const enums = {
    COLOR_BUFFER_BIT: 16384,
    LINES: 1,
    POINTS: 0,
    ARRAY_BUFFER: 34962,
    STATIC_DRAW: 35044,
    FLOAT: 5126,
    VERTEX_SHADER: 35633,
    FRAGMENT_SHADER: 35632,
    COMPILE_STATUS: 35713,
    LINK_STATUS: 35714,
    BLEND: 3042,
    SRC_ALPHA: 770,
    ONE_MINUS_SRC_ALPHA: 771,
  };
  let lastColour = null;
  const draws = [];
  const lineWidths = [];
  const bufferPayloads = [];
  const gl = {
    ...enums,
    createShader: () => ({}),
    shaderSource() {},
    compileShader() {},
    getShaderParameter: () => true,
    getShaderInfoLog: () => "",
    deleteShader() {},
    createProgram: () => ({}),
    attachShader() {},
    linkProgram() {},
    getProgramParameter: () => true,
    getProgramInfoLog: () => "",
    deleteProgram() {},
    getAttribLocation: () => 0,
    getUniformLocation: () => ({}),
    createVertexArray: () => ({}),
    bindVertexArray() {},
    deleteVertexArray() {},
    createBuffer: () => ({}),
    bindBuffer() {},
    bufferData(target, data) {
      bufferPayloads.push([...data]);
    },
    deleteBuffer() {},
    enableVertexAttribArray() {},
    vertexAttribPointer() {},
    uniform4fv(location, value) {
      lastColour = [...value];
    },
    drawArrays(mode, first, count) {
      draws.push({ mode, first, count, colour: lastColour });
    },
    lineWidth(value) {
      lineWidths.push(value);
    },
    viewport() {},
    clearColor() {},
    clear() {},
    useProgram() {},
    enable() {},
    disable() {},
    blendFunc() {},
  };
  return { gl, draws, lineWidths, bufferPayloads };
}

function sameColour(a, b) {
  return Array.isArray(a) && a.length === b.length && a.every((channel, index) => channel === b[index]);
}

const VIEW_3D = Object.freeze({ mode: "3d", projection: "perspective", viewport: { width: 640, height: 480 } });

test("an emphasised relation draws a doubled, offset stroke in the emphasis hue -- and no lineWidth above 1 is ever asked for", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;
  const { screenPositions } = projectSceneToScreen(scene, VIEW_3D);
  const drawnEdges = scene.edges.filter((edge) => screenPositions.has(edge.source) && screenPositions.has(edge.target));
  assert.ok(drawnEdges.length > 1, "the golden scene draws too few relations to tell one emphasised stroke from the rest");
  const relation = drawnEdges[0];

  const { gl, draws, lineWidths } = createRecordingWebGL2Context();
  const canvas = { width: 0, height: 0, getContext: (kind) => (kind === "webgl2" ? gl : null) };
  const renderer = createRenderer3D(canvas);

  // The precondition the two checks below rest on: no relation of this document is drawn in the emphasis
  // hue, so a draw in that hue is the emphasis and nothing else.
  for (const edge of drawnEdges) {
    assert.notEqual(
      strokeForRelation(edge, { familyHue: true }).hue,
      RELATION_EMPHASIS_HUE,
      `relation ${edge.id} is drawn in the emphasis hue, so the emphasis could not be told from the family channel`,
    );
  }

  // An untouched frame: every relation is one width-1 segment, two vertices each, in its own family's hue --
  // counted by colour, so a family drawn in the wrong hue, or a relation drawn twice, shows up as a
  // difference between what the GPU was asked for and what the scene carries.
  renderer.draw(scene, VIEW_3D, { emphasis: EMPTY_EMPHASIS });
  const expectedByHue = new Map();
  for (const edge of drawnEdges) {
    const key = [...hueToUnitRgb(strokeForRelation(edge, { familyHue: true }).hue), 1].join(",");
    expectedByHue.set(key, (expectedByHue.get(key) ?? 0) + 2);
  }
  const drawnByHue = new Map();
  for (const draw of draws.filter((candidate) => candidate.mode === gl.LINES)) {
    const key = draw.colour.join(",");
    drawnByHue.set(key, (drawnByHue.get(key) ?? 0) + draw.count);
  }
  assert.deepEqual(
    drawnByHue,
    expectedByHue,
    "the relations were not drawn one two-vertex segment each, in their own family's hues",
  );
  assert.equal(
    draws.filter((draw) => sameColour(draw.colour, [...hueToUnitRgb(RELATION_EMPHASIS_HUE), 1])).length,
    0,
    "an untouched frame drew the emphasis hue",
  );

  // The same frame with one relation singled out: that relation draws as TWO segments -- four vertices,
  // two offset half a stroke to either side of the centre line -- in the emphasis hue, because
  // gl.lineWidth above 1 is a no-op on most WebGL2 drivers and width alone would render as width 1.
  draws.length = 0;
  renderer.draw(scene, VIEW_3D, { emphasis: { ...EMPTY_EMPHASIS, selectedRelationId: relation.id } });
  const emphasisLines = draws.filter((draw) => draw.mode === gl.LINES && sameColour(draw.colour, [...hueToUnitRgb(RELATION_EMPHASIS_HUE), 1]));
  assert.equal(emphasisLines.length, 1, "the emphasised relation did not draw as one group");
  assert.equal(emphasisLines[0].count, 4, "the emphasised relation did not draw as a doubled, offset stroke");

  const plainAfter = draws.filter((draw) => draw.mode === gl.LINES && !sameColour(draw.colour, [...hueToUnitRgb(RELATION_EMPHASIS_HUE), 1]));
  assert.equal(
    plainAfter.reduce((sum, draw) => sum + draw.count, 0),
    2 * (drawnEdges.length - 1),
    "an unemphasised relation changed with the emphasis",
  );

  // The renderer never asks a driver for a line width the driver may not have: the width comes from the
  // offset pair, not from gl.lineWidth.
  assert.deepEqual(lineWidths, [], "the renderer asked a WebGL2 driver for a line width it cannot rely on");

  // The offset is a rasterisation detail of the stroke alone: the endpoints the renderer reports for the
  // relation are still the ones the view drew it between -- the projection's own positions as the same
  // viewport fit the 2D view applies framed them, and never a point moved by the stroke's offset.
  const fitted = fitProjectedToViewport(screenPositions, VIEW_3D.viewport);
  assert.deepEqual(
    renderer.endpointsOf(relation.id),
    [fitted.get(relation.source), fitted.get(relation.target)],
    "the emphasised stroke's offset moved the endpoints the renderer reports",
  );
});

test("the renderer draws the document's own preset through the viewport fit, moving neither the camera nor a node", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;
  // What the draw may not touch, in the form it can be compared afterwards: the document's own camera
  // presets, and every node's recorded position.
  const cameraBefore = structuredClone(scene.cameraPresets);
  const positionsBefore = structuredClone(scene.nodes.map((node) => [node.id, node.position]));

  const viewport = { width: 620, height: 420 };
  const view = { mode: "3d", projection: "perspective", viewport };
  const { gl } = createRecordingWebGL2Context();
  const canvas = { width: 0, height: 0, getContext: (kind) => (kind === "webgl2" ? gl : null) };
  const renderer = createRenderer3D(canvas);
  const { screenPositions, drawnNodeIds } = renderer.draw(scene, view, { emphasis: EMPTY_EMPHASIS });

  // The positions the GPU was asked to draw at are the framed projection of the document's own preset --
  // the projection the shared math answers, put through the shared fit -- and not a viewpoint of the
  // renderer's own making.
  const { screenPositions: projected } = projectSceneToScreen(scene, view);
  const fitted = fitProjectedToViewport(projected, viewport);
  assert.deepEqual(screenPositions, fitted, "the renderer drew at positions that are not the framed projection of the document's own preset");
  assert.equal(drawnNodeIds.length, fitted.size, "the renderer drew a different set of nodes from the ones the framed projection placed");

  assert.deepEqual(scene.cameraPresets, cameraBefore, "the draw moved or replaced the document's own camera preset");
  assert.deepEqual(
    scene.nodes.map((node) => [node.id, node.position]),
    positionsBefore,
    "the draw recomputed a node's recorded position",
  );

  // And the framed scene is what the frame is measured on, so the recorded complaint -- a small cloud in the
  // middle of the panel -- is answered by the very positions the draw reported.
  const usage = frameUsageOf(screenPositions, viewport);
  assert.ok(
    usage.limitingFraction >= 0.8,
    `the drawn 3D scene uses ${(usage.limitingFraction * 100).toFixed(1)}% of its frame ${usage.limitingDimension}-wise`,
  );

  // The endpoints the renderer reports for a relation -- what hit-testing and the emphasis offset read --
  // are the framed projection's own, for every relation this view drew.
  for (const edge of scene.edges) {
    assert.deepEqual(
      renderer.endpointsOf(edge.id),
      [fitted.get(edge.source), fitted.get(edge.target)],
      `${edge.id}: the renderer reported endpoints that are not the framed projection's own`,
    );
  }

  // A view naming a preset the document does not carry is refused rather than answered with a camera the
  // renderer derived from the nodes: there is no fallback viewpoint at render time.
  assert.throws(
    () => renderer.draw(scene, { ...view, cameraPresetId: "invented" }, { emphasis: EMPTY_EMPHASIS }),
    /is not one of this scene's own presets/,
  );
});

test("the WebGL2 pass draws every node's inner mark as the mark table's own triangles, after every disc", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;
  const { gl, draws, bufferPayloads } = createRecordingWebGL2Context();
  const canvas = { width: 0, height: 0, getContext: (kind) => (kind === "webgl2" ? gl : null) };
  const renderer = createRenderer3D(canvas);
  const { screenPositions, radiusById } = renderer.draw(scene, VIEW_3D, { emphasis: EMPTY_EMPHASIS });

  // A point sprite carries one square of one colour; the second kind channel is a polygon, so it cannot go
  // through the sprite path and is drawn as real geometry instead. Exactly one such group is asked for, it
  // is the last thing drawn (so nothing paints over a hole), and it is the field's own colour at full alpha.
  const triangles = draws.filter((draw) => draw.mode === gl.TRIANGLES);
  assert.equal(triangles.length, 1, "the pass did not draw exactly one inner-mark group");
  assert.equal(draws[draws.length - 1], triangles[0], "a disc was drawn after the inner marks: a hole can be painted over");
  assert.deepEqual(triangles[0].colour, [...hueToUnitRgb(INNER_MARK_HUE), 1], "the inner marks are not the field's own colour");
  assert.deepEqual(triangles[0].colour, [...hueToUnitRgb(BACKGROUND_HUE), 1]);
  assert.equal(triangles[0].first, 0);

  // The vertices are the table's own polygons, scaled by the radius the node was actually drawn at and put
  // through the same clip-space conversion every other vertex goes through -- the same shape the Canvas2D
  // renderer, the reference rasteriser and the SVG still draw, and not a second shape table kept beside it.
  const expected = [];
  let vertexCount = 0;
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const radius = radiusById.get(node.id);
    for (const polygon of markForNode(node).inner.polygons) {
      // A convex polygon fans into `n - 2` triangles sharing its first vertex -- which is why every glyph
      // is convex, and the property the inner-mark suite checks the table for.
      for (let index = 1; index < polygon.length - 1; index += 1) {
        for (const point of [polygon[0], polygon[index], polygon[index + 1]]) {
          expected.push((position[0] + point[0] * radius) / VIEW_3D.viewport.width * 2 - 1);
          expected.push(1 - ((position[1] + point[1] * radius) / VIEW_3D.viewport.height) * 2);
          vertexCount += 1;
        }
      }
    }
  }
  assert.ok(vertexCount > 0, "the golden scene drew no inner mark to check");
  assert.equal(triangles[0].count, vertexCount, "the inner-mark group carries a different number of vertices from the table's own");
  // The group is the last draw, so its payload is the last triple `uploadAndDraw` uploaded: positions,
  // then sizes, then alphas, three per call.
  const payload = bufferPayloads[3 * (draws.length - 1)];
  assert.equal(payload.length, expected.length, "the inner-mark group's own position payload is a different length");
  payload.forEach((value, index) => {
    assert.ok(Math.abs(value - expected[index]) < 1e-6, `inner-mark vertex ${index} is not the table's own vertex`);
  });

  // Every drawn node contributes at least one triangle, because every glyph in the table is a polygon of
  // three vertices or more: the channel is on every mark and not a flourish on a handful of kinds.
  assert.ok(
    vertexCount >= 3 * screenPositions.size,
    `${screenPositions.size} marks were drawn but the inner-mark group carries only ${vertexCount / 3} triangles`,
  );
});

test("a ratio-scaled backing store draws every point sprite at its CSS size doubled, and line segments stay width 1", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;

  /** One draw's own size payload and whether it drew points: the payload order inside one
   *  `uploadAndDraw` is positions, sizes, alphas, so each draw's sizes are the payload three places on
   *  from where its positions went. */
  const runOnce = (view) => {
    const { gl, draws, bufferPayloads } = createRecordingWebGL2Context();
    const canvas = { width: 0, height: 0, getContext: (kind) => (kind === "webgl2" ? gl : null) };
    createRenderer3D(canvas).draw(scene, view, { emphasis: EMPTY_EMPHASIS });
    return draws.map((draw, index) => ({ points: draw.mode === gl.POINTS, sizes: bufferPayloads[3 * index + 1] }));
  };

  const plain = runOnce(VIEW_3D);
  const doubled = runOnce({ ...VIEW_3D, viewport: { width: 1280, height: 960 }, pixelRatio: 2 });
  assert.equal(plain.length, doubled.length, "the two runs drew a different number of groups");

  let sprites = 0;
  for (const [index, { points, sizes }] of plain.entries()) {
    assert.equal(doubled[index].points, points, `group ${index}: the ratio changed which groups drew points`);
    if (points) {
      assert.deepEqual(
        doubled[index].sizes.map((size) => size / 2),
        sizes,
        `group ${index}: a point sprite was not drawn at its CSS size doubled`,
      );
      sprites += sizes.length;
    } else {
      // A line segment's own size payload is the constant 1 in both runs: a segment stays width 1 in
      // device pixels under the ratio too, its emphasis width bought by the offset pair rather than by a
      // line width the driver is free to ignore.
      assert.deepEqual(sizes, sizes.map(() => 1), `group ${index}: a line segment carried a size of its own`);
      assert.deepEqual(doubled[index].sizes, doubled[index].sizes.map(() => 1), `group ${index}: a line segment was resized by the ratio`);
    }
  }
  assert.ok(sprites > 0, "the golden scene drew no point sprite to scale");
});
