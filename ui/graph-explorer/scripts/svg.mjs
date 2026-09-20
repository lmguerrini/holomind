/** A deterministic SVG rendering of the scene model, over the exact same shared projection math
 *  (`scene-projection.mjs`) the reference rasteriser and the two renderers use: the same screen
 *  positions, the same per-node emphasis-driven radius, the same camera preset for a 3D view. It exists
 *  so the bundle's own tracked stills are text -- readable, diffable, decodable by anything that reads
 *  bytes as text -- while the pixel-buffer rasteriser keeps doing the lit-pixel floor and the untracked
 *  `dist/` stills a human can actually look at. No external font, no script element, no path of any
 *  kind: only shapes, numbers and node labels. */

import { nodeRadiusPx, projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";

const BACKGROUND_COLOUR = "#08080c";
const NODE_FILL_COLOUR = "#ebebf5";
const EDGE_STROKE_COLOUR = "#6e788c";
const LABEL_COLOUR = "#a8b0c0";

function formatNumber(value) {
  return value.toFixed(2);
}

function escapeXmlText(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");
}

function radiusForNode(node, activeLensId) {
  const emphasis = activeLensId === undefined ? undefined : node.emphasisByLens[activeLensId];
  return nodeRadiusPx(emphasis);
}

/** Renders `scene` under `view` as a standalone SVG document (a `string`), drawing every edge as a
 *  `<line>`, every node as a `<circle>` with a `<text>` label, in the scene's own node and edge order --
 *  never resorted, so two renders of the same scene emit byte-identical markup. */
export function renderSVG(scene, view = {}, options = {}) {
  const { screenPositions, viewport } = projectSceneToScreen(scene, view);
  const { width, height } = viewport;

  const lines = [];
  for (const edge of scene.edges) {
    const from = screenPositions.get(edge.source);
    const to = screenPositions.get(edge.target);
    if (!from || !to) continue; // an endpoint fell outside this view: never drawn, exactly as the raster leaves it undrawn.
    lines.push(
      `    <line x1="${formatNumber(from[0])}" y1="${formatNumber(from[1])}" x2="${formatNumber(to[0])}" y2="${formatNumber(to[1])}" />`,
    );
  }

  const circles = [];
  const labels = [];
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const radius = radiusForNode(node, options.activeLensId);
    circles.push(`    <circle cx="${formatNumber(position[0])}" cy="${formatNumber(position[1])}" r="${formatNumber(radius)}" />`);
    labels.push(
      `    <text x="${formatNumber(position[0] + radius + 2)}" y="${formatNumber(position[1] + 3)}">${escapeXmlText(node.label)}</text>`,
    );
  }

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
    `  <rect x="0" y="0" width="${width}" height="${height}" fill="${BACKGROUND_COLOUR}" />`,
    `  <g stroke="${EDGE_STROKE_COLOUR}" stroke-width="1">`,
    ...lines,
    "  </g>",
    `  <g fill="${NODE_FILL_COLOUR}">`,
    ...circles,
    "  </g>",
    `  <g fill="${LABEL_COLOUR}" font-family="monospace" font-size="9">`,
    ...labels,
    "  </g>",
    "</svg>",
    "",
  ].join("\n");
}
