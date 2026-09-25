/** A pure-JS software reference rasteriser over the scene model: no canvas, no GPU, no browser API --
 *  just the same projection math the renderers use (`scene-projection.mjs`), the same mark table
 *  (`marks.mjs`) and the same hit-testing rule (`hit-testing.mjs`), folded into an RGBA pixel buffer by
 *  hand. It exists so the acceptance suite can run entirely under Node, with no network and no browser,
 *  and still exercise a real render: the lit-pixel floor (A-10), drawn-equals-picked (A-07) and endpoint
 *  coincidence (A-08) are all checked against this buffer, and the bundle's own untracked,
 *  human-viewable PNG stills are this buffer's own bytes (the tracked stills beside the golden snapshot
 *  are an SVG rendering of the identical scene instead, so every tracked byte stays text). Reduced motion
 *  changes nothing here, because nothing here ever animates: a single static frame is the only frame this
 *  rasteriser has ever known how to produce.
 *
 *  Every mark is drawn with both of its kind's channels: its own kind's tint, and the kind's inner mark
 *  punched through it in the field's own colour, from the one vertex table both browser renderers and the
 *  SVG still are handed (`INNER_MARK_GLYPHS`), so a check can read the second channel off this buffer.
 *
 *  Emphasis is rendered here for real -- an emphasised node draws its own kind's tint and a ring, an
 *  emphasised relation the emphasised stroke -- so a check can compare the pixels of an unemphasised
 *  frame against those of an emphasised one, which is how the Node suite sees interaction feedback at
 *  all. Labels are recorded as text runs rather than painted: this rasteriser has no font engine, and a
 *  painted approximation would put pixels on screen no renderer of this project would agree with. */

import {
  BACKGROUND_HUE,
  EMPTY_EMPHASIS,
  LABEL_HUE,
  hueToRgba,
  markForNode,
  nodeIsEmphasised,
  relationIsEmphasised,
  strokeForRelation,
} from "./marks.mjs";
import { planPresentation } from "./labels.mjs";
import { projectSceneToScreen } from "./scene-projection.mjs";
import { fitProjectedToViewport } from "./viewport-fit.mjs";
import { pickNode } from "./hit-testing.mjs";

export const LIT_PIXEL_FLOOR = 400;

export const BACKGROUND = Object.freeze(hueToRgba(BACKGROUND_HUE));
const LABEL_RGBA = Object.freeze(hueToRgba(LABEL_HUE));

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
  return a !== null && b !== null && a[0] === b[0] && a[1] === b[1] && a[2] === b[2];
}

function colourKey(colour) {
  return `${colour[0]},${colour[1]},${colour[2]}`;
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

/** A ring around a mark's own disc: the pixels whose distance from the centre falls in the annulus
 *  `[inner, inner + width]`. It is drawn outside the disc, so it never covers a mark's own fill and never
 *  changes what the hit test resolves a point to. */
function strokeRing(pixels, width, height, center, innerRadius, ringWidth, colour) {
  const [cx, cy] = center;
  const outer = innerRadius + ringWidth;
  const minX = Math.max(0, Math.floor(cx - outer));
  const maxX = Math.min(width - 1, Math.ceil(cx + outer));
  const minY = Math.max(0, Math.floor(cy - outer));
  const maxY = Math.min(height - 1, Math.ceil(cy + outer));
  const innerSquared = innerRadius * innerRadius;
  const outerSquared = outer * outer;
  for (let y = minY; y <= maxY; y += 1) {
    for (let x = minX; x <= maxX; x += 1) {
      const dx = x + 0.5 - cx;
      const dy = y + 0.5 - cy;
      const distanceSquared = dx * dx + dy * dy;
      if (distanceSquared < innerSquared || distanceSquared > outerSquared) continue;
      setPixel(pixels, width, height, x, y, colour);
    }
  }
}

/** One polygon of a mark's inner mark, filled in `colour` at `scale` pixels per unit vertex -- the
 *  reference rasteriser's half of the second kind channel (`INNER_MARK_GLYPHS`), drawn from the very
 *  vertex list the Canvas2D renderer, the SVG still and the WebGL2 renderer are handed. Coverage is an
 *  even-odd crossing count taken at each pixel's own centre, so a pixel is painted exactly when the
 *  polygon covers the pixel and not merely one of its corners -- the same all-or-nothing rule the discs
 *  above are filled by. */
/** Whether a closed polygon in screen coordinates covers one point, by an even-odd crossing count -- the
 *  one coverage rule this rasteriser fills a mark's inner mark by, exported so a check can ask which
 *  pixels a kind's own glyph covers without re-implementing the rule it is checking. */
export function polygonContainsPoint(polygon, pointX, pointY) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i, i += 1) {
    const [xi, yi] = polygon[i];
    const [xj, yj] = polygon[j];
    if (yi > pointY !== yj > pointY && pointX < xi + ((pointY - yi) / (yj - yi)) * (xj - xi)) inside = !inside;
  }
  return inside;
}

function fillPolygon(pixels, width, height, center, scale, polygon, colour) {
  const points = polygon.map(([x, y]) => [center[0] + x * scale, center[1] + y * scale]);
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const [x, y] of points) {
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
  }
  const firstX = Math.max(0, Math.floor(minX));
  const lastX = Math.min(width - 1, Math.ceil(maxX));
  const firstY = Math.max(0, Math.floor(minY));
  const lastY = Math.min(height - 1, Math.ceil(maxY));
  for (let y = firstY; y <= lastY; y += 1) {
    const scanY = y + 0.5;
    for (let x = firstX; x <= lastX; x += 1) {
      const scanX = x + 0.5;
      if (polygonContainsPoint(points, scanX, scanY)) setPixel(pixels, width, height, x, y, colour);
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

/** A deterministic Bresenham line between two screen points. A plain stroke is one pixel wide, exactly
 *  as this rasteriser has always drawn one; an emphasised stroke draws the same path once per width unit,
 *  each copy offset one pixel further along the line's own normal, so a wider stroke stays deterministic
 *  and still comes out of the same Bresenham sequence. */
function drawLine(pixels, width, height, from, to, colour, strokeWidth = 1) {
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const length = Math.hypot(dx, dy);
  const normalX = length === 0 ? 1 : -dy / length;
  const normalY = length === 0 ? 0 : dx / length;
  for (let offset = 0; offset < Math.max(1, Math.round(strokeWidth)); offset += 1) {
    const shift = offset - (Math.max(1, Math.round(strokeWidth)) - 1) / 2;
    const shiftedFrom = [from[0] + normalX * shift, from[1] + normalY * shift];
    const shiftedTo = [to[0] + normalX * shift, to[1] + normalY * shift];
    for (const [x, y] of bresenhamPoints(shiftedFrom, shiftedTo)) setPixel(pixels, width, height, x, y, colour);
  }
}

/** The colour this edge's own path actually carries in a render `result`, read from the middle half of
 *  its own Bresenham path (skipping past whatever a node's own mark painted over either end of it, and
 *  past every mark colour this very render drew) so a node's legitimate overlap of a short edge's
 *  endpoint is never mistaken for the edge's own drawn colour; `null` when the edge was never drawn in
 *  this view at all. Falls back to the path's exact midpoint on the rare edge entirely covered by its own
 *  endpoints' node marks. */
export function drawnEdgeSample(result, edgeId) {
  const endpoints = result.endpointsOf(edgeId);
  if (!endpoints) return null;
  const points = bresenhamPoints(endpoints[0], endpoints[1]);
  const start = Math.floor(points.length * 0.25);
  const end = Math.min(points.length - 1, Math.ceil(points.length * 0.75));
  for (let i = start; i <= end; i += 1) {
    const [x, y] = points[i];
    const colour = pixelColourAt(result, x, y);
    if (colour === null) continue;
    if (sameColour(colour, BACKGROUND)) continue;
    if (result.markColourKeys?.has(colourKey(colour))) continue;
    return colour;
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

/** Renders `scene` under `view` into a fresh RGBA buffer, returning the buffer alongside every screen
 *  position actually drawn and the two query functions (`pick`, `endpointsOf`) the acceptance suite
 *  calls against that same, single render. `options.activeLensId` selects which lens's emphasis scales
 *  node radii, `options.emphasis` selects which marks are singled out (and so draw their own kind's tint
 *  and a ring); `options.reducedMotion` is accepted and ignored, because this rasteriser never animates
 *  in the first place. */
export function render(scene, view = {}, options = {}) {
  const { screenPositions: projectedPositions, viewport } = projectSceneToScreen(scene, view);
  // The same framing the two browser renderers apply to a 3D projection: a uniform scale and a centring
  // translation over the document's own camera preset, so the reference rasterisation and the browser views
  // are framed alike. A 2D view is already fitted by the projection itself and is left as it came back, and
  // an empty projection is left exactly as it came back too.
  const screenPositions =
    (view.mode ?? "2d") === "3d" ? fitProjectedToViewport(projectedPositions, viewport) : projectedPositions;
  const { width, height } = viewport;
  const emphasis = options.emphasis ?? EMPTY_EMPHASIS;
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
    const stroke = strokeForRelation(edge, { emphasised: relationIsEmphasised(emphasis, edge.id) });
    drawLine(pixels, width, height, from, to, hueToRgba(stroke.hue), stroke.width);
    drawnEdgeEndpoints.set(edge.id, [from, to]);
  }

  const nodeRadiusById = new Map();
  const markColourKeys = new Set();
  const drawnMarks = [];
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const mark = markForNode(node, {
      activeLensId: options.activeLensId,
      selected: emphasis.selectedId === node.id,
      emphasised: nodeIsEmphasised(emphasis, node.id),
    });
    nodeRadiusById.set(node.id, mark.radius);
    drawnMarks.push({ node, position, mark });
  }
  for (const { mark, position } of drawnMarks) {
    if (!mark.ring) continue;
    const ring = hueToRgba(mark.ring.hue);
    markColourKeys.add(colourKey(ring));
    strokeRing(pixels, width, height, position, mark.radius, mark.ring.width, ring);
  }
  for (const { mark, position } of drawnMarks) {
    const fill = hueToRgba(mark.hue);
    markColourKeys.add(colourKey(fill));
    fillCircle(pixels, width, height, position, mark.radius, fill);
  }
  // The second kind channel, in its own pass after every disc for the same reason the discs have one after
  // every ring: a mark's inner mark is a fact about that mark, and it must never be painted over by a
  // neighbour's disc. It is drawn in the field's own colour, so it reads as a hole through to the
  // background and never as a third tint the mark table does not carry.
  for (const { mark, position } of drawnMarks) {
    if (!mark.inner) continue;
    const inner = hueToRgba(mark.inner.hue);
    for (const polygon of mark.inner.polygons) {
      fillPolygon(pixels, width, height, position, mark.radius, polygon, inner);
    }
  }

  // The labels this render draws, recorded but not painted: the same one placement pass the browser views
  // and the SVG still go through, so the runs here are the runs a reader sees, at the positions, on the
  // plates and with the leaders that pass decided. Nothing is painted for them -- this rasteriser has no
  // font engine -- and nothing is painted for the clusters either: an enclosure outline painted here would
  // put pixels on the edge samples the frozen relation-identity check reads (A-16), which is a fact about
  // the reference rasterisation rather than about the enclosure. The SVG still, which is the rendering a
  // reader looks at, draws both.
  const presentation = planPresentation(scene, { screenPositions, radiusById: nodeRadiusById, viewport });
  const textRuns = presentation.labelRuns.map((run) => ({ nodeId: run.nodeId, text: run.text, x: run.x, y: run.y, hue: LABEL_HUE }));
  for (const run of presentation.clusterRuns) {
    textRuns.push({ clusterId: run.clusterId, text: run.text, x: run.x, y: run.y, hue: LABEL_HUE });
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
    emphasis,
    markColourKeys,
    textRuns,
    presentation,
    pick,
    endpointsOf,
  };
}
