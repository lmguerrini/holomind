/** The one mark table every renderer of the scene model draws from: the Canvas2D renderer, the WebGL2
 *  renderer, the pure-JS reference rasteriser and the deterministic SVG still all ask this module what a
 *  node's own disc looks like and what a relation's own stroke looks like, so "the four draw the same
 *  thing" is a fact about the code rather than a promise about it. Nothing here reads an epistemic field:
 *  a mark is a shape, a radius, a tint, an optional ring and an inner mark, decided from the node's own
 *  kind, its own lens emphasis and whether the caller has marked it as carrying emphasis -- never from
 *  why an assertion earned the claim it did (A-09).
 *
 *  Radius is the rule the two browser renderers already shared (`radiusForNode`: a fixed base plus the
 *  node's own emphasis under the active lens), moved here once so the four cannot drift apart. The hues
 *  are subtle tints on the same light mark the stills have always drawn -- the dark field (`#08080c`) and
 *  the light mark stay exactly as they were, so this is a tinting rule, never a palette redesign. */

import { GRAPH_NODE_KINDS, GRAPH_RELATION_FAMILIES } from "./vocabularies.mjs";
import { nodeRadiusPx } from "./scene-projection.mjs";

/** The dark field every renderer paints behind the scene. */
export const BACKGROUND_HUE = "#08080c";

/** The light mark, untinted: what a node draws in when nothing has singled it out. */
export const MARK_BASE_HUE = "#ebebf5";

/** One tint per member of the closed node-kind vocabulary -- exactly one entry per kind, no more, no less,
 *  so a kind the vocabulary names can never fall through to a neighbour's colour. The third answer,
 *  `UNKNOWN`, is a member like any other and carries the untinted light mark, which is also the fallback
 *  `hueForKind` resolves an unrecognised kind to: a node outside the vocabulary is drawn as the
 *  vocabulary's own "not recorded" mark, never as some other kind's tint.
 *
 *  This is the kind channel, and it is a *separation* rule rather than a set of tints: a reader has to be
 *  able to tell two kinds apart at a glance, so every pair of these hues differs by at least 31/255 on its
 *  largest channel. The tints this table carried before were near-white variations on one another -- the
 *  closest pair (`concept` and `figure`) was a single step apart on one channel, which is not a channel a
 *  reader can read at all. The closest pairs now are `concept`/`domain` at 31/255, `tradition`/`figure` at
 *  32/255 and `figure`/`diagram` at 33/255. Two properties are held alongside the separation: every hue is
 *  still a light mark on the dark field (every channel 150 or over, every hue at least 9.4:1 against the
 *  field), and every hue is still far enough from `LABEL_HUE` that a label read over a mark is the plate's
 *  problem and not a contrast accident (under 3:1 in every case, which is what the plate exists to fix). */
export const MARK_HUE_BY_KIND = Object.freeze({
  concept: "#bcfcbd",
  symbol: "#f3b0d2",
  primitive: "#f9c0fd",
  operator: "#9ffbfb",
  topology: "#ccbbfc",
  lens: "#e7fcbc",
  ratio: "#db98f9",
  state: "#fe9cf5",
  domain: "#9df9d6",
  work: "#fed9c7",
  author: "#a3cefc",
  tradition: "#d9fe98",
  edition: "#c2feec",
  figure: "#f9f697",
  diagram: "#fcd5a3",
  UNKNOWN: "#ebebf5",
});

/** The ring a mark carries when it is selected or otherwise emphasised, and its width in pixels. A ring
 *  is drawn outside the disc, so it never changes which node the hit test resolves a point to. */
export const RING_WIDTH_PX = 2;
export const RING_HUE = "#f5f7ff";

/** The mark's *second* kind channel: an inner mark punched through the disc, in the field's own colour,
 *  one per member of the closed node-kind vocabulary.
 *
 *  Why a second channel at all: the kind channel above is a hue, and a hue is one channel a reader may
 *  not have -- a reader who cannot separate `#f9f697` from `#d9fe98` had, until this table, nothing else
 *  to go on, and every kind drew the identical disc (`shape: "disc"`, one radius rule). The inner mark is
 *  that missing channel: a shape read from `INNER_MARK_BY_KIND`, drawn by every renderer of the scene from
 *  the one vertex list this table gives it, so "the two views draw the same mark" stays a fact about the
 *  code.
 *
 *  Why punched rather than painted: the field's own colour is the only ink that means the same thing in
 *  every renderer at every depth. A painted inner mark would have to be a *fourth* hue, and the 3D view
 *  draws its marks through a depth alpha (`renderer3d.mjs`), so a painted glyph would sit at a different
 *  alpha from the disc it sits on and read as a highlight at one depth and as nothing at another. A punch
 *  in the field's own colour reads as a hole through to the background at every depth, and every renderer
 *  can draw it with the geometry it already has.
 *
 *  Why these sixteen: a glyph is a shape, and the sixteen shapes are pairwise different -- a dot, a
 *  square, a diamond, four triangles, a bar each way, a cross, an X, a double bar each way, a chevron
 *  each way and a corner -- so every *pair* of kinds differs in shape, never in hue, and
 *  `MARK_INNER_BY_KIND` is the whole assignment. Every glyph is one or two *convex* polygons (a cross is
 *  two rectangles, a chevron two rotated ones), which is what lets the WebGL2 renderer fan-triangulate
 *  the very same vertices it is handed here.
 *
 *  Why not two sizes of eight shapes: measured. At the radius the document actually draws (`nodeRadiusPx`
 *  gives a base of six pixels, a disc twelve pixels across), a glyph that reaches half as far again as
 *  another does not survive rasterisation -- a small square, a small diamond and a small triangle all
 *  cover the same four pixels, so three kinds would have shared one channel. Sixteen shapes of one size,
 *  each reaching `INNER_MARK_REACH` of the radius, is what the pixels allow; `test/inner-mark.test.mjs`
 *  is the measurement, and it is the reason the sizes are not a knob here.
 *
 *  The vertices are in units of the mark's own radius, with `+y` down -- the screen axes every renderer
 *  already draws in -- and the reference rasteriser, the Canvas2D renderer, the SVG still and the WebGL2
 *  renderer all scale them by that radius, so a glyph grows with the mark the lens emphasis grew rather
 *  than staying a fixed size inside a larger disc. A node outside the vocabulary draws the `UNKNOWN`
 *  glyph, exactly as it draws the `UNKNOWN` tint: never some other kind's shape. */
export const INNER_MARK_HUE = BACKGROUND_HUE;

/** How far every glyph is drawn out to, in units of the disc's radius: the same reach for all sixteen, so
 *  no kind's inner mark runs nearer the rim than another's and none of them eats the disc. A rectangle or
 *  a rotated bar carries its own corners a little further than this -- see `INNER_MARK_CAP`. */
export const INNER_MARK_REACH = 0.5;

/** The furthest any vertex of any glyph sits from the disc's centre, in units of the disc's radius, and so
 *  the share of the disc a glyph can never reach into: a mark's outer third is always its own kind's tint,
 *  which is what keeps a punched mark a disc with a mark inside it rather than a ring. The furthest of the
 *  sixteen is the corner glyph, at 0.660; the bound is what `test/inner-mark.test.mjs` holds every vertex
 *  of every glyph to, and it is a measurement of the table below rather than a rule the table obeys by
 *  luck. */
export const INNER_MARK_CAP = 0.66;

function regularPolygon(sides, circumradius, rotationTurns = 0) {
  const vertices = [];
  for (let index = 0; index < sides; index += 1) {
    const angle = (rotationTurns + index / sides) * 2 * Math.PI;
    vertices.push([circumradius * Math.cos(angle), circumradius * Math.sin(angle)]);
  }
  return vertices;
}

function rectangle(halfWidth, halfHeight, offsetX = 0, offsetY = 0, rotationTurns = 0) {
  const cos = Math.cos(rotationTurns * 2 * Math.PI);
  const sin = Math.sin(rotationTurns * 2 * Math.PI);
  return [
    [-halfWidth, -halfHeight],
    [halfWidth, -halfHeight],
    [halfWidth, halfHeight],
    [-halfWidth, halfHeight],
  ].map(([x, y]) => [offsetX + x * cos - y * sin, offsetY + x * sin + y * cos]);
}

/** The sixteen glyphs, in units of the mark's own radius, every one of them reaching `INNER_MARK_REACH`
 *  and every one of them a different set of pixels at the radius the document draws at. */
const INNER_MARK_GLYPH_VERTICES = Object.freeze({
  dot: [regularPolygon(6, INNER_MARK_REACH * 0.95, 0.25)],
  square: [regularPolygon(4, INNER_MARK_REACH * 0.92, 0.125)],
  diamond: [regularPolygon(4, INNER_MARK_REACH * 0.92, 0)],
  "triangle-up": [regularPolygon(3, INNER_MARK_REACH, -0.25)],
  "triangle-down": [regularPolygon(3, INNER_MARK_REACH, 0.25)],
  "triangle-right": [regularPolygon(3, INNER_MARK_REACH, 0)],
  "triangle-left": [regularPolygon(3, INNER_MARK_REACH, 0.5)],
  "bar-h": [rectangle(INNER_MARK_REACH, INNER_MARK_REACH * 0.25)],
  "bar-v": [rectangle(INNER_MARK_REACH * 0.25, INNER_MARK_REACH)],
  cross: [
    rectangle(INNER_MARK_REACH, INNER_MARK_REACH * 0.25),
    rectangle(INNER_MARK_REACH * 0.25, INNER_MARK_REACH),
  ],
  ex: [
    rectangle(INNER_MARK_REACH * 0.74, INNER_MARK_REACH * 0.21, 0, 0, 0.125),
    rectangle(INNER_MARK_REACH * 0.74, INNER_MARK_REACH * 0.21, 0, 0, -0.125),
  ],
  "double-bar-h": [
    rectangle(INNER_MARK_REACH, INNER_MARK_REACH * 0.21, 0, -INNER_MARK_REACH * 0.46),
    rectangle(INNER_MARK_REACH, INNER_MARK_REACH * 0.21, 0, INNER_MARK_REACH * 0.46),
  ],
  "double-bar-v": [
    rectangle(INNER_MARK_REACH * 0.21, INNER_MARK_REACH, -INNER_MARK_REACH * 0.46, 0),
    rectangle(INNER_MARK_REACH * 0.21, INNER_MARK_REACH, INNER_MARK_REACH * 0.46, 0),
  ],
  "chevron-up": [
    rectangle(INNER_MARK_REACH * 0.62, INNER_MARK_REACH * 0.22, -INNER_MARK_REACH * 0.31, INNER_MARK_REACH * 0.34, -0.0972),
    rectangle(INNER_MARK_REACH * 0.62, INNER_MARK_REACH * 0.22, INNER_MARK_REACH * 0.31, INNER_MARK_REACH * 0.34, 0.0972),
  ],
  "chevron-down": [
    rectangle(INNER_MARK_REACH * 0.62, INNER_MARK_REACH * 0.22, -INNER_MARK_REACH * 0.31, -INNER_MARK_REACH * 0.34, 0.0972),
    rectangle(INNER_MARK_REACH * 0.62, INNER_MARK_REACH * 0.22, INNER_MARK_REACH * 0.31, -INNER_MARK_REACH * 0.34, -0.0972),
  ],
  corner: [
    rectangle(INNER_MARK_REACH * 0.86, INNER_MARK_REACH * 0.22, 0, -INNER_MARK_REACH * 0.78),
    rectangle(INNER_MARK_REACH * 0.22, INNER_MARK_REACH * 0.86, -INNER_MARK_REACH * 0.78, 0),
  ],
});

/** Every glyph, as a list of convex polygons in units of the mark's own radius, frozen to the point of
 *  its vertices: one vertex table, so the four renderers cannot be handed different geometry for the
 *  same kind. */
export const INNER_MARK_GLYPHS = Object.freeze(
  Object.fromEntries(
    Object.entries(INNER_MARK_GLYPH_VERTICES).map(([name, polygons]) => [
      name,
      Object.freeze(polygons.map((polygon) => Object.freeze(polygon.map((point) => Object.freeze([...point]))))),
    ]),
  ),
);

/** One glyph per member of the closed node-kind vocabulary -- exactly one entry per kind, no more, no
 *  less, checked by `coversInnerMarkVocabulary` below and by `test/inner-mark.test.mjs`. Every pair of
 *  kinds differs in glyph name: the assignment uses each of the sixteen shapes exactly once, so two
 *  kinds can never share a non-hue channel. */
export const MARK_INNER_BY_KIND = Object.freeze({
  concept: "dot",
  symbol: "square",
  primitive: "diamond",
  operator: "triangle-up",
  topology: "triangle-down",
  lens: "triangle-right",
  ratio: "triangle-left",
  state: "bar-h",
  domain: "bar-v",
  work: "cross",
  author: "ex",
  tradition: "double-bar-h",
  edition: "double-bar-v",
  figure: "chevron-up",
  diagram: "chevron-down",
  UNKNOWN: "corner",
});

/** Relation strokes: one plain stroke, and one emphasised stroke, both one fixed width. */
export const RELATION_STROKE_WIDTH_PX = 1;
export const RELATION_STROKE_HUE = "#6e788c";
export const RELATION_EMPHASIS_WIDTH_PX = 2;
export const RELATION_EMPHASIS_HUE = "#c8d2e8";

/** One stroke hue per member of the closed relation-family vocabulary -- exactly one entry per family, no
 *  more, no less, so a family the vocabulary names can never fall through to a neighbour's colour. This is
 *  the family channel: the two interactive renderers draw each relation in its own family's hue, which is
 *  what makes a family recoverable by a reader (`hueForRelationFamily`). A hue from this table is read on
 *  each of three surfaces, and the sentence has to hold on all three: the dark field the strokes are drawn
 *  on (`#08080c`, minimum 4.50:1), the page surface (`#101016`, minimum 4.27:1) and the raised panel the
 *  legend's swatches sit on (`#16161d`, minimum 4.05:1) -- `UNKNOWN`, the least light of the twelve, is the
 *  minimum on every one of them, and each figure clears the 3:1 a non-text channel owes on the surface it
 *  was measured against. The closest pair of hues is 35/255 apart on the largest channel -- a distance the
 *  families of the golden
 *  document clear. That number is a measurement of the table below, not a claim about it: the twelve hues
 *  were re-spaced by at most 10/255 on any one channel from the twelve this table carried before, whose
 *  closest pair (`combines_with` and `opposes`, 16/255) and next two (`encodes`/`compresses` at 19/255,
 *  `mirrors`/`encodes` at 21/255) sat under the separation the channel needs to be readable at all.
 *
 *  The third answer, `UNKNOWN`, is a member like any other and carries the plain stroke's own hue, which is
 *  also the fallback `hueForRelationFamily` resolves an unrecognised family to: a relation outside the
 *  vocabulary is drawn as the vocabulary's own "not recorded" stroke, never as some other family's hue.
 *
 *  Why the family channel is opt-in rather than the default: `strokeForRelation`'s plain answer is what the
 *  reference rasteriser draws, and the reference rasteriser's drawn edge colour is pinned by a frozen
 *  acceptance check (`A-16`, in `src/acceptance.mjs`, which may not be touched) that requires every
 *  relation family inside one render to be drawn with the same colour. That check reads the rasteriser,
 *  never a browser, and the rasteriser is the only renderer that leaves `familyHue` unset: the shipped 2D
 *  and 3D views and the deterministic SVG still all ask for the family channel, so every reader-facing
 *  rendering shows distinct families while the pinned check keeps measuring the reference stroke it
 *  pins. */
export const RELATION_HUE_BY_FAMILY = Object.freeze({
  combines_with: "#c0858b",
  emanates_to: "#97c076",
  corresponds_to: "#66bf9f",
  opposes: "#e3787e",
  mirrors: "#8998d8",
  binds: "#bbab78",
  encodes: "#88bdcb",
  compresses: "#65c5c4",
  manifests_as: "#e09c5c",
  harmonizes_with: "#d58dbe",
  cites: "#b28ad5",
  UNKNOWN: "#6e788c",
});

/** The lens-pair channel: the three hues a *pair* of compared lenses is told apart by in the 2D view --
 *  the first-chosen lens alone, the second-chosen lens alone, and a node both of them record emphasis for.
 *  Like the kind and family channels this is a separation rule first: the closest pair of these hues is
 *  109/255 apart on the largest channel and the widest 184/255, and the least contrast any of them holds on
 *  any surface it is read against is 6.69:1 (the `both` hue on the raised panel the legend's swatch sits
 *  on), so a reader separating "A alone" from "both" is never separating two hues a display could blur.
 *
 *  The channel is 2D-only by design. The comparison a pair exists for is *of two lenses*, and the one
 *  projection that comparison can be made under is the 2D view's own top-down one; the 3D view keeps
 *  drawing the pair the way it always has -- both lenses' emphasis together, in the kind hues -- so the
 *  pair's page says which view carries the comparison rather than implying both do. */
export const LENS_PAIR_HUES = Object.freeze({ primary: "#ffb347", secondary: "#5ac8fa", both: "#c77dff" });

/** Which of the three lens-pair hues `node` draws in under `pair` (`{primaryLensId, secondaryLensId}`), or
 *  `null` when the pair names nothing this node records: a lens the document's own `emphasisByLens` carries
 *  no entry for is a lens that records no emphasis for this node, and a node no listed lens records
 *  emphasis for keeps its own kind hue -- the pair channel never replaces the kind channel for a node it
 *  does not classify. Nothing is summed or invented: an entry's presence is the whole question, and the
 *  entries are the document's own. */
export function lensPairClassFor(node, pair) {
  const primary = pair?.primaryLensId;
  const secondary = pair?.secondaryLensId;
  if (typeof primary !== "string" || typeof secondary !== "string") return null;
  const emphasis = node?.emphasisByLens ?? {};
  const inPrimary = typeof emphasis[primary] === "number";
  const inSecondary = typeof emphasis[secondary] === "number";
  if (inPrimary && inSecondary) return "both";
  if (inPrimary) return "primary";
  if (inSecondary) return "secondary";
  return null;
}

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

/** One advance per character class, as a fraction of the label's font size. Exported because the placement
 *  pass (`labels.mjs`) measures a label's width with the very same table: a plate sized from a second,
 *  private copy of these numbers would be a plate that fits everything except its own text.
 *
 *  A single ratio for every character (0.6, which this table replaced) is exact for the middle of the
 *  Latin range and wrong at both ends of it: a run of `W` is about 1.7x wider than the one ratio says, so
 *  the plate ended where the ink did not and the glyphs ran off it, while a run of `i` was measured wider
 *  than it draws. These classes are the same approximation the whole project shares -- no font engine, and
 *  none may be added -- but they are no longer wrong about *which* characters are wide. A character
 *  outside every class falls to `default`, which is the ratio the table carried before, so nothing became
 *  narrower than it used to be. */
export const LABEL_ADVANCE_RATIO_BY_CLASS = Object.freeze({
  fullwidth: 1.0,
  wide: 0.9,
  upper: 0.72,
  narrow: 0.34,
  default: 0.6,
});

/** The character classes, as code-point ranges and literal runs. Full-width forms are the CJK, Hangul and
 *  fullwidth blocks, where one character occupies a full em by construction. */
const LABEL_FULLWIDTH_RANGES = [
  [0x1100, 0x115f], [0x2e80, 0x303e], [0x3041, 0x33ff], [0x3400, 0x4dbf], [0x4e00, 0x9fff],
  [0xa000, 0xa4cf], [0xac00, 0xd7a3], [0xf900, 0xfaff], [0xfe30, 0xfe6f], [0xff00, 0xff60],
  [0xffe0, 0xffe6], [0x20000, 0x3fffd],
];
const LABEL_WIDE_CHARACTERS = "WM@%&";
const LABEL_NARROW_CHARACTERS = "iljI.,:;'|![](){}/\\\"`-ftr ";

/** Which class one character advances by. */
export function labelAdvanceClass(character) {
  const code = character.codePointAt(0);
  for (const [low, high] of LABEL_FULLWIDTH_RANGES) if (code >= low && code <= high) return "fullwidth";
  if (LABEL_WIDE_CHARACTERS.includes(character)) return "wide";
  if (LABEL_NARROW_CHARACTERS.includes(character)) return "narrow";
  if (character >= "A" && character <= "Z") return "upper";
  if (character >= "0" && character <= "9") return "default";
  return "default";
}

/** The plate every label is drawn on. An opaque plate of the explorer's own surface between the label's
 *  ink and whatever the label would otherwise have crossed: the ink is then read against the plate and
 *  never against a mark, which is what turns the label-over-a-mark case (`#a8b0c0` over a `#f9c0fd`
 *  disc: 1.45:1) into the 8.70:1 the plate's own two colours give. The plate is exactly the surface
 *  colour, so on the dark field it is invisible and over a mark it reads as a clean cut, never as a chip
 *  the page never asked for. The padding is how much of the plate stands around the glyphs, and the
 *  vertical padding is the one that matters: it is what keeps a descender inside the plate rather than
 *  over the mark below it. */
export const LABEL_PLATE_HUE = "#101016";
export const LABEL_PLATE_PADDING_X_PX = 3;
export const LABEL_PLATE_PADDING_Y_PX = 2;

/** The leader: the hairline drawn from a mark's own edge to a label the placement pass had to push away
 *  from it. It is drawn in the plain relation hue, one pixel wide, so it reads as an annotation rather
 *  than as a relation of its own. */
export const LABEL_LEADER_HUE = RELATION_STROKE_HUE;
export const LABEL_LEADER_WIDTH_PX = 1;

/** The enclosure drawn around the members of one of the document's own clusters, and the plate its own
 *  label sits on. The enclosure is an outline, never a fill: a fill would cover the marks it encloses,
 *  and the enclosure's whole job is to say which marks are inside it. */
export const CLUSTER_OUTLINE_HUE = "#5b7fb0";
export const CLUSTER_OUTLINE_WIDTH_PX = 1;
export const CLUSTER_PADDING_PX = 14;
export const CLUSTER_LABEL_GAP_PX = 3;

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

/** The inner mark this kind draws: the glyph's own name and the convex polygons every renderer fills with
 *  `INNER_MARK_HUE` at the mark's own radius, or the vocabulary's own `UNKNOWN` glyph when the kind is not
 *  a member of the closed vocabulary at all -- the same fallback rule `hueForKind` follows, so a kind
 *  outside the vocabulary draws the vocabulary's "not recorded" mark in both of its channels and never a
 *  neighbour's. */
export function innerMarkForKind(kind) {
  const name = MARK_INNER_BY_KIND[kind] ?? MARK_INNER_BY_KIND.UNKNOWN;
  return Object.freeze({ name, hue: INNER_MARK_HUE, polygons: INNER_MARK_GLYPHS[name] });
}

/** Whether `table` carries exactly one entry per member of the closed node-kind vocabulary *and* every
 *  entry names a glyph this module actually builds: an unmapped kind, an extra key and a typo'd glyph name
 *  all make this false, so the second kind channel can be re-checked against the vocabulary it mirrors
 *  rather than trusted by eye. */
export function coversInnerMarkVocabulary(table = MARK_INNER_BY_KIND) {
  if (!coversNodeKindVocabulary(table)) return false;
  return Object.values(table).every((name) => Object.hasOwn(INNER_MARK_GLYPHS, name));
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
 *  position a renderer draws at comes only from the scene.
 *
 *  `activeLensId` draws the node under one lens, which is what a single chosen lens means. `activeLensIds`
 *  draws it under several at once -- the combined reading two compared lenses get, where a node the lenses
 *  disagree about is drawn at the strongest emphasis either of them records for it. The combination is a
 *  reading of the document's own per-lens numbers and nothing else: no value is summed, averaged or
 *  invented, and a node no listed lens records an emphasis for stays at the shared base radius. Given both,
 *  the list wins and the single id is ignored, so a caller cannot half-apply two lens sets at once.
 *
 *  `lensPair` replaces the hue rather than the radius: the radius stays the combined reading the pair
 *  always drew at (the strongest emphasis either lens records), and the hue becomes one of the three
 *  lens-pair hues (`LENS_PAIR_HUES`, classified by `lensPairClassFor`) for exactly the nodes the pair
 *  classifies -- a node neither lens records emphasis for keeps its own kind hue, so the kind channel
 *  survives inside a pair comparison for every node the pair says nothing about. */
export function markForNode(node, options = {}) {
  const { activeLensId = undefined, activeLensIds = undefined, selected = false, emphasised = false, lensPair = undefined } = options;
  let lensEmphasis =
    activeLensId === undefined || activeLensId === null ? undefined : node.emphasisByLens?.[activeLensId];
  if (Array.isArray(activeLensIds) && activeLensIds.length > 0) {
    lensEmphasis = undefined;
    for (const lensId of activeLensIds) {
      const value = node.emphasisByLens?.[lensId];
      if (typeof value === "number" && (lensEmphasis === undefined || value > lensEmphasis)) lensEmphasis = value;
    }
  }
  const ringed = selected === true || emphasised === true;
  const pairClass = lensPair === undefined ? null : lensPairClassFor(node, lensPair);
  return {
    shape: "disc",
    radius: nodeRadiusPx(lensEmphasis),
    hue: pairClass === null ? hueForKind(node.kind) : LENS_PAIR_HUES[pairClass],
    ring: ringed ? { width: RING_WIDTH_PX, hue: RING_HUE } : null,
    // The kind's own inner mark, whatever the pair channel did to the hue: a pair comparison replaces the
    // hue of the nodes it classifies and never their kind, so the second kind channel keeps saying which
    // kind a node is inside a comparison exactly as it does outside one.
    inner: innerMarkForKind(node.kind),
  };
}

/** The hue this relation family draws in, or the vocabulary's own `UNKNOWN` hue when the family is not a
 *  member of the closed vocabulary at all. */
export function hueForRelationFamily(family) {
  return RELATION_HUE_BY_FAMILY[family] ?? RELATION_HUE_BY_FAMILY.UNKNOWN;
}

/** Whether `table` carries exactly one entry per member of the closed relation-family vocabulary: an
 *  unmapped family and an extra key both make this false, so the family channel can be re-checked against
 *  the vocabulary it mirrors rather than trusted by eye. */
export function coversRelationFamilyVocabulary(table) {
  const keys = Object.keys(table ?? {}).sort();
  const vocabulary = [...GRAPH_RELATION_FAMILIES].sort();
  return keys.length === vocabulary.length && keys.every((key, index) => key === vocabulary[index]);
}

/** The members of this table a legend for `scene` has to name: every node kind its own nodes carry and
 *  every relation family its own edges carry, each once, in the order the scene first carries it. Read from
 *  the scene rather than from the vocabulary, because a legend is a statement about the frame a reader is
 *  looking at -- a kind no node carries and a family no relation belongs to are not in the picture and so
 *  are not in its key. The two browser views' legend and the stills' legend are built from this one
 *  reading, so the two cannot name different members. */
export function legendMembersOf(scene) {
  const kinds = [];
  for (const node of scene?.nodes ?? []) {
    if (typeof node.kind === "string" && !kinds.includes(node.kind)) kinds.push(node.kind);
  }
  const families = [];
  for (const edge of scene?.edges ?? []) {
    if (typeof edge.family === "string" && !families.includes(edge.family)) families.push(edge.family);
  }
  return { kinds, families };
}

/** The stroke a relation draws: the one plain stroke, or the emphasised one -- and, when the caller asks
 *  for the family channel, the relation's own family's hue in place of the plain stroke's shared one. The
 *  emphasis always wins over the family: a relation singled out is drawn in the emphasis hue whatever
 *  family it belongs to, so emphasis stays one channel and family stays another, and neither is ever read
 *  as the other. Every reader-facing renderer -- the 2D view, the 3D view and the deterministic SVG still --
 *  asks for the family channel; a caller that leaves `familyHue` unset gets the shared plain stroke the
 *  mark table has always given, which is what the reference rasteriser draws and what the frozen `A-16`
 *  check measures there. */
export function strokeForRelation(relation, options = {}) {
  const emphasised = options.emphasised === true;
  if (emphasised) return { width: RELATION_EMPHASIS_WIDTH_PX, hue: RELATION_EMPHASIS_HUE };
  const hue = options.familyHue === true ? hueForRelationFamily(relation?.family) : RELATION_STROKE_HUE;
  return { width: RELATION_STROKE_WIDTH_PX, hue };
}

/** The width a label's own text occupies at `fontSizePx`, in the same pixels the renderer drawing it is
 *  working in: the one measurement the placement pass, the plate and the edge inset all share. It is an
 *  approximation (this project carries no font engine and must not acquire one), but it is the *same*
 *  approximation everywhere, and it advances character by character through `labelAdvanceClass` rather
 *  than by one ratio for the whole string, so a plate is never narrower than the text it was sized for --
 *  including a label whose own text is wide. */
export function measureLabelTextWidthPx(text, fontSizePx) {
  let width = 0;
  for (const character of text) {
    width += LABEL_ADVANCE_RATIO_BY_CLASS[labelAdvanceClass(character)];
  }
  return width * fontSizePx;
}

/** The label text for a node: its own recorded label, cut with an ellipsis once the fixed maximum width
 *  is passed. A node the scene does not carry has no label here, and none is derived.
 *
 *  The cut is taken on the measured width of the text that will actually be drawn -- the same measurement
 *  the plate is sized from -- rather than on a character count. A count cannot be right for both halves of
 *  the alphabet at once: the width of seventy-two `W`s and the width of seventy-two `i`s are not the same
 *  number, and a rule that cuts them at the same character is a rule that either runs wide text off its
 *  own maximum or ellipsises narrow text that would have fitted. One character is always kept, so a label
 *  cut this way still shows something of itself before the ellipsis. */
export function labelTextFor(node) {
  const label = typeof node?.label === "string" ? node.label : "";
  if (measureLabelTextWidthPx(label, LABEL_FONT_SIZE_PX) <= LABEL_MAX_WIDTH_PX) return label;
  let kept = label.length;
  while (kept > 1) {
    const candidate = `${label.slice(0, kept)}${LABEL_ELLIPSIS}`;
    if (measureLabelTextWidthPx(candidate, LABEL_FONT_SIZE_PX) <= LABEL_MAX_WIDTH_PX) break;
    kept -= 1;
  }
  return `${label.slice(0, kept)}${LABEL_ELLIPSIS}`;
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
