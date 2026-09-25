/** A deterministic SVG rendering of the scene model, over the exact same shared projection math
 *  (`scene-projection.mjs`) and the exact same mark table (`marks.mjs`) the reference rasteriser and the
 *  two renderers use: the same screen positions, the same per-node emphasis-driven radius, the same
 *  tinted mark and ring when a node is singled out, the same emphasised relation stroke, the same label
 *  rule and the same camera preset for a 3D view. It exists so the bundle's own tracked stills are text
 *  -- readable, diffable, decodable by anything that reads bytes as text -- while the pixel-buffer
 *  rasteriser keeps doing the lit-pixel floor and the untracked `dist/` stills a human can actually look
 *  at. No external font and no script element: only shapes, numbers, labels and the legend that keys
 *  them. A label's leader is the one `<path>` in the document -- everything else is a `<rect>`, a
 *  `<circle>`, a `<line>` or a `<text>` -- so a still's `<line>` elements are its relations and nothing
 *  else, and the parity suite can say so without parsing.
 *
 *  A mark whose hue is the group's own base hue carries no fill attribute of its own, and no ring or
 *  stroke override is written unless a frame actually carries one, so the markup stays as small as the
 *  frame is plain. A relation always carries a stroke override, because a relation always carries its own
 *  family's hue. */

import {
  BACKGROUND_HUE,
  EMPTY_EMPHASIS,
  LABEL_FONT_SIZE_PX,
  LABEL_FONT_STACK,
  LABEL_HUE,
  LABEL_LEADER_HUE,
  LABEL_LEADER_WIDTH_PX,
  LABEL_PLATE_HUE,
  LABEL_PLATE_PADDING_X_PX,
  LABEL_PLATE_PADDING_Y_PX,
  MARK_BASE_HUE,
  RELATION_STROKE_HUE,
  RELATION_STROKE_WIDTH_PX,
  hueForKind,
  hueForRelationFamily,
  innerMarkForKind,
  legendMembersOf,
  markForNode,
  measureLabelTextWidthPx,
  nodeIsEmphasised,
  relationIsEmphasised,
  strokeForRelation,
} from "graph-explorer/src/marks.mjs";
import { planPresentation } from "graph-explorer/src/labels.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import { fitProjectedToViewport } from "graph-explorer/src/viewport-fit.mjs";

/** The opening tag of the still's legend group, which is always the last group in the document. Exported
 *  so a caller that has to tell the legend's own text from the scene's labels -- the parity suite does --
 *  can split the document at the one marker rather than at a hand-copied string. */
export const LEGEND_GROUP_OPEN = '<g class="graph-explorer-legend"';

function formatNumber(value) {
  return value.toFixed(2);
}

/** The run of a label's own glyphs, pinned to the plate drawn for it.
 *
 *  A still has no font engine: its plates are sized from the mark table's advance-ratio approximation
 *  (`measureLabelTextWidthPx`), and an approximation is never a ceiling. A run of `W` or `M` in a common
 *  system stack advances further per character than the widest class that table carries, so a `<text>`
 *  left to paint at its own font's advance puts ink on the dark field the plate exists to cover -- the one
 *  thing the plate is for. `textLength` with `lengthAdjust="spacingAndGlyphs"` is the standard's own
 *  answer: the run's whole advance, spacing and glyph outlines together, is exactly the plate's inner
 *  width, so no glyph leaves the plate whatever font stack the reading device resolves, and no font
 *  measurement is guessed at anywhere. The inner width is read off the run's own plate and baseline
 *  rather than recomputed from the padding constant, so it holds at any device-pixel ratio -- the
 *  baseline sits one padding inside the plate on the left and the plate ends one padding past the run's
 *  own measured width. A plate with no inner width to hold carries no attribute at all: there is no run
 *  to constrain, and a zero-length one would be a lie about the text. */
function labelRunAttributes(run) {
  const innerWidth = run.plate.width - 2 * (run.x - run.plate.x);
  if (!(innerWidth > 0)) return "";
  return ` textLength="${formatNumber(innerWidth)}" lengthAdjust="spacingAndGlyphs"`;
}

/** The run of a legend key's own glyphs, pinned the way a scene label's run is pinned and for the same
 *  reason: the still has no font engine, so its widths are the mark table's advance-ratio approximation,
 *  and a key left to paint at its own font's advance can put ink past the plate the legend stands on. The
 *  constraint is the key's own measured width, which is the inner width of the plate drawn for the block,
 *  and a key with nothing to measure carries no attribute at all. */
function legendRunAttributes(text) {
  const width = measureLabelTextWidthPx(text, LABEL_FONT_SIZE_PX);
  if (!(width > 0)) return "";
  return ` textLength="${formatNumber(width)}" lengthAdjust="spacingAndGlyphs"`;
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
  const { screenPositions: projectedPositions, viewport } = projectSceneToScreen(scene, view);
  // The same 3D framing the two browser renderers apply: the still a reader checks the browser against is
  // framed exactly as the browser frames it. A 2D still is already fitted by the projection itself.
  const screenPositions =
    (view.mode ?? "2d") === "3d" ? fitProjectedToViewport(projectedPositions, viewport) : projectedPositions;
  const { width, height } = viewport;
  const emphasis = options.emphasis ?? EMPTY_EMPHASIS;

  const lines = [];
  for (const edge of scene.edges) {
    const from = screenPositions.get(edge.source);
    const to = screenPositions.get(edge.target);
    if (!from || !to) continue; // an endpoint fell outside this view: never drawn, exactly as the raster leaves it undrawn.
    // The family channel, as in both browser views: each relation carries its own family's hue, so the
    // still shows the same families the browser does.
    const stroke = strokeForRelation(edge, { emphasised: relationIsEmphasised(emphasis, edge.id), familyHue: true });
    const override =
      stroke.hue === RELATION_STROKE_HUE && stroke.width === RELATION_STROKE_WIDTH_PX
        ? ""
        : ` stroke="${stroke.hue}" stroke-width="${stroke.width}"`;
    lines.push(
      `    <line x1="${formatNumber(from[0])}" y1="${formatNumber(from[1])}" x2="${formatNumber(to[0])}" y2="${formatNumber(to[1])}"${override} />`,
    );
  }

  const circles = [];
  const innerMarks = [];
  const radiusById = new Map();
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const mark = markForNode(node, {
      activeLensId: options.activeLensId,
      selected: emphasis.selectedId === node.id,
      emphasised: nodeIsEmphasised(emphasis, node.id),
    });
    radiusById.set(node.id, mark.radius);
    const fill = mark.hue === MARK_BASE_HUE ? "" : ` fill="${mark.hue}"`;
    circles.push(
      `    <circle cx="${formatNumber(position[0])}" cy="${formatNumber(position[1])}" r="${formatNumber(mark.radius)}"${fill} />`,
    );
    if (mark.ring) {
      circles.push(
        `    <circle cx="${formatNumber(position[0])}" cy="${formatNumber(position[1])}" r="${formatNumber(mark.radius + mark.ring.width / 2)}" fill="none" stroke="${mark.ring.hue}" stroke-width="${mark.ring.width}" />`,
      );
    }
    // The second kind channel: the mark table's own polygons for this node's kind, in the field's own
    // colour, from the very vertex list the two browser renderers are handed. Written into a list of its
    // own, emitted after every disc for the same reason the Canvas2D renderer paints them in a pass of
    // their own -- a hole a later disc could paint over is not the same hole the other renderers draw. A
    // `<polygon>`, so a still's `<circle>` elements stay exactly what they were: one per node, plus one
    // per ring, and nothing a check counts has changed.
    for (const polygon of mark.inner?.polygons ?? []) {
      const points = polygon
        .map(([x, y]) => `${formatNumber(position[0] + x * mark.radius)},${formatNumber(position[1] + y * mark.radius)}`)
        .join(" ");
      innerMarks.push(`    <polygon points="${points}" fill="${mark.inner.hue}" />`);
    }
  }

  // The one placement pass, as in both browser views: every label on its own plate, elided if the frame
  // made it, with a leader when it had to be pushed away from its mark, and the document's own clusters as
  // labelled enclosures. A leader is a `<path>`, never a `<line>`: a still's `<line>` elements are its
  // relations and nothing else, which is a fact a check can count on.
  const presentation = planPresentation(scene, { screenPositions, radiusById, viewport });
  const enclosures = [];
  const leaders = [];
  const plates = [];
  const labels = [];
  for (const enclosure of presentation.enclosures ?? []) {
    enclosures.push(
      `    <rect x="${formatNumber(enclosure.box.x)}" y="${formatNumber(enclosure.box.y)}" width="${formatNumber(enclosure.box.width)}" height="${formatNumber(enclosure.box.height)}" fill="none" stroke="${enclosure.hue}" stroke-width="${formatNumber(enclosure.widthPx)}" />`,
    );
  }
  // Three passes, in three lists, so the layering is a fact about the document rather than about the order
  // the placement pass happened to return: every leader is written first, then every plate, then every
  // glyph. The Canvas2D renderer paints in exactly these three passes for exactly this reason -- a plate
  // can never be drawn over by another label's leader, and no glyph ever sits under a plate but its own.
  const allRuns = [...presentation.labelRuns, ...presentation.clusterRuns];
  for (const run of allRuns) {
    // A label seated in its own mark's first ring carries no leader (`leaderFor` returns `null`), and the
    // Canvas2D renderer writes nothing for it either -- the two renderings have to agree on which labels
    // have a line back to their mark, so the null is skipped here rather than dereferenced.
    if (run.leader) {
      leaders.push(
        `    <path d="M ${formatNumber(run.leader.from[0])} ${formatNumber(run.leader.from[1])} L ${formatNumber(run.leader.to[0])} ${formatNumber(run.leader.to[1])}" />`,
      );
    }
    plates.push(
      `    <rect x="${formatNumber(run.plate.x)}" y="${formatNumber(run.plate.y)}" width="${formatNumber(run.plate.width)}" height="${formatNumber(run.plate.height)}" fill="${LABEL_PLATE_HUE}" />`,
    );
    labels.push(
      `    <text x="${formatNumber(run.x)}" y="${formatNumber(run.y)}"${labelRunAttributes(run)}>${escapeXmlText(run.text)}</text>`,
    );
  }

  // The legend block: its rows are laid out as data first, and a plate is drawn under all of them, so the
  // keys are read against the explorer's own surface rather than against whatever the scene happened to
  // draw where the legend stands. Without it a relation stroke or an enclosure outline crosses the family
  // rows -- the still is the same size as the frame it keys, so the scene's ink and the legend occupy the
  // same rectangle -- and a reader of the still reads family names through relation lines. The block is
  // laid out as rows, rather than emitted as it is walked, because the plate's own width is the widest
  // row's: the swatch column plus the label plates' own padding on each side.
  const LEGEND_LEFT_PX = 8;
  const LEGEND_SWATCH_PX = 9;
  const LEGEND_TEXT_LEFT_PX = LEGEND_LEFT_PX + 14;
  const LEGEND_TITLE_ROW_PX = 18;
  const LEGEND_ROW_PX = 14;
  const LEGEND_GROUP_GAP_PX = 6;

  const { kinds, families } = legendMembersOf(scene);
  const rows = [];
  let legendY = LABEL_PLATE_PADDING_Y_PX;
  for (const [title, members, hueFor, innerFor] of [
    ["node kinds", kinds, hueForKind, innerMarkForKind],
    ["relation families", families, hueForRelationFamily, null],
  ]) {
    if (members.length === 0) continue;
    // A title carries no fill of its own: the group it is written into carries the label hue, which is the
    // hue a title and every key that inherits it are read in.
    rows.push({ title: true, text: title, hue: null, inner: null, top: null, baseline: legendY + 12 });
    legendY += LEGEND_TITLE_ROW_PX;
    for (const member of members) {
      rows.push({
        title: false,
        text: member,
        hue: hueFor(member),
        inner: innerFor?.(member) ?? null,
        top: legendY,
        baseline: legendY + 9,
      });
      legendY += LEGEND_ROW_PX;
    }
    legendY += LEGEND_GROUP_GAP_PX;
  }
  const widestRunPx = rows.reduce(
    (widest, row) => Math.max(widest, measureLabelTextWidthPx(row.text, LABEL_FONT_SIZE_PX)),
    0,
  );
  // The plate covers the block's own rows with the padding a label plate gives its run on every side: the
  // top padding is where `legendY` started and the bottom padding is the trailing group gap, so the two
  // are the same figure by construction rather than by a second constant that could drift from it.
  const legendPlate = {
    x: LEGEND_LEFT_PX - LABEL_PLATE_PADDING_X_PX,
    y: 0,
    width: LEGEND_TEXT_LEFT_PX - LEGEND_LEFT_PX + widestRunPx + 2 * LABEL_PLATE_PADDING_X_PX,
    height: legendY - LEGEND_GROUP_GAP_PX + LABEL_PLATE_PADDING_Y_PX,
  };
  const legend = [];
  if (rows.length > 0) {
    legend.push(
      `    <rect x="${formatNumber(legendPlate.x)}" y="${formatNumber(legendPlate.y)}" width="${formatNumber(legendPlate.width)}" height="${formatNumber(legendPlate.height)}" fill="${LABEL_PLATE_HUE}" />`,
    );
  }
  for (const row of rows) {
    if (row.title) {
      legend.push(
        `    <text x="${formatNumber(LEGEND_LEFT_PX)}" y="${formatNumber(row.baseline)}"${legendRunAttributes(row.text)}>${escapeXmlText(row.text)}</text>`,
      );
      continue;
    }
    // The swatch carries both kind channels, as the marks do: the hue it has always carried, and the
    // member's own inner mark scaled into the same 9×9 square -- the swatch's half-size standing where a
    // mark's radius stands, so the legend's miniature is the mark's own glyph and not a second drawing of
    // it. A relation family carries no kind channel, so the family swatches are left as they were.
    legend.push(
      `    <rect x="${formatNumber(LEGEND_LEFT_PX)}" y="${formatNumber(row.top)}" width="${LEGEND_SWATCH_PX}" height="${LEGEND_SWATCH_PX}" fill="${row.hue}" stroke="${row.hue}" />`,
    );
    for (const polygon of row.inner?.polygons ?? []) {
      const points = polygon
        .map(
          ([x, y]) =>
            `${formatNumber(LEGEND_LEFT_PX + LEGEND_SWATCH_PX / 2 + x * (LEGEND_SWATCH_PX / 2))},${formatNumber(row.top + LEGEND_SWATCH_PX / 2 + y * (LEGEND_SWATCH_PX / 2))}`,
        )
        .join(" ");
      legend.push(`    <polygon points="${points}" fill="${row.inner.hue}" />`);
    }
    legend.push(
      `    <text x="${formatNumber(LEGEND_TEXT_LEFT_PX)}" y="${formatNumber(row.baseline)}"${legendRunAttributes(row.text)} fill="${row.hue}">${escapeXmlText(row.text)}</text>`,
    );
  }

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
    `  <rect x="0" y="0" width="${width}" height="${height}" fill="${BACKGROUND_HUE}" />`,
    '  <g fill="none">',
    ...enclosures,
    "  </g>",
    `  <g stroke="${RELATION_STROKE_HUE}" stroke-width="${RELATION_STROKE_WIDTH_PX}">`,
    ...lines,
    "  </g>",
    `  <g fill="${MARK_BASE_HUE}">`,
    ...circles,
    "  </g>",
    ...(innerMarks.length === 0 ? [] : ["  <g>", ...innerMarks, "  </g>"]),
    `  <g fill="none" stroke="${LABEL_LEADER_HUE}" stroke-width="${LABEL_LEADER_WIDTH_PX}">`,
    ...leaders,
    "  </g>",
    `  <g fill="${LABEL_HUE}" font-family="${escapeXmlText(LABEL_FONT_STACK)}" font-size="${LABEL_FONT_SIZE_PX}">`,
    ...plates,
    ...labels,
    "  </g>",
    ...(legend.length === 0 ? [] : [`  ${LEGEND_GROUP_OPEN} font-family="${escapeXmlText(LABEL_FONT_STACK)}" font-size="${LABEL_FONT_SIZE_PX}" fill="${LABEL_HUE}">`, ...legend, "  </g>"]),
    "</svg>",
    "",
  ].join("\n");
}
