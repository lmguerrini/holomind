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

const BACKGROUND = Object.freeze([8, 8, 12, 255]);
const NODE_FILL = Object.freeze([235, 235, 245, 255]);
const EDGE_STROKE = Object.freeze([110, 120, 140, 255]);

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

/** A deterministic Bresenham line between two screen points, drawn one pixel wide -- enough for the
 *  reference rasteriser's own lit-pixel and endpoint checks; visual line style is a renderer's own
 *  concern, not this reference's. */
function drawLine(pixels, width, height, from, to, colour) {
  let x0 = Math.round(from[0]);
  let y0 = Math.round(from[1]);
  const x1 = Math.round(to[0]);
  const y1 = Math.round(to[1]);
  const dx = Math.abs(x1 - x0);
  const dy = -Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1;
  const sy = y0 < y1 ? 1 : -1;
  let error = dx + dy;
  for (;;) {
    setPixel(pixels, width, height, x0, y0, colour);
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
