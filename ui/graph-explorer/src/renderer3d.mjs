/** The WebGL2 renderer: draws the same scene model, over the same node identities and the same
 *  projection math (`scene-projection.mjs`) as the Canvas2D renderer and the reference rasteriser, with
 *  an orthographic or a perspective camera drawn from `presentation.camera_presets`. The camera only
 *  ever changes the view a fixed scene is seen through -- it never re-derives the scene, and it never
 *  changes a relation's family, claim type or grounding mode (A-16). Screen positions are computed once
 *  on the CPU, by the shared projection math, and simply uploaded as clip-space geometry, so hit-testing
 *  (`pick`, `endpointsOf`) reads the exact same coordinates the GPU was asked to draw. */

import { nodeRadiusPx, projectSceneToScreen } from "./scene-projection.mjs";
import { pickNode } from "./hit-testing.mjs";

const VERTEX_SHADER_SOURCE = `#version 300 es
in vec2 a_clipPosition;
in float a_pointSize;
void main() {
  gl_Position = vec4(a_clipPosition, 0.0, 1.0);
  gl_PointSize = a_pointSize;
}`;

const FRAGMENT_SHADER_SOURCE = `#version 300 es
precision mediump float;
uniform vec4 u_colour;
out vec4 outColour;
void main() {
  outColour = u_colour;
}`;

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

function radiusForNode(node, activeLensId) {
  const emphasis = activeLensId === undefined ? undefined : node.emphasisByLens[activeLensId];
  return nodeRadiusPx(emphasis);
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
  const colourUniform = gl.getUniformLocation(program, "u_colour");

  let lastDraw = null;

  function uploadAndDraw(clipPositions, pointSizes, colour, mode) {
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

    gl.uniform4fv(colourUniform, colour);
    gl.drawArrays(mode, 0, clipPositions.length);

    gl.deleteBuffer(positionBuffer);
    gl.deleteBuffer(sizeBuffer);
    gl.bindVertexArray(null);
    gl.deleteVertexArray(vertexArray);
  }

  function draw(scene, view = {}, options = {}) {
    const mode3D = { ...view, mode: "3d", projection: view.projection ?? "perspective" };
    const { screenPositions, viewport } = projectSceneToScreen(scene, mode3D);
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    gl.viewport(0, 0, viewport.width, viewport.height);
    gl.clearColor(8 / 255, 8 / 255, 12 / 255, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(program);

    const drawnEdgeEndpoints = new Map();
    const edgeClipPositions = [];
    for (const edge of scene.edges) {
      const from = screenPositions.get(edge.source);
      const to = screenPositions.get(edge.target);
      if (!from || !to) continue;
      edgeClipPositions.push(toClipSpace(from, viewport), toClipSpace(to, viewport));
      drawnEdgeEndpoints.set(edge.id, [from, to]);
    }
    if (edgeClipPositions.length > 0) {
      uploadAndDraw(edgeClipPositions, edgeClipPositions.map(() => 1), [0.43, 0.47, 0.55, 1], gl.LINES);
    }

    const radiusById = new Map();
    const nodeClipPositions = [];
    const nodePointSizes = [];
    const drawnNodeIds = [];
    for (const node of scene.nodes) {
      const position = screenPositions.get(node.id);
      if (!position) continue;
      const radius = radiusForNode(node, options.activeLensId);
      radiusById.set(node.id, radius);
      nodeClipPositions.push(toClipSpace(position, viewport));
      nodePointSizes.push(radius * 2);
      drawnNodeIds.push(node.id);
    }
    if (nodeClipPositions.length > 0) {
      uploadAndDraw(nodeClipPositions, nodePointSizes, [0.92, 0.92, 0.96, 1], gl.POINTS);
    }

    lastDraw = { drawnNodeIds, screenPositions, radiusById, drawnEdgeEndpoints };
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
