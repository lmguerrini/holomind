/** The Canvas2D renderer: draws the same scene model the WebGL2 renderer and the reference rasteriser
 *  draw, through the same projection math (`scene-projection.mjs`) and the same hit-testing rule
 *  (`hit-testing.mjs`). It only ever runs where a real `CanvasRenderingContext2D` exists -- a browser, or
 *  a host that hands it one -- and refuses, rather than silently doing nothing, when it does not. */

import { nodeRadiusPx, projectSceneToScreen } from "./scene-projection.mjs";
import { pickNode } from "./hit-testing.mjs";

const BACKGROUND_STYLE = "#08080c";
const NODE_FILL_STYLE = "#ebebf5";
const EDGE_STROKE_STYLE = "#6e788c";

function radiusForNode(node, activeLensId) {
  const emphasis = activeLensId === undefined ? undefined : node.emphasisByLens[activeLensId];
  return nodeRadiusPx(emphasis);
}

/** Wraps one `<canvas>` element (or any host object exposing the same `getContext("2d")` surface) as a
 *  renderer of the scene model. `draw` is idempotent and reduced-motion-safe: called twice with the same
 *  scene and view it paints the same frame both times, since it never carries state between calls beyond
 *  what `draw` itself just computed. */
export function createRenderer2D(canvas) {
  if (!canvas || typeof canvas.getContext !== "function") {
    throw new Error("createRenderer2D requires a canvas-like host with getContext('2d')");
  }
  const context = canvas.getContext("2d");
  if (!context) throw new Error("createRenderer2D could not obtain a 2D rendering context from the given canvas");

  let lastDraw = null;

  function draw(scene, view = {}, options = {}) {
    const { screenPositions, viewport } = projectSceneToScreen(scene, { ...view, mode: "2d" });
    canvas.width = viewport.width;
    canvas.height = viewport.height;

    context.fillStyle = BACKGROUND_STYLE;
    context.fillRect(0, 0, viewport.width, viewport.height);

    const drawnEdgeEndpoints = new Map();
    context.strokeStyle = EDGE_STROKE_STYLE;
    for (const edge of scene.edges) {
      const from = screenPositions.get(edge.source);
      const to = screenPositions.get(edge.target);
      if (!from || !to) continue;
      context.beginPath();
      context.moveTo(from[0], from[1]);
      context.lineTo(to[0], to[1]);
      context.stroke();
      drawnEdgeEndpoints.set(edge.id, [from, to]);
    }

    const radiusById = new Map();
    context.fillStyle = NODE_FILL_STYLE;
    for (const node of scene.nodes) {
      const position = screenPositions.get(node.id);
      if (!position) continue;
      const radius = radiusForNode(node, options.activeLensId);
      radiusById.set(node.id, radius);
      context.beginPath();
      context.arc(position[0], position[1], radius, 0, 2 * Math.PI);
      context.fill();
    }

    lastDraw = { scene, screenPositions, radiusById, drawnEdgeEndpoints };
  }

  function pick(x, y) {
    if (!lastDraw) return null;
    return pickNode(
      lastDraw.scene.nodes.map((node) => node.id),
      lastDraw.screenPositions,
      lastDraw.radiusById,
      x,
      y,
    );
  }

  function endpointsOf(edgeId) {
    if (!lastDraw) return null;
    return lastDraw.drawnEdgeEndpoints.get(edgeId) ?? null;
  }

  return { draw, pick, endpointsOf };
}
