import { test } from "node:test";
import assert from "node:assert/strict";

import { createRenderer3D } from "graph-explorer/src/renderer3d.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import {
  EMPTY_EMPHASIS,
  RELATION_EMPHASIS_HUE,
  RELATION_STROKE_HUE,
  hueToUnitRgb,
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

  // An untouched frame: every relation is one width-1 segment, two vertices each, in the plain stroke.
  renderer.draw(scene, VIEW_3D, { emphasis: EMPTY_EMPHASIS });
  const plainLines = draws.filter((draw) => draw.mode === gl.LINES && sameColour(draw.colour, [...hueToUnitRgb(RELATION_STROKE_HUE), 1]));
  const plainVertices = plainLines.reduce((sum, draw) => sum + draw.count, 0);
  assert.equal(plainVertices, 2 * drawnEdges.length, "a plain relation is not one two-vertex segment");
  assert.equal(draws.filter((draw) => sameColour(draw.colour, [...hueToUnitRgb(RELATION_EMPHASIS_HUE), 1])).length, 0, "an untouched frame drew the emphasis hue");

  // The same frame with one relation singled out: that relation draws as TWO segments -- four vertices,
  // two offset half a stroke to either side of the centre line -- in the emphasis hue, because
  // gl.lineWidth above 1 is a no-op on most WebGL2 drivers and width alone would render as width 1.
  draws.length = 0;
  renderer.draw(scene, VIEW_3D, { emphasis: { ...EMPTY_EMPHASIS, selectedRelationId: relation.id } });
  const emphasisLines = draws.filter((draw) => draw.mode === gl.LINES && sameColour(draw.colour, [...hueToUnitRgb(RELATION_EMPHASIS_HUE), 1]));
  assert.equal(emphasisLines.length, 1, "the emphasised relation did not draw as one group");
  assert.equal(emphasisLines[0].count, 4, "the emphasised relation did not draw as a doubled, offset stroke");

  const plainAfter = draws.filter((draw) => draw.mode === gl.LINES && sameColour(draw.colour, [...hueToUnitRgb(RELATION_STROKE_HUE), 1]));
  assert.equal(
    plainAfter.reduce((sum, draw) => sum + draw.count, 0),
    2 * (drawnEdges.length - 1),
    "an unemphasised relation changed with the emphasis",
  );

  // The renderer never asks a driver for a line width the driver may not have: the width comes from the
  // offset pair, not from gl.lineWidth.
  assert.deepEqual(lineWidths, [], "the renderer asked a WebGL2 driver for a line width it cannot rely on");

  // The offset is a rasterisation detail of the stroke alone: the endpoints the renderer reports for the
  // relation are still the projection's own, un-offset.
  assert.deepEqual(
    renderer.endpointsOf(relation.id),
    [screenPositions.get(relation.source), screenPositions.get(relation.target)],
    "the emphasised stroke's offset moved the endpoints the renderer reports",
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
