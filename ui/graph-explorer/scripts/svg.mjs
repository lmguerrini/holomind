/** A deterministic SVG rendering of the scene model, over the exact same shared projection math
 *  (`scene-projection.mjs`) and the exact same mark table (`marks.mjs`) the reference rasteriser and the
 *  two renderers use: the same screen positions, the same per-node emphasis-driven radius, the same
 *  tinted mark and ring when a node is singled out, the same emphasised relation stroke, the same label
 *  rule and the same camera preset for a 3D view. It exists so the bundle's own tracked stills are text
 *  -- readable, diffable, decodable by anything that reads bytes as text -- while the pixel-buffer
 *  rasteriser keeps doing the lit-pixel floor and the untracked `dist/` stills a human can actually look
 *  at. No external font, no script element, no path of any kind: only shapes, numbers and node labels.
 *
 *  A mark whose hue is the group's own base hue carries no fill attribute of its own, and no ring or
 *  stroke override is written unless a frame actually carries one, so the markup stays as small as the
 *  frame is plain. */

import {
  BACKGROUND_HUE,
  EMPTY_EMPHASIS,
  LABEL_FONT_SIZE_PX,
  LABEL_FONT_STACK,
  LABEL_HUE,
  MARK_BASE_HUE,
  RELATION_STROKE_HUE,
  RELATION_STROKE_WIDTH_PX,
  labelAnchorFor,
  labelTextFor,
  markForNode,
  nodeIsEmphasised,
  relationIsEmphasised,
  strokeForRelation,
} from "graph-explorer/src/marks.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";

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

/** Whether a produced still is well-formed as XML of the shape this renderer emits: every element opened
 *  in order is closed in order (a self-closing tag closes itself), and no label's own markup ever reads
 *  as markup. Not a parser -- a check with no XML dependency at all, run by the tests. */
export function isWellFormedSvg(svg) {
  const tags = [...svg.matchAll(/<(\/?)([a-zA-Z][-a-zA-Z0-9]*)([^<>]*?)(\/?)>/g)];
  if (tags.length === 0) return false;
  const open = [];
  for (const [, closing, name, , selfClosing] of tags) {
    if (selfClosing) continue;
    if (closing) {
      if (open.pop() !== name) return false;
    } else {
      open.push(name);
    }
  }
  return open.length === 0;
}

/** Renders `scene` under `view` as a standalone SVG document (a `string`), drawing every edge as a
 *  `<line>`, every node as a `<circle>` with a `<text>` label, in the scene's own node and edge order --
 *  never resorted, so two renders of the same scene emit byte-identical markup. `options.emphasis`
 *  singles out the marks that carry feedback: an emphasised node draws its own kind's tint and a ring,
 *  an emphasised relation the emphasised stroke. */
export function renderSVG(scene, view = {}, options = {}) {
  const { screenPositions, viewport } = projectSceneToScreen(scene, view);
  const { width, height } = viewport;
  const emphasis = options.emphasis ?? EMPTY_EMPHASIS;

  const lines = [];
  for (const edge of scene.edges) {
    const from = screenPositions.get(edge.source);
    const to = screenPositions.get(edge.target);
    if (!from || !to) continue; // an endpoint fell outside this view: never drawn, exactly as the raster leaves it undrawn.
    const stroke = strokeForRelation(edge, { emphasised: relationIsEmphasised(emphasis, edge.id) });
    const override =
      stroke.hue === RELATION_STROKE_HUE && stroke.width === RELATION_STROKE_WIDTH_PX
        ? ""
        : ` stroke="${stroke.hue}" stroke-width="${stroke.width}"`;
    lines.push(
      `    <line x1="${formatNumber(from[0])}" y1="${formatNumber(from[1])}" x2="${formatNumber(to[0])}" y2="${formatNumber(to[1])}"${override} />`,
    );
  }

  const circles = [];
  const labels = [];
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const mark = markForNode(node, {
      activeLensId: options.activeLensId,
      selected: emphasis.selectedId === node.id,
      emphasised: nodeIsEmphasised(emphasis, node.id),
    });
    const fill = mark.hue === MARK_BASE_HUE ? "" : ` fill="${mark.hue}"`;
    circles.push(
      `    <circle cx="${formatNumber(position[0])}" cy="${formatNumber(position[1])}" r="${formatNumber(mark.radius)}"${fill} />`,
    );
    if (mark.ring) {
      circles.push(
        `    <circle cx="${formatNumber(position[0])}" cy="${formatNumber(position[1])}" r="${formatNumber(mark.radius + mark.ring.width / 2)}" fill="none" stroke="${mark.ring.hue}" stroke-width="${mark.ring.width}" />`,
      );
    }
    const text = labelTextFor(node);
    if (text.length === 0) continue; // a node the scene carries with no label gets no label; none is derived.
    const [x, y] = labelAnchorFor(mark, position);
    labels.push(`    <text x="${formatNumber(x)}" y="${formatNumber(y)}">${escapeXmlText(text)}</text>`);
  }

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
    `  <rect x="0" y="0" width="${width}" height="${height}" fill="${BACKGROUND_HUE}" />`,
    `  <g stroke="${RELATION_STROKE_HUE}" stroke-width="${RELATION_STROKE_WIDTH_PX}">`,
    ...lines,
    "  </g>",
    `  <g fill="${MARK_BASE_HUE}">`,
    ...circles,
    "  </g>",
    `  <g fill="${LABEL_HUE}" font-family="${escapeXmlText(LABEL_FONT_STACK)}" font-size="${LABEL_FONT_SIZE_PX}">`,
    ...labels,
    "  </g>",
    "</svg>",
    "",
  ].join("\n");
}
