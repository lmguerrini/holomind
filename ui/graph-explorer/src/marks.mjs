/** The one mark table every renderer of the scene model draws from: the Canvas2D renderer, the WebGL2
 *  renderer, the pure-JS reference rasteriser and the deterministic SVG still all ask this module what a
 *  node's own disc looks like and what a relation's own stroke looks like, so "the four draw the same
 *  thing" is a fact about the code rather than a promise about it. Nothing here reads an epistemic field:
 *  a mark is a shape, a radius, a tint and an optional ring, decided from the node's own kind, its own
 *  lens emphasis and whether the caller has marked it as carrying emphasis -- never from why an
 *  assertion earned the claim it did (A-09).
 *
 *  Radius is the rule the two browser renderers already shared (`radiusForNode`: a fixed base plus the
 *  node's own emphasis under the active lens), moved here once so the four cannot drift apart. The hues
 *  are subtle tints on the same light mark the stills have always drawn -- the dark field (`#08080c`) and
 *  the light mark stay exactly as they were, so this is a tinting rule, never a palette redesign. */

import { GRAPH_NODE_KINDS } from "./vocabularies.mjs";
import { nodeRadiusPx } from "./scene-projection.mjs";

/** The dark field every renderer paints behind the scene. */
export const BACKGROUND_HUE = "#08080c";

/** The light mark, untinted: what a node draws in when nothing has singled it out. */
export const MARK_BASE_HUE = "#ebebf5";

/** One subtle tint per member of the closed node-kind vocabulary -- exactly one entry per kind, no more,
 *  no less, so a kind the vocabulary names can never fall through to a neighbour's colour. The third
 *  answer, `UNKNOWN`, is a member like any other and carries the untinted light mark, which is also the
 *  fallback `hueForKind` resolves an unrecognised kind to: a node outside the vocabulary is drawn as the
 *  vocabulary's own "not recorded" mark, never as some other kind's tint. */
export const MARK_HUE_BY_KIND = Object.freeze({
  concept: "#e4e9f7",
  symbol: "#eae2f7",
  primitive: "#dfeef4",
  operator: "#e7ecfa",
  topology: "#dff0e9",
  lens: "#f3e4f6",
  ratio: "#e9f1e0",
  state: "#f6eadb",
  domain: "#e1edf1",
  work: "#f7e7e2",
  author: "#f2e5ee",
  tradition: "#efe9de",
  edition: "#ecebe1",
  figure: "#e4e8f6",
  diagram: "#e0eff3",
  UNKNOWN: "#ebebf5",
});

/** The ring a mark carries when it is selected or otherwise emphasised, and its width in pixels. A ring
 *  is drawn outside the disc, so it never changes which node the hit test resolves a point to. */
export const RING_WIDTH_PX = 2;
export const RING_HUE = "#f5f7ff";

/** Relation strokes: one plain stroke, and one emphasised stroke. Width and hue are deliberately uniform
 *  across relation families -- a family drawn in a colour of its own would make "the same relation reads
 *  the same however it is seen" (A-16) false, so emphasis is the only thing that changes a stroke. */
export const RELATION_STROKE_WIDTH_PX = 1;
export const RELATION_STROKE_HUE = "#6e788c";
export const RELATION_EMPHASIS_WIDTH_PX = 2;
export const RELATION_EMPHASIS_HUE = "#c8d2e8";

/** Label presentation: one fixed size, one fixed gap from the mark's own radius, one fixed maximum width
 *  past which a label is cut with an ellipsis. These are presentation rules only -- they size and cut
 *  what a scene already carries and never derive a label of their own. */
export const LABEL_HUE = "#a8b0c0";
export const LABEL_FONT_SIZE_PX = 9;
export const LABEL_FONT_STACK = 'system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
export const LABEL_MAX_WIDTH_PX = 384;
export const LABEL_GAP_PX = 2;
export const LABEL_BASELINE_OFFSET_PX = 3;
export const LABEL_ELLIPSIS = "…";

/** An approximation of a label's own rendered width at the fixed label size, in pixels: enough to apply
 *  one fixed maximum width deterministically without a font engine, on every renderer alike. */
const LABEL_CHAR_WIDTH_RATIO = 0.6;

/** An emphasis object naming what a draw should single out. Every renderer reads it through the two
 *  predicates below, so the four agree on what "emphasised" means without each re-deciding it. */
export const EMPTY_EMPHASIS = Object.freeze({
  selectedId: null,
  selectedRelationId: null,
  pathNodeIds: Object.freeze([]),
  pathRelationIds: Object.freeze([]),
  expansionNodeIds: Object.freeze([]),
});

/** A hue from this table as the three unit-interval channels a GPU buffer takes, and as the four-channel
 *  bytes the reference rasteriser's own pixel buffer takes -- one conversion, so no renderer carries a
 *  private copy of "what this colour is". */
export function hueToUnitRgb(hue) {
  const value = Number.parseInt(hue.slice(1), 16);
  return [((value >> 16) & 0xff) / 255, ((value >> 8) & 0xff) / 255, (value & 0xff) / 255];
}

export function hueToRgba(hue) {
  const value = Number.parseInt(hue.slice(1), 16);
  return [(value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff, 255];
}

/** The emphasis a controller's own state implies: what is selected, what the last replay walked, what the
 *  last expansion step opened. One reading, here, so `mount` and any check of the feedback a mount draws
 *  agree on what the same state means -- an absent replay or expansion contributes nothing. */
export function emphasisFromState(state) {
  const { selectedId = null, selectedRelationId = null, lastReplay = null, lastExpansion = null } = state ?? {};
  return {
    selectedId: selectedRelationId === null ? selectedId : null,
    selectedRelationId,
    pathNodeIds: [...(lastReplay?.nodeIds ?? [])],
    pathRelationIds: [...(lastReplay?.relationIds ?? [])],
    expansionNodeIds: [...(lastExpansion?.nodeIds ?? [])],
  };
}

/** Whether this node is singled out by the emphasis: the selected node, a node on the replayed path, or
 *  a node an expansion step opened. */
export function nodeIsEmphasised(emphasis, nodeId) {
  const path = emphasis?.pathNodeIds ?? EMPTY_EMPHASIS.pathNodeIds;
  const expansion = emphasis?.expansionNodeIds ?? EMPTY_EMPHASIS.expansionNodeIds;
  return path.includes(nodeId) || expansion.includes(nodeId);
}

/** Whether this relation is singled out by the emphasis: the selected relation, or a relation on the
 *  replayed path. */
export function relationIsEmphasised(emphasis, relationId) {
  if ((emphasis?.selectedRelationId ?? null) === relationId) return true;
  return (emphasis?.pathRelationIds ?? EMPTY_EMPHASIS.pathRelationIds).includes(relationId);
}

/** The tint this kind draws in, or the vocabulary's own `UNKNOWN` tint when the kind is not a member of
 *  the closed vocabulary at all. */
export function hueForKind(kind) {
  return MARK_HUE_BY_KIND[kind] ?? MARK_HUE_BY_KIND.UNKNOWN;
}

/** Whether `table` carries exactly one entry per member of the closed node-kind vocabulary: an unmapped
 *  kind and an extra key both make this false, so the table can be re-checked against the vocabulary it
 *  mirrors rather than trusted by eye. */
export function coversNodeKindVocabulary(table) {
  const keys = Object.keys(table ?? {}).sort();
  const vocabulary = [...GRAPH_NODE_KINDS].sort();
  return keys.length === vocabulary.length && keys.every((key, index) => key === vocabulary[index]);
}

/** The mark a node draws: a disc whose radius is the shared base-plus-lens-emphasis rule, tinted with its
 *  own kind's hue, and ringed only when `selected` or `emphasised`. Nothing here moves the node: the
 *  position a renderer draws at comes only from the scene. */
export function markForNode(node, options = {}) {
  const { activeLensId = undefined, selected = false, emphasised = false } = options;
  const lensEmphasis =
    activeLensId === undefined || activeLensId === null ? undefined : node.emphasisByLens?.[activeLensId];
  const ringed = selected === true || emphasised === true;
  return {
    shape: "disc",
    radius: nodeRadiusPx(lensEmphasis),
    hue: hueForKind(node.kind),
    ring: ringed ? { width: RING_WIDTH_PX, hue: RING_HUE } : null,
  };
}

/** The stroke a relation draws: the one plain stroke, or the emphasised one. `relation` is accepted so a
 *  caller passes what it has, but neither width nor hue is keyed on it -- see the constants above. */
export function strokeForRelation(relation, options = {}) {
  const emphasised = options.emphasised === true;
  return emphasised
    ? { width: RELATION_EMPHASIS_WIDTH_PX, hue: RELATION_EMPHASIS_HUE }
    : { width: RELATION_STROKE_WIDTH_PX, hue: RELATION_STROKE_HUE };
}

/** The label text for a node: its own recorded label, cut with an ellipsis once the fixed maximum width
 *  is passed. A node the scene does not carry has no label here, and none is derived. */
export function labelTextFor(node) {
  const label = typeof node?.label === "string" ? node.label : "";
  const maxChars = Math.max(1, Math.floor(LABEL_MAX_WIDTH_PX / (LABEL_FONT_SIZE_PX * LABEL_CHAR_WIDTH_RATIO)));
  if (label.length <= maxChars) return label;
  return `${label.slice(0, maxChars - 1)}${LABEL_ELLIPSIS}`;
}

/** Where a node's label is drawn: the projected position offset by the mark's own radius. `pixelRatio`
 *  is the ratio of the display the label is being drawn on, defaulting to 1 (the ratio the reference
 *  rasteriser and the SVG always draw at, their pixel grid being their own layout): the gap and the
 *  baseline offset are CSS pixels, so a renderer drawing into a ratio-scaled backing store scales them
 *  with everything else it drew. */
export function labelAnchorFor(mark, position, pixelRatio = 1) {
  return [position[0] + (mark.radius + LABEL_GAP_PX) * pixelRatio, position[1] + LABEL_BASELINE_OFFSET_PX * pixelRatio];
}

/** The device pixel ratio a view's own backing store was scaled by, as a positive number: `1` when the
 *  view says nothing, which is every view the reference rasteriser and the SVG are handed (their pixel
 *  grid is their layout) and a host that never scaled its backing store at all. Every constant this
 *  table gives is CSS pixels; the two browser renderers multiply this ratio into those constants
 *  wherever they scaled the backing store, so a mark keeps its physical size relative to the layout
 *  whatever display it is drawn on. */
export function pixelRatioOf(view) {
  const ratio = view?.pixelRatio;
  return typeof ratio === "number" && Number.isFinite(ratio) && ratio > 0 ? ratio : 1;
}
