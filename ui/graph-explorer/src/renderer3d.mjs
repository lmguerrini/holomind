/** The WebGL2 renderer: draws the same scene model, over the same node identities, the same projection
 *  math (`scene-projection.mjs`) and the same mark table (`marks.mjs`) as the Canvas2D renderer and the
 *  reference rasteriser, with an orthographic or a perspective camera drawn from
 *  `presentation.camera_presets`. The camera only ever changes the view a fixed scene is seen through --
 *  it never re-derives the scene, and it never changes a relation's family, claim type or grounding mode
 *  (A-16). Screen positions are computed once on the CPU, by the shared projection math, and simply
 *  uploaded as clip-space geometry, so hit-testing (`pick`, `endpointsOf`) reads the exact same
 *  coordinates the GPU was asked to draw. The mark table's radii and widths are CSS pixels; where the
 *  backing store was scaled by a device pixel ratio (`view.pixelRatio`), each is multiplied into device
 *  pixels -- the point sprites, the offset stroke pair and the hit radii all grow by the same factor, so
 *  a mark keeps its physical size relative to the layout.
 *
 *  Nodes are point sprites: the fragment shader discards every fragment outside the unit disc read from
 *  `gl_PointCoord`, so a point sprite is a disc here exactly as it is a disc in the other three
 *  renderers. A node's *inner* mark -- the second kind channel -- is the one thing a point sprite cannot
 *  carry, so it is uploaded as the mark table's own polygons, fan-triangulated into clip space and drawn
 *  in the field's own colour after every disc: the same vertices, and so the same hole, as the Canvas2D
 *  renderer, the reference rasteriser and the SVG still draw. Under a perspective camera the drawn radius and the drawn alpha attenuate linearly with the
 *  node's own depth along the camera's forward axis, between the two fixed constants below -- a cue read
 *  from the projection's own depth, moving no node and deriving no position. */

import { BACKGROUND_HUE, EMPTY_EMPHASIS, INNER_MARK_HUE, RELATION_EMPHASIS_WIDTH_PX, hueToUnitRgb, markForNode, nodeIsEmphasised, pixelRatioOf, relationIsEmphasised, strokeForRelation } from "./marks.mjs";
import { planPresentation } from "./labels.mjs";
import { projectSceneToScreen } from "./scene-projection.mjs";
import { fitProjectedToViewport } from "./viewport-fit.mjs";
import { pickNode } from "./hit-testing.mjs";

const VERTEX_SHADER_SOURCE = `#version 300 es
in vec2 a_clipPosition;
in float a_pointSize;
in float a_alpha;
out float v_alpha;
void main() {
  gl_Position = vec4(a_clipPosition, 0.0, 1.0);
  gl_PointSize = a_pointSize;
  v_alpha = a_alpha;
}`;

const FRAGMENT_SHADER_SOURCE = `#version 300 es
precision mediump float;
uniform vec4 u_colour;
in float v_alpha;
out vec4 outColour;
void main() {
  vec2 offset = gl_PointCoord * 2.0 - 1.0;
  if (dot(offset, offset) > 1.0) discard;
  outColour = vec4(u_colour.rgb, u_colour.a * v_alpha);
}`;

/** The two fixed constants the depth cue runs between, in world units along the camera's forward axis: a
 *  node at or nearer than `NEAR` draws at full radius and full alpha, one at or beyond `FAR` draws at the
 *  attenuated floor, and everything between interpolates linearly. */
const DEPTH_CUE_NEAR = 6000;
const DEPTH_CUE_FAR = 11000;
const DEPTH_CUE_MIN_RADIUS_SCALE = 0.45;
const DEPTH_CUE_MIN_ALPHA = 0.35;

function compileShader(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const info = gl.getShaderInfoLog(shader);
    gl.deleteShader(shader);
    throw new Error(`createRenderer3D could not compile a shader: ${info}`);
  }
  return shader;
}

function linkProgram(gl) {
  const program = gl.createProgram();
  gl.attachShader(program, compileShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER_SOURCE));
  gl.attachShader(program, compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER_SOURCE));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    const info = gl.getProgramInfoLog(program);
    gl.deleteProgram(program);
    throw new Error(`createRenderer3D could not link its program: ${info}`);
  }
  return program;
}

function toClipSpace([x, y], viewport) {
  return [(x / viewport.width) * 2 - 1, 1 - (y / viewport.height) * 2];
}

function clamp01(value) {
  return value < 0 ? 0 : value > 1 ? 1 : value;
}

/** How far along the camera's own forward axis a world position sits. This reads the same camera
 *  transform `scene-projection.mjs` folds into its own projection, taken here only as a scalar depth for
 *  the cue above: it derives no position, and the position actually drawn still comes from the shared
 *  projection alone. */
function forwardDepth(cameraPreset, position) {
  const dx = cameraPreset.target[0] - cameraPreset.position[0];
  const dy = cameraPreset.target[1] - cameraPreset.position[1];
  const dz = cameraPreset.target[2] - cameraPreset.position[2];
  const length = Math.sqrt(dx * dx + dy * dy + dz * dz);
  if (length === 0) return null;
  return (
    ((position[0] - cameraPreset.position[0]) * dx +
      (position[1] - cameraPreset.position[1]) * dy +
      (position[2] - cameraPreset.position[2]) * dz) /
    length
  );
}

/** How far through the depth cue a node at `depth` sits: 0 at `DEPTH_CUE_NEAR`, 1 at `DEPTH_CUE_FAR`,
 *  linear in between, and 0 for a view with no perspective depth at all. */
function depthFraction(depth) {
  if (depth === null || !Number.isFinite(depth)) return 0;
  return clamp01((depth - DEPTH_CUE_NEAR) / (DEPTH_CUE_FAR - DEPTH_CUE_NEAR));
}

/** One relation as the vertices the GPU is asked to draw between its two projected endpoints: a single
 *  segment for the plain stroke, and -- for the emphasised stroke -- the same segment drawn twice, each
 *  copy offset half a plain stroke's width to either side of the centre line. `gl.lineWidth` above 1 is a
 *  no-op on most WebGL2 drivers (the wide-line range is [1, 1] everywhere but a handful of desktop ones),
 *  so stroke width alone cannot carry the emphasis here the way it does in the Canvas2D renderer; two
 *  offset segments cover exactly the emphasised width's own pixels on every driver, in the emphasis hue
 *  the mark table already gives the stroke. The offset is a rasterisation detail of the stroke alone: the
 *  endpoints stay the projection's own, so hit-testing and `endpointsOf` read the un-offset line. */
function edgeVertices(from, to, viewport, emphasised, pixelRatio) {
  const centre = [toClipSpace(from, viewport), toClipSpace(to, viewport)];
  if (!emphasised) return centre;
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const length = Math.hypot(dx, dy);
  if (length === 0) return [...centre, ...centre]; // a zero-length edge doubles itself; no offset can be defined
  // A pair of width-1 lines offset ±(w·r−1)/2 covers exactly w·r device pixels -- the mark table's CSS
  // width scaled by the ratio the backing store was scaled by.
  const offset = (RELATION_EMPHASIS_WIDTH_PX * pixelRatio - 1) / 2;
  const nx = (-dy / length) * offset;
  const ny = (dx / length) * offset;
  return [
    toClipSpace([from[0] + nx, from[1] + ny], viewport),
    toClipSpace([to[0] + nx, to[1] + ny], viewport),
    toClipSpace([from[0] - nx, from[1] - ny], viewport),
    toClipSpace([to[0] - nx, to[1] - ny], viewport),
  ];
}

/** Wraps one WebGL2-capable canvas as a renderer of the scene model. `view.projection` selects
 *  `"perspective"` (default) or `"orthographic"`, over `view.cameraPresetId` (defaulting to the scene's
 *  first recorded preset). */
export function createRenderer3D(canvas) {
  if (!canvas || typeof canvas.getContext !== "function") {
    throw new Error("createRenderer3D requires a canvas-like host with getContext('webgl2')");
  }
  const gl = canvas.getContext("webgl2");
  if (!gl) throw new Error("createRenderer3D could not obtain a WebGL2 rendering context from the given canvas");

  const program = linkProgram(gl);
  const positionAttribute = gl.getAttribLocation(program, "a_clipPosition");
  const pointSizeAttribute = gl.getAttribLocation(program, "a_pointSize");
  const alphaAttribute = gl.getAttribLocation(program, "a_alpha");
  const colourUniform = gl.getUniformLocation(program, "u_colour");

  let lastDraw = null;

  function uploadAndDraw(clipPositions, pointSizes, alphas, colour, mode) {
    const vertexArray = gl.createVertexArray();
    gl.bindVertexArray(vertexArray);

    const positionBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, positionBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(clipPositions.flat()), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(positionAttribute);
    gl.vertexAttribPointer(positionAttribute, 2, gl.FLOAT, false, 0, 0);

    const sizeBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, sizeBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pointSizes), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(pointSizeAttribute);
    gl.vertexAttribPointer(pointSizeAttribute, 1, gl.FLOAT, false, 0, 0);

    const alphaBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, alphaBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(alphas), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(alphaAttribute);
    gl.vertexAttribPointer(alphaAttribute, 1, gl.FLOAT, false, 0, 0);

    gl.uniform4fv(colourUniform, colour);
    // No gl.lineWidth here, on purpose: above 1 it is a no-op on most WebGL2 drivers, so an emphasised
    // stroke buys its extra width with a second, offset segment instead (see `edgeVertices`).
    gl.drawArrays(mode, 0, clipPositions.length);

    gl.deleteBuffer(positionBuffer);
    gl.deleteBuffer(sizeBuffer);
    gl.deleteBuffer(alphaBuffer);
    gl.bindVertexArray(null);
    gl.deleteVertexArray(vertexArray);
  }

  function draw(scene, view = {}, options = {}) {
    const mode3D = { ...view, mode: "3d", projection: view.projection ?? "perspective" };
    const { screenPositions: projectedPositions, viewport } = projectSceneToScreen(scene, mode3D);
    // The framing the 2D view has always had, applied to the 3D projection of the document's own camera
    // preset: a uniform scale and a centring translation, so the scene this camera sees fills the frame it
    // is drawn in instead of the middle of it. The camera is read, never moved (`viewport-fit.mjs`), and an
    // empty projection is left exactly as it came back.
    const screenPositions = fitProjectedToViewport(projectedPositions, viewport);
    // The ratio this backing store was scaled by: the mark table's radii and widths are CSS pixels, so
    // each is multiplied into the device pixels the point sprites and the offset stroke pair cover.
    const pixelRatio = pixelRatioOf(view);

    canvas.width = viewport.width;
    canvas.height = viewport.height;
    gl.viewport(0, 0, viewport.width, viewport.height);
    gl.clearColor(...hueToUnitRgb(BACKGROUND_HUE), 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(program);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    const emphasis = options.emphasis ?? EMPTY_EMPHASIS;
    const activeLensId = options.activeLensId;
    // The combined reading: several lenses drawn at once, which is what a comparison of two of them means
    // here. Read straight through to the mark table, which is the one place the combination is defined.
    // A pair's *hue* channel is 2D-only by design (`LENS_PAIR_HUES`): this view keeps drawing the pair in
    // the kind hues it always drew them in, so the one projection the pair is compared under is the 2D
    // view's own -- and the pair's sentence on the page says which view carries the comparison.
    const activeLensIds = options.activeLensIds;
    // A starting text for each label, where the caller has already seen what both views print and wants
    // the two to agree (see `planLabels`). `undefined` draws every label from its own recorded text.
    const textFor = options.textFor;

    // The depth cue is a fact about a perspective camera alone: an orthographic projection has no depth
    // to read, so every node draws at the attenuation floor's other end -- full radius, full alpha.
    const cameraPreset =
      mode3D.projection === "perspective"
        ? scene.cameraPresets.find((preset) => preset.id === (view.cameraPresetId ?? scene.cameraPresets[0]?.id)) ?? null
        : null;

    const drawnEdgeEndpoints = new Map();
    const edgeGroups = new Map();
    for (const edge of scene.edges) {
      const from = screenPositions.get(edge.source);
      const to = screenPositions.get(edge.target);
      if (!from || !to) continue; // an endpoint this projection left undrawn is never drawn here either.
      const emphasised = relationIsEmphasised(emphasis, edge.id);
      // The family channel, as in the 2D view: each relation is stroked in its own family's hue, so the
      // families are recoverable from the frame rather than only from the legend beside it.
      const stroke = strokeForRelation(edge, { emphasised, familyHue: true });
      const group = edgeGroups.get(stroke.hue) ?? { stroke, clipPositions: [] };
      group.clipPositions.push(...edgeVertices(from, to, viewport, emphasised, pixelRatio));
      edgeGroups.set(stroke.hue, group);
      drawnEdgeEndpoints.set(edge.id, [from, to]);
    }
    for (const { stroke, clipPositions } of edgeGroups.values()) {
      uploadAndDraw(
        clipPositions,
        clipPositions.map(() => 1),
        clipPositions.map(() => 1),
        [...hueToUnitRgb(stroke.hue), 1],
        gl.LINES,
      );
    }

    const radiusById = new Map();
    const drawnNodeIds = [];
    const spriteGroups = new Map();
    const ringGroups = new Map();
    const innerVertices = [];
    for (const node of scene.nodes) {
      const position = screenPositions.get(node.id);
      if (!position) continue;
      const mark = markForNode(node, {
        activeLensId,
        activeLensIds,
        selected: emphasis.selectedId === node.id,
        emphasised: nodeIsEmphasised(emphasis, node.id),
      });
      const depth = cameraPreset ? forwardDepth(cameraPreset, node.position) : null;
      const fraction = depthFraction(depth);
      const radiusScale = 1 - fraction * (1 - DEPTH_CUE_MIN_RADIUS_SCALE);
      const alphaScale = 1 - fraction * (1 - DEPTH_CUE_MIN_ALPHA);
      const radius = mark.radius * radiusScale * pixelRatio;

      radiusById.set(node.id, radius);
      drawnNodeIds.push(node.id);

      const clip = toClipSpace(position, viewport);
      const group = spriteGroups.get(mark.hue) ?? { hue: mark.hue, clipPositions: [], pointSizes: [], alphas: [] };
      group.clipPositions.push(clip);
      group.pointSizes.push(radius * 2);
      group.alphas.push(alphaScale);
      spriteGroups.set(mark.hue, group);

      if (mark.ring) {
        const ringRadius = (mark.radius + mark.ring.width) * pixelRatio;
        const ring = ringGroups.get(mark.ring.hue) ?? { hue: mark.ring.hue, clipPositions: [], pointSizes: [], alphas: [] };
        ring.clipPositions.push(clip);
        ring.pointSizes.push(ringRadius * 2 * radiusScale);
        ring.alphas.push(alphaScale);
        ringGroups.set(mark.ring.hue, ring);
      }

      // The second kind channel, as the geometry the GPU is asked to draw: the mark table's own inner-mark
      // polygons, scaled by the radius this node was just drawn at, converted to clip space and fanned into
      // triangles. The point-sprite path cannot carry them -- a point sprite is one square sprite whose
      // fragment shader keeps only a disc -- so the channel is real geometry here while the disc stays a
      // sprite, which is the one place the two paths differ and the reason these vertices are the table's
      // rather than a second shape table kept beside it.
      if (mark.inner) {
        for (const polygon of mark.inner.polygons) {
          for (let index = 1; index < polygon.length - 1; index += 1) {
            for (const point of [polygon[0], polygon[index], polygon[index + 1]]) {
              innerVertices.push(
                toClipSpace([position[0] + point[0] * radius, position[1] + point[1] * radius], viewport),
              );
            }
          }
        }
      }
    }
    // Where every label goes, on what plate, with what leader -- and what this document's own clusters
    // enclose. The WebGL pass draws no text (it has no font engine and no glyph geometry), so the placement
    // is handed to the label layer above it, which paints exactly these runs at exactly these positions.
    // `options.measureText` is the label layer's own font engine, where the host has one: this pass draws
    // no glyphs, so the plate each label will sit on is measured on the context that will paint it.
    const presentation = planPresentation(scene, {
      screenPositions,
      radiusById,
      viewport,
      pixelRatio,
      measureText: options.measureText,
      textFor,
    });
    const textRuns = presentation.labelRuns.map((run) => ({ nodeId: run.nodeId, text: run.text, x: run.x, y: run.y }));
    for (const run of presentation.clusterRuns) textRuns.push({ clusterId: run.clusterId, text: run.text, x: run.x, y: run.y });
    // A ring is drawn as a slightly larger disc behind the mark's own disc: the point-sprite fragment
    // shader has one shape, so a ring is the part of the larger disc the smaller one does not cover.
    for (const { hue, clipPositions, pointSizes, alphas } of ringGroups.values()) {
      uploadAndDraw(clipPositions, pointSizes, alphas, [...hueToUnitRgb(hue), 1], gl.POINTS);
    }
    for (const { hue, clipPositions, pointSizes, alphas } of spriteGroups.values()) {
      uploadAndDraw(clipPositions, pointSizes, alphas, [...hueToUnitRgb(hue), 1], gl.POINTS);
    }
    // The inner marks last: every one of them is a hole through to the field, so nothing may be drawn over
    // one. Full alpha, and the field's own colour, which together replace the pixels under the glyph with
    // exactly the colour the frame was cleared to -- the same hole the other three renderers paint, at any
    // depth, where painting the glyph at the disc's own depth alpha would have made it a highlight.
    if (innerVertices.length > 0) {
      uploadAndDraw(
        innerVertices,
        innerVertices.map(() => 1),
        innerVertices.map(() => 1),
        [...hueToUnitRgb(INNER_MARK_HUE), 1],
        gl.TRIANGLES,
      );
    }

    lastDraw = { drawnNodeIds, screenPositions, radiusById, drawnEdgeEndpoints, textRuns };
    return { viewport, screenPositions, radiusById, drawnNodeIds, textRuns, pixelRatio, presentation };
  }

  function pick(x, y) {
    if (!lastDraw) return null;
    return pickNode(lastDraw.drawnNodeIds, lastDraw.screenPositions, lastDraw.radiusById, x, y);
  }

  function endpointsOf(edgeId) {
    if (!lastDraw) return null;
    return lastDraw.drawnEdgeEndpoints.get(edgeId) ?? null;
  }

  return { draw, pick, endpointsOf };
}
