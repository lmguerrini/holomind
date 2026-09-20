/** A pure-JS software reference rasteriser over the scene model: no canvas, no GPU, no browser API --
 *  just the same projection math the renderers use (`scene-projection.mjs`), folded into an RGBA pixel
 *  buffer by hand. It exists so the acceptance suite can run entirely under Node, with no network and no
 *  browser, and still exercise a real render: the lit-pixel floor (A-10), drawn-equals-picked (A-07) and
 *  endpoint coincidence (A-08) are all checked against this buffer, and the bundle's own untracked,
 *  human-viewable PNG stills are this buffer's own bytes (the tracked stills beside the golden snapshot
 *  are an SVG rendering of the identical scene instead, so every tracked byte stays text). Reduced motion
 *  changes nothing here, because nothing here ever animates: a single static frame is the only frame this
 *  rasteriser has ever known how to produce. */

import { nodeRadiusPx, projectSceneToScreen } from "./scene-projection.mjs";
import { pickNode } from "./hit-testing.mjs";

export const LIT_PIXEL_FLOOR = 400;

export const BACKGROUND = Object.freeze([8, 8, 12, 255]);
const NODE_FILL = Object.freeze([235, 235, 245, 255]);
const EDGE_STROKE = Object.freeze([110, 120, 140, 255]);

/** The pixel colour at one screen coordinate of a render `result` (rounded to the nearest pixel),
 *  or `null` when the coordinate falls outside the rendered viewport -- the same buffer the acceptance
 *  suite's own lit-pixel and endpoint checks already read, exposed so a check can compare what was
 *  actually drawn, not merely the coordinates a draw call was handed. */
export function pixelColourAt(result, x, y) {
  const ix = Math.round(x);
  const iy = Math.round(y);
  if (ix < 0 || iy < 0 || ix >= result.viewport.width || iy >= result.viewport.height) return null;
  const offset = (iy * result.viewport.width + ix) * 4;
  return [result.pixels[offset], result.pixels[offset + 1], result.pixels[offset + 2], result.pixels[offset + 3]];
}

function sameColour(a, b) {
  return a !== null && a[0] === b[0] && a[1] === b[1] && a[2] === b[2];
}

function setPixel(pixels, width, height, x, y, colour) {
  const ix = Math.round(x);
  const iy = Math.round(y);
  if (ix < 0 || iy < 0 || ix >= width || iy >= height) return;
  const offset = (iy * width + ix) * 4;
  pixels[offset] = colour[0];
  pixels[offset + 1] = colour[1];
  pixels[offset + 2] = colour[2];
  pixels[offset + 3] = colour[3];
}

function fillCircle(pixels, width, height, center, radius, colour) {
  const [cx, cy] = center;
  const minX = Math.max(0, Math.floor(cx - radius));
  const maxX = Math.min(width - 1, Math.ceil(cx + radius));
  const minY = Math.max(0, Math.floor(cy - radius));
  const maxY = Math.min(height - 1, Math.ceil(cy + radius));
  const radiusSquared = radius * radius;
  for (let y = minY; y <= maxY; y += 1) {
    for (let x = minX; x <= maxX; x += 1) {
      const dx = x + 0.5 - cx;
      const dy = y + 0.5 - cy;
      if (dx * dx + dy * dy <= radiusSquared) setPixel(pixels, width, height, x, y, colour);
    }
  }
}

/** Every integer pixel coordinate a Bresenham line between two screen points visits, in draw order --
 *  the exact same sequence `drawLine` below paints, exposed so a check can name a point actually on the
 *  drawn path (its own midpoint, say) rather than recomputing a geometric approximation of one. */
export function bresenhamPoints(from, to) {
  let x0 = Math.round(from[0]);
  let y0 = Math.round(from[1]);
  const x1 = Math.round(to[0]);
  const y1 = Math.round(to[1]);
  const dx = Math.abs(x1 - x0);
  const dy = -Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1;
  const sy = y0 < y1 ? 1 : -1;
  let error = dx + dy;
  const points = [];
  for (;;) {
    points.push([x0, y0]);
    if (x0 === x1 && y0 === y1) break;
    const doubled = 2 * error;
    if (doubled >= dy) {
      error += dy;
      x0 += sx;
    }
    if (doubled <= dx) {
      error += dx;
      y0 += sy;
    }
  }
  return points;
}

/** A deterministic Bresenham line between two screen points, drawn one pixel wide -- enough for the
 *  reference rasteriser's own lit-pixel and endpoint checks; visual line style is a renderer's own
 *  concern, not this reference's. */
function drawLine(pixels, width, height, from, to, colour) {
  for (const [x, y] of bresenhamPoints(from, to)) setPixel(pixels, width, height, x, y, colour);
}

/** The colour this edge's own path actually carries in a render `result`, read from the middle half of
 *  its own Bresenham path (skipping past whatever a node's own circle painted over either end of it) so
 *  a node's legitimate overlap of a short edge's endpoint is never mistaken for the edge's own drawn
 *  colour; `null` when the edge was never drawn in this view at all. Falls back to the path's exact
 *  midpoint on the rare edge entirely covered by its own endpoints' node circles. */
export function drawnEdgeSample(result, edgeId) {
  const endpoints = result.endpointsOf(edgeId);
  if (!endpoints) return null;
  const points = bresenhamPoints(endpoints[0], endpoints[1]);
  const start = Math.floor(points.length * 0.25);
  const end = Math.min(points.length - 1, Math.ceil(points.length * 0.75));
  for (let i = start; i <= end; i += 1) {
    const [x, y] = points[i];
    const colour = pixelColourAt(result, x, y);
    if (colour !== null && !sameColour(colour, BACKGROUND) && !sameColour(colour, NODE_FILL)) return colour;
  }
  const [mx, my] = points[Math.floor(points.length / 2)];
  return pixelColourAt(result, mx, my);
}

/** Whether this edge's own path actually painted anything at all in a render `result` -- background
 *  colour along the whole sampled path means nothing was drawn there, whatever the recorded endpoints
 *  themselves say. */
export function isEdgeDrawn(result, edgeId) {
  const sample = drawnEdgeSample(result, edgeId);
  return sample !== null && !sameColour(sample, BACKGROUND);
}

function radiusForNode(node, activeLensId) {
  const emphasis = activeLensId === undefined ? undefined : node.emphasisByLens[activeLensId];
  return nodeRadiusPx(emphasis);
}

/** Renders `scene` under `view` into a fresh RGBA buffer, returning the buffer alongside every screen
 *  position actually drawn and the two query functions (`pick`, `endpointsOf`) the acceptance suite
 *  calls against that same, single render. `options.activeLensId` selects which lens's emphasis scales
 *  node radii; `options.reducedMotion` is accepted and ignored, because this rasteriser never animates
 *  in the first place. */
export function render(scene, view = {}, options = {}) {
  const { screenPositions, viewport } = projectSceneToScreen(scene, view);
  const { width, height } = viewport;
  const pixels = new Uint8ClampedArray(width * height * 4);
  for (let i = 0; i < width * height; i += 1) {
    pixels[i * 4] = BACKGROUND[0];
    pixels[i * 4 + 1] = BACKGROUND[1];
    pixels[i * 4 + 2] = BACKGROUND[2];
    pixels[i * 4 + 3] = BACKGROUND[3];
  }

  const drawnEdgeEndpoints = new Map();
  for (const edge of scene.edges) {
    const from = screenPositions.get(edge.source);
    const to = screenPositions.get(edge.target);
    if (!from || !to) continue; // an endpoint fell outside this view (e.g. behind a perspective camera): never drawn.
    drawLine(pixels, width, height, from, to, EDGE_STROKE);
    drawnEdgeEndpoints.set(edge.id, [from, to]);
  }

  const nodeRadiusById = new Map();
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const radius = radiusForNode(node, options.activeLensId);
    nodeRadiusById.set(node.id, radius);
    fillCircle(pixels, width, height, position, radius, NODE_FILL);
  }

  let litPixelCount = 0;
  for (let i = 0; i < width * height; i += 1) {
    const offset = i * 4;
    if (
      pixels[offset] !== BACKGROUND[0] ||
      pixels[offset + 1] !== BACKGROUND[1] ||
      pixels[offset + 2] !== BACKGROUND[2]
    ) {
      litPixelCount += 1;
    }
  }

  function pick(x, y) {
    return pickNode(
      scene.nodes.map((node) => node.id),
      screenPositions,
      nodeRadiusById,
      x,
      y,
    );
  }

  function endpointsOf(edgeId) {
    return drawnEdgeEndpoints.get(edgeId) ?? null;
  }

  return {
    viewport,
    pixels,
    screenPositions,
    nodeRadiusById,
    litPixelCount,
    pick,
    endpointsOf,
  };
}
