import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { mount } from "graph-explorer/src/mount.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** How the page's height is divided between the views and the panels, read from the stylesheet that
 *  divides it. Four rules have stood here before this one, and each failed in its own way. The first sized
 *  every panel row to its own content, which is what let a panel that became non-empty take its height
 *  *from the views*: the first selection opened a drawer and both frames shrank by what the drawer said,
 *  both projections re-fitted and every drawn mark moved. The second answered that with a definite budget
 *  for the deck, which no panel could re-cut -- but a budget is a *reservation*, and at 1400x1400 it held
 *  574.55px for panels that carried 309.71px, so 264.8px of the page stood empty under the views. The third
 *  cut the views' row to the 3D frame's own shape and sized the deck's row by its content, which removed
 *  the reservation but made the root's height intrinsic: at 1400x1400 the root was 809px of 1400 and
 *  582.89px of the viewport stood empty below it, while at 1280x800 the deck's ceiling was 205.2px against
 *  294px of panels, so the legend began 57.31px below the deck's visible bottom. The fourth sized the
 *  deck's row as a share of the page held between two pixel bounds, which made the frames' boxes
 *  independent of any panel -- but a share is a proportion, not a ceiling on content, so at *both* shipped
 *  geometries the deck's row came out shorter than the deck's own panels (419px of content in a 313.59px
 *  row at 1280x800, and 391px in a 380px row at 1400x1400) and the expansion controls stood below the fold
 *  at 1280x800, their top 8.89px below the deck's own bottom edge.
 *
 *  The rule in force now makes the root's height *the page* -- the viewport less the user-agent's own body
 *  margins -- so no band of the viewport can stand empty below the explorer, and divides that box into two
 *  rows of which the first is `minmax(0, 1fr)` and the second is the deck's own measured content
 *  (`--graph-explorer-deck-row`): a content measurement clamped to the room the root has left once the
 *  views' row has a floor, so the whole deck is visible on arrival and a host too short for both rows gives
 *  way to the deck's own scroll rather than overrunning the page. `max-content` is the term a browser uses
 *  before `mount` has written the measurement.
 *
 *  The measurement is taken *once per root box*, and that is what keeps the second half of the promise: a
 *  selection opens the drawer (438.59px of definition list) and shrinks the expansion-controls panel by
 *  17.39px in the same breath, so a row re-read on every draw would move both rows and both frames. The
 *  figure is taken with no selection showing, re-taken only when the root box the text was laid out in
 *  changes, and every derived term is derived from the row rather than from a panel -- so a selection moves
 *  neither row and so neither frame. The leftover height goes to the views' row, which the 3D frame and the
 *  2D frame share: the 3D frame is the cell the grid cuts for it (no shape of its own),
 *  deriving its width from that row's height, and the 2D frame -- whose fit is per-axis, so it fills any box
 *  it is given -- spans both rows in the narrow column.
 *
 *  What the row cannot hold is the deck's own scroll, marked on the page by a scroll marker the stylesheet
 *  paints (the rules this file checks below, and `panel-scroll-marker.test.mjs` for what `mount` does with
 *  them). The provenance drawer, the one panel longer than the whole row, is capped and marked in the same
 *  way, by a container of its own inside the panel.
 *
 *  This file checks the halves of that claim a Node host can check without laying text out: the root's page
 *  box and its containing block, the columns and the two rows, the row's own terms and the measured figure
 *  they resolve to at both shipped geometries, the frames' boxes inside the rest, the scroll living on the
 *  deck and on the drawer's own container and nowhere else, the markers' shapes and placement, and the way
 *  an empty panel is taken out of the deck entirely. The pixels themselves are measured in a browser; what
 *  is pinned here is the rule that produces them. */

const BODY_MARGIN_PX = 8; // the user-agent default the generated page never overrides.
/** What the deck carries on arrival, from a browser reading of this exact scaffold at each shipped
 *  geometry: 419px at 1280x800 and 391px at 1400x1400, the legend, the omitted-evidence sentence and the
 *  three control panels. It is a measured constant, not a model of the panels' own text -- Node lays no
 *  text out, so the reading is the browser's -- and it is the figure `mount` writes into the second row
 *  (clamped to the room the root has left, which both shipped geometries have), so the row and this number
 *  are the two halves of the same claim: the deck's box is its content. */
const ARRIVAL_DECK_CONTENT_PX = new Map([
  [800, 419],
  [1400, 391],
]);
/** The boxes the stylesheet's grid cuts out of that page at each shipped geometry, from the same browser
 *  reading of this exact scaffold: the page's own box (784px and 1384px), the room the two rows are divided
 *  out of (760px and 1360px), the two columns the views' tracks resolve to (523.125 / 716.875 and 573.75 /
 *  786.25), the views' row the deck's own row left (341px and 969px), the 2D frame's two-row height (768px
 *  and 1368px) and the drawer's cap (the deck's row less the stylesheet's own 76px allowance: 343px and
 *  315px).
 *
 *  One hand-recorded number per shipped geometry, and every one of them is compared against the model below
 *  rather than against a term the model derived it from: a check whose expected side is the same expression
 *  as its actual side proves only that the module is self-consistent. */
const HOST_BOX_PX = new Map([
  [800, { page: 784, room: 760, column2D: 523.125, column3D: 716.875, viewRow: 341, frame2DHeight: 768, drawerMax: 343 }],
  [1400, { page: 1384, room: 1360, column2D: 573.75, column3D: 786.25, viewRow: 969, frame2DHeight: 1368, drawerMax: 315 }],
]);
/** The legend's own band, from the same reading: the one panel a reader must not have to scroll for, and
 *  therefore the floor the deck's own row has to clear. */
const LEGEND_BAND_PX = 50.8;
/** A selected node's drawer, from the same reading: 438.59px of definition list, more than either shipped
 *  geometry's whole deck row, which is why the drawer is the one panel that is capped and marked. */
const DRAWER_NATURAL_HEIGHT_PX = 438.59;
/** The smallest a capped drawer may be drawn at: below this its own scroll marker would be an affordance
 *  beside a box too short to read a term and its value in. */
const MIN_READABLE_DRAWER_PX = 200;
/** The two geometries the page is shipped at and measured at. */
const SHIPPED = [
  { name: "1280x800", width: 1280, height: 800 },
  { name: "1400x1400", width: 1400, height: 1400 },
];

/** The stylesheet without its prose: this file's subject is what the declarations say, and a comment
 *  quoting a declaration (as this stylesheet's own do) is not one. */
function withoutComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

/** The stylesheet above its one breakpoint: the composition every shipped geometry is laid out by. Below
 *  the breakpoint the page is deliberately released -- the root stops being sized by the page, the frames
 *  stop filling definite rows and neither the deck nor the drawer scrolls -- so a rule read from there
 *  would describe a layout the page does not use at 1280x800 or 1400x1400. The breakpoint's own rules are
 *  checked as a block of their own, at the end of the first test. */
function desktopOf(css) {
  const at = css.indexOf("@media");
  return at === -1 ? css : css.slice(0, at);
}

/** Every rule in `css` whose own selector list names `selector`, in stylesheet order -- through the
 *  grouped rules this stylesheet writes as readily as through a rule that names one selector. */
function rulesFor(css, selector) {
  const rules = [];
  for (const match of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selectors = match[1].split(",").map((candidate) => candidate.trim());
    if (selectors.includes(selector)) rules.push(match[2]);
  }
  return rules;
}

/** The value `rules` give `property`, from the first rule that carries it: a whole property name, so
 *  `height` never answers for `max-height` or `min-height`. */
function declarationIn(rules, property) {
  for (const rule of rules) {
    const match = rule.match(new RegExp(`(?:^|[^-\\w])${property}\\s*:\\s*([^;]+);`));
    if (match) return match[1].trim();
  }
  return null;
}

/** The value `rules` end up giving `property` -- the last declaration of it in stylesheet order, which is
 *  the one the cascade keeps where two rules of equal weight both set it. The frames are written as one
 *  grouped rule first (`.graph-explorer-view-2d-frame, .graph-explorer-view-3d-frame { width: 100% }`) and
 *  then each gets its own, so `declarationIn` would answer the shared box-sizing rule and never the shape
 *  the 3D frame actually asks for. */
function finalDeclarationIn(rules, property) {
  let value = null;
  for (const rule of rules) {
    const match = rule.match(new RegExp(`(?:^|[^-\\w])${property}\\s*:\\s*([^;]+);`));
    if (match) value = match[1].trim();
  }
  return value;
}

function pixelLength(value, what) {
  const match = /^(\d+(?:\.\d+)?)px$/.exec(value ?? "");
  if (!match) throw new Error(`${what} is not the plain pixel length this model is built on: ${JSON.stringify(value)}`);
  return Number(match[1]);
}

/** The block-axis overflow `rules` set: `overflow-y` where it is declared, the shorthand's own block value
 *  where it is the shorthand that was written (`overflow: hidden` sets both axes). */
function overflowBlockOf(rules, what) {
  const explicit = declarationIn(rules, "overflow-y");
  if (explicit) return explicit;
  const shorthand = declarationIn(rules, "overflow");
  if (!shorthand) return null;
  const parts = shorthand.split(/\s+/);
  return parts.length > 1 ? parts[1] : parts[0];
}

/** A custom property's value, read from the `:root` block that carries it. */
function variable(css, name) {
  const value = declarationIn(rulesFor(css, ":root"), name);
  if (value === null) throw new Error(`explorer.css no longer declares ${name}, so the composition has no term to model`);
  return value;
}

/** A custom property's value read from the rules for `selector` rather than from `:root` -- and the
 *  distinction is the point of the derived terms below. A custom property's `var()` is substituted where
 *  the *declaration* is, not where it is used: a term cut from the row `mount` writes on the root element
 *  has to be declared on that element too, or its `var()` is resolved against `:root`'s own value and the
 *  wrong answer inherits down. `--graph-explorer-drawer-max` is exactly that term, and the check below
 *  that it is absent from `:root` is the check that it stays one. */
function variableOn(css, selector, name) {
  const value = declarationIn(rulesFor(css, selector), name);
  if (value === null) throw new Error(`explorer.css no longer declares ${name} on ${selector}, so the composition has no term to model`);
  return value;
}

/** `calc(<length> * <number>)`: a length that is a plain multiple of another one. The multiplier is a
 *  *number* rather than a percentage on purpose -- a `calc` product needs one number operand, so
 *  `calc(<length> * 27%)` is not a value at all and the declaration that carries it is dropped, which is
 *  the shape of a ceiling that silently stops being one. */
function scaledCeiling(value, what) {
  const match = /^calc\(var\((--[\w-]+)\)\s*\*\s*(\d+(?:\.\d+)?)\)$/.exec(value ?? "");
  if (!match) throw new Error(`${what} is not a plain multiple of another custom property: ${JSON.stringify(value)}`);
  return { base: match[1], multiplier: Number(match[2]) };
}

/** `calc(<length> - <n>px)`: a ceiling stated as another length less a fixed allowance. */
function reducedBy(value, what) {
  const match = /^calc\(var\((--[\w-]+)\)\s*-\s*(\d+(?:\.\d+)?)px\)$/.exec(value ?? "");
  if (!match) throw new Error(`${what} is not another custom property less a pixel allowance: ${JSON.stringify(value)}`);
  return { base: match[1], offsetPx: Number(match[2]) };
}

/** A track list split into tracks: on whitespace at no parenthesis depth, so the space inside
 *  `minmax(240px, 27fr)` is not a track boundary. */
function splitTracks(value) {
  const tracks = [];
  let depth = 0;
  let current = "";
  for (const character of value.trim()) {
    if (character === "(") depth += 1;
    if (character === ")") depth -= 1;
    if (depth === 0 && /\s/.test(character)) {
      if (current.length > 0) tracks.push(current);
      current = "";
    } else {
      current += character;
    }
  }
  if (current.length > 0) tracks.push(current);
  return tracks;
}

/** The two columns as their floors and their `fr` weights: `minmax(<floor>px, <weight>fr)` each. */
function columnTracks(value) {
  const tracks = splitTracks(value);
  if (tracks.length !== 2) throw new Error(`the views' columns are not two tracks: ${JSON.stringify(value)}`);
  return tracks.map((track, index) => {
    const match = /^minmax\((\d+(?:\.\d+)?)px,\s*(\d+(?:\.\d+)?)fr\)$/.exec(track);
    if (!match) throw new Error(`column ${index} is not a floored flexible track: ${JSON.stringify(track)}`);
    return { floorPx: Number(match[1]), weight: Number(match[2]) };
  });
}

/** The composition the explorer's own stylesheet lays a mounted scaffold into: the root's page box and its
 *  two rows, the row the panels get and the derived terms read off it, the columns the views are laid into,
 *  the frames' boxes inside the rest, the deck's and the drawer's own scroll containers, and the two painted
 *  scroll markers. */
function compositionOf(css) {
  const root = rulesFor(css, ".graph-explorer");
  const frames = rulesFor(css, ".graph-explorer-view-2d-frame");
  const frame3D = rulesFor(css, ".graph-explorer-view-3d-frame");
  const deck = rulesFor(css, ".graph-explorer-panels");
  const drawer = rulesFor(css, ".graph-explorer-provenance-drawer");
  const drawerScroll = rulesFor(css, ".graph-explorer-provenance-drawer-scroll");
  const marker = rulesFor(css, ".graph-explorer-scroll-marker");
  const deckMarker = rulesFor(css, ".graph-explorer > .graph-explorer-scroll-marker");
  const drawerMarker = rulesFor(css, ".graph-explorer-provenance-drawer > .graph-explorer-scroll-marker");
  const markerThumb = rulesFor(css, ".graph-explorer-scroll-marker-thumb");
  const page = variable(css, "--graph-explorer-page");
  const rows = variable(css, "--graph-explorer-rows");
  return {
    page,
    rows,
    rowsBase: /^calc\(var\((--[\w-]+)\)\s*-\s*(\d+(?:\.\d+)?)px\)$/.exec(rows),
    // The row the panels get, and the terms derived from it. The row itself is a measurement `mount`
    // writes, so what the stylesheet can be asked for is its *default* -- the term a browser uses before
    // the measurement lands -- and the shape of the two terms cut from it.
    deckRow: variable(css, "--graph-explorer-deck-row"),
    deckRowIsADefault: /^max-content$/.test(variable(css, "--graph-explorer-deck-row")),
    // The share of the page the row used to be. It is gone from the stylesheet, `:root` included: a row
    // that is a proportion of the page is a row no panel's content can be measured against.
    shareOfPage: declarationIn(rulesFor(css, ":root"), "--graph-explorer-deck"),
    viewRow: variableOn(css, ".graph-explorer", "--graph-explorer-view-row"),
    drawerMax: reducedBy(variableOn(css, ".graph-explorer", "--graph-explorer-drawer-max"), "the drawer's cap"),
    drawerMaxOnRoot: declarationIn(rulesFor(css, ":root"), "--graph-explorer-drawer-max"),
    sceneAspect: Number(variable(css, "--graph-explorer-scene-aspect")),
    root: {
      padding: pixelLength(declarationIn(root, "padding"), "the root padding"),
      gap: pixelLength(declarationIn(root, "gap"), "the grid gap"),
      columns: columnTracks(declarationIn(root, "grid-template-columns")),
      rows: declarationIn(root, "grid-template-rows"),
      height: declarationIn(root, "height"),
      maxHeight: declarationIn(root, "max-height"),
      position: declarationIn(root, "position"),
      boxSizing: declarationIn(root, "box-sizing"),
      gridAutoRows: declarationIn(root, "grid-auto-rows"),
      overflowY: overflowBlockOf(root, "the root"),
    },
    frame2D: {
      height: declarationIn(frames, "height"),
      maxHeight: declarationIn(frames, "max-height"),
      aspectRatio: declarationIn(frames, "aspect-ratio"),
      gridColumn: declarationIn(frames, "grid-column"),
      gridRow: declarationIn(frames, "grid-row"),
      canvasPosition: declarationIn(rulesFor(css, ".graph-explorer-view-2d-frame canvas"), "position"),
    },
    frame3D: {
      width: finalDeclarationIn(frame3D, "width"),
      height: declarationIn(frame3D, "height"),
      minHeight: declarationIn(frame3D, "min-height"),
      maxHeight: declarationIn(frame3D, "max-height"),
      aspectRatio: declarationIn(frame3D, "aspect-ratio"),
      gridColumn: declarationIn(frame3D, "grid-column"),
      gridRow: declarationIn(frame3D, "grid-row"),
      alignSelf: declarationIn(frame3D, "align-self"),
      justifySelf: declarationIn(frame3D, "justify-self"),
    },
    deck: {
      gridColumn: declarationIn(deck, "grid-column"),
      gridRow: declarationIn(deck, "grid-row"),
      display: declarationIn(deck, "display"),
      flexDirection: declarationIn(deck, "flex-direction"),
      alignSelf: declarationIn(deck, "align-self"),
      maxHeight: declarationIn(deck, "max-height"),
      position: declarationIn(deck, "position"),
      background: declarationIn(deck, "background"),
      overflowY: overflowBlockOf(deck, "the deck"),
    },
    drawer: {
      maxHeight: declarationIn(drawer, "max-height"),
      display: declarationIn(drawer, "display"),
      flexDirection: declarationIn(drawer, "flex-direction"),
      position: declarationIn(drawer, "position"),
      overflowY: overflowBlockOf(drawer, "the drawer"),
    },
    drawerScroll: {
      flex: declarationIn(drawerScroll, "flex"),
      minHeight: declarationIn(drawerScroll, "min-height"),
      overflowY: overflowBlockOf(drawerScroll, "the drawer's own scroller"),
    },
    marker: {
      width: declarationIn(marker, "width"),
      pointerEvents: declarationIn(marker, "pointer-events"),
      background: declarationIn(marker, "background"),
      position: declarationIn(marker, "position"),
    },
    deckMarker: {
      gridColumn: declarationIn(deckMarker, "grid-column"),
      gridRow: declarationIn(deckMarker, "grid-row"),
      display: declarationIn(deckMarker, "display"),
      alignSelf: declarationIn(deckMarker, "align-self"),
    },
    deckMarkerShown: declarationIn(rulesFor(css, '.graph-explorer > .graph-explorer-scroll-marker[data-overflow="true"]'), "display"),
    drawerMarker: {
      position: declarationIn(drawerMarker, "position"),
      top: declarationIn(drawerMarker, "top"),
      right: declarationIn(drawerMarker, "right"),
      bottom: declarationIn(drawerMarker, "bottom"),
    },
    markerThumb: {
      position: declarationIn(markerThumb, "position"),
      background: declarationIn(markerThumb, "background"),
    },
    deckScrollbarThumbHue: (declarationIn(deck, "scrollbar-color") ?? "").split(/\s+/)[0] ?? null,
  };
}

/** The page's own box at a viewport of `viewportHeight`: what `--graph-explorer-page` resolves to. */
function pagePx(viewportHeight) {
  return viewportHeight - 2 * BODY_MARGIN_PX;
}

/** The two columns a browser resolves at a container of `containerWidth`, from the composition's own floors
 *  and weights: `minmax(<floor>, <n>fr)` shares the whole content box by weight, and the floor is a floor
 *  under that share rather than a term taken out of it first. At both shipped geometries no floor binds, so
 *  the shares are exactly proportional -- 523.125px and 716.875px of 1240px at 1280x800, which is the
 *  523.13 / 716.88 a browser reports there -- and the branch below is the same rule for a host narrow
 *  enough that one of them would not reach its floor. */
function resolvedColumns(composition, containerWidth) {
  const contentWidth = containerWidth - 2 * composition.root.padding - composition.root.gap;
  const [narrow, wide] = composition.root.columns;
  const totalWeight = narrow.weight + wide.weight;
  const shares = [(contentWidth * narrow.weight) / totalWeight, (contentWidth * wide.weight) / totalWeight];
  if (shares[0] >= narrow.floorPx && shares[1] >= wide.floorPx) return shares;
  const beyondFloors = contentWidth - narrow.floorPx - wide.floorPx;
  return [
    narrow.floorPx + (beyondFloors * narrow.weight) / totalWeight,
    wide.floorPx + (beyondFloors * wide.weight) / totalWeight,
  ];
}

/** The box a browser lays each part of the scaffold out in at a viewport, from the composition's own
 *  tracks: the room the two rows are divided out of, the row the panels take out of it (their own measured
 *  content, the figure `ARRIVAL_DECK_CONTENT_PX` carries), the views' row that is left, the 3D frame's box,
 *  which is that row and the wide column themselves, and the 2D frame across both rows -- the room plus the
 *  gap between them.
 *
 *  Every term but the measured row is a function of the viewport and the stylesheet's own numbers, and the
 *  measured row is a function of the *root box* alone -- so a selection, a refusal or a longer legend moves
 *  nothing here, which is the composition's whole promise. */
function geometryAt(composition, viewport) {
  const page = pagePx(viewport.height);
  const rows = page - (composition.root.gap + 2 * composition.root.padding);
  const deckRow = ARRIVAL_DECK_CONTENT_PX.get(viewport.height);
  if (deckRow === undefined) throw new Error(`no browser reading of the deck's arrival content at ${viewport.height}px`);
  const viewRow = rows - deckRow;
  const frame2DHeight = rows + composition.root.gap;
  const [column2D, column3D] = resolvedColumns(composition, viewport.width - 2 * BODY_MARGIN_PX);
  // The 3D frame asks for no shape of its own: it is the cell the grid cuts for it, so its width is the
  // wide column's and its height the views' row's, exactly as the stylesheet writes it (`width` and
  // `height` both `100%`, `aspect-ratio: auto`). The uniform fit is applied inside that box.
  const frame3DWidth = column3D;
  const frame3DHeight = viewRow;
  return { page, rows, deckRow, viewRow, frame2DHeight, column2D, column3D, frame3DWidth, frame3DHeight };
}

/** Every panel a document can put in the deck, empty or not. The ones that can be empty are the subject of
 *  the `:empty` rule this file checks; all of them are content-sized items of the deck. The label-overlap
 *  sentence is the one `mount` builds only when a frame could not separate a pair, so it is a panel like
 *  the others wherever it exists -- the same content-sized item, the same no-cap, no-scroll-of-its-own
 *  rule -- and its own file (`label-overlap.test.mjs`) pins when it is built at all. The provenance drawer
 *  is excluded from that rule for the reason the first test gives: it is the one panel with a cap and a
 *  scroll container of its own. */
const PANELS = [
  ".graph-explorer-provenance-drawer",
  ".graph-explorer-dataset-limit-notice",
  ".graph-explorer-omitted-evidence",
  ".graph-explorer-lens-controls",
  ".graph-explorer-path-controls",
  ".graph-explorer-expansion-controls",
  ".graph-explorer-legend",
  ".graph-explorer-label-overlap",
];

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

test("the root's height is the page and the panel column's row is the deck's own measured content, so no panel can move a frame", async () => {
  const css = withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8"));
  const desktop = desktopOf(css);
  const composition = compositionOf(desktop);
  const tracks = splitTracks(composition.root.rows);
  assert.equal(tracks.length, 2, "the root no longer carries exactly the two rows the composition stands on");

  // The root's own box. Its height *is* the page -- the viewport less the user-agent's own body margins --
  // so the explorer fills the viewport it was given and no band of that viewport can stand empty below it;
  // `border-box` keeps that figure the root's whole box, padding included, and `overflow: hidden` is what
  // keeps the document's own scroll range at zero while a panel's content grows. `position: relative` is
  // what makes the root the containing block for what its panels take out of flow -- the deck's own scroll
  // marker among them: a panel's absolutely positioned child under a static root is positioned against the
  // page instead, and gives the whole document the scroll range this composition exists to keep it from
  // having.
  assert.equal(composition.page, "calc(100vh - 16px)", "the page bound stopped being the viewport less the user-agent's own body margins");
  assert.equal(composition.root.height, "var(--graph-explorer-page)", "the root's height is no longer the page, so the explorer can end before its viewport does and leave a band of it empty");
  assert.equal(composition.root.maxHeight, null, "the root is bounded again rather than sized: an intrinsic height is the band of empty viewport this rule removes");
  assert.equal(composition.root.boxSizing, "border-box", "the root's page height no longer counts its own padding, so it stands 16px taller than the page");
  assert.equal(composition.root.position, "relative", "the root is static again, so an out-of-flow child is positioned against the page and grows the document");
  assert.equal(composition.root.overflowY, "hidden", "the root is a scroll container of its own, so a panel's content can grow the page past the fold");
  assert.equal(composition.root.gridAutoRows, null, "an explicit auto row has appeared: a row sized by its content is a row a panel can cut");

  // The two rows: the first the room the deck's row left, the second the deck's own measured content. The
  // first is `minmax(0, 1fr)` with a zero floor, which is what lets it give way instead of overrunning the
  // page on a host too short for both; the second is `minmax(0, var(--graph-explorer-deck-row))`, whose own
  // default is `max-content` -- what a browser gives a row nobody has measured yet -- and which `mount`
  // replaces with a pixel length taken from the deck's panels. A row that is a *share* of the page is
  // exactly what this rule replaces: a proportion is not a ceiling on content, so at 1280x800 it left
  // 313.59px of row under 419px of panels and the expansion controls below the fold.
  assert.match(tracks[0], /^minmax\(0,\s*1fr\)$/, "the first row is not the room the deck's row left, so a panel's height is cutting the views' row again");
  assert.equal(tracks[1], "minmax(0, var(--graph-explorer-deck-row))", "the second row is no longer the deck's measured content, so a panel's height is no longer what sizes it");
  assert.equal(composition.deckRow, "max-content", "the row's own default is not the content term a browser uses before `mount` has measured the deck");
  assert.equal(composition.shareOfPage, null, "the panel column's row is a share of the page again, which no panel's content can be measured against");
  assert.equal(composition.rowsBase?.[1], "--graph-explorer-page", "the room the rows are divided out of is no longer the page less its own chrome");
  assert.equal(
    Number(composition.rowsBase[2]),
    composition.root.gap + 2 * composition.root.padding,
    "the room the rows are divided out of no longer has the gap and the padding taken out of it, so the rows can overrun the page",
  );

  // The two terms cut from that row, and the reason they are declared on the root *element* rather than on
  // `:root`: a custom property's `var()` is substituted where it is declared, so a term cut from the row
  // `mount` writes on `.graph-explorer` has to be declared there too. Declared on `:root` it would resolve
  // against `:root`'s own `max-content` and the substitution would be invalid at computed-value time -- the
  // drawer's cap silently becoming no cap at all, which is exactly the defect this pair of declarations
  // was moved to fix. The views' row is the other term: the height the deck's row left, with `100%` as the
  // value before the measurement lands.
  assert.equal(composition.viewRow, "100%", "the views' row's own height is not declared on the element the deck's row is written on, so the page keeps no statement of the height the deck's row left");
  assert.equal(composition.drawerMax.base, "--graph-explorer-deck-row", "the drawer's cap stopped being a length cut from the deck's own row");
  assert.ok(composition.drawerMax.offsetPx > 0, "the drawer's cap takes nothing off the row it is cut from");
  assert.equal(composition.drawerMaxOnRoot, null, "the drawer's cap is declared on `:root` again, where its `var()` resolves against the `max-content` default and the cap is dropped as invalid at computed-value time");

  // The frames: the 3D frame *is* its cell -- it asks for no shape of its own and both of its dimensions
  // are the ones the grid cut, so the frame's box and its cell are the same box at every geometry and no
  // room is left in the pane for the bare-region measurement to read. The fit is uniform, so a cell that is
  // not the drawing's own proportion letterboxes the drawing *inside* the pane; sizing the frame to the
  // drawing's shape instead is the arrangement withdrawn here -- it cannot fill the cell it is laid in,
  // and the room it left was the flat band (7.07% of the root at 1280x800, 18.26% at 1400x1400). `min-height:
  // 0` and `max-height: 100%` keep the frame from being sized by its own canvas in either direction -- a
  // canvas that fed its intrinsic size back into the row would move the deck's own row -- and the stretch on
  // both axes is what makes the frame the cell rather than a box centred in it. The shape the drawing itself
  // has is a fact about the scene, recorded in the stylesheet as `--graph-explorer-scene-aspect` and measured
  // in the browser (the projected node span is 1.2362:1, the drawn extent 1.44:1 -- 1.61:1 once the label
  // plates are counted), and no length in this composition is derived from it any more.
  assert.ok(
    composition.sceneAspect >= 1.44 && composition.sceneAspect <= 1.61,
    `the drawn scene's recorded proportion (${composition.sceneAspect}) is outside the band the drawn extent actually has, so the figure the stylesheet states as the scene's own is not the drawing's`,
  );
  assert.equal(composition.frame3D.aspectRatio, "auto", "the 3D frame asks for a shape of its own again, which is a box that cannot fill the cell it is laid in");
  assert.equal(composition.frame3D.width, "100%", "the 3D frame's width is not the cell's, so the pane is not painted to its own edge");
  assert.equal(composition.frame3D.height, "100%", "the 3D frame's height is not the row's, so the room the deck's row released is left unpainted below the pane");
  assert.equal(composition.frame3D.maxHeight, "100%", "the 3D frame is unbounded against the row, so on a host whose row is not measured in yet it stands taller than the row it is in");
  assert.equal(composition.frame3D.minHeight, "0", "the 3D frame cannot shrink below its content, so a frame's own canvas is sizing the row above the deck");
  assert.equal(composition.frame3D.alignSelf, "stretch", "the 3D frame is not stretched to the cell the grid cut for it, so its box and its cell disagree");
  assert.equal(composition.frame3D.justifySelf, "stretch", "a 3D frame narrower than its column is not stretched to it, so the column's own width is left unpainted");
  assert.equal(composition.frame3D.gridColumn, "2", "the 3D frame left the wide column it needs for its uniform fit");
  assert.equal(composition.frame3D.gridRow, "1", "the 3D frame left the first row");
  assert.equal(composition.frame2D.height, "auto", "the 2D frame is given a height of its own, so it no longer takes the two rows it spans");
  assert.equal(composition.frame2D.aspectRatio, null, "the 2D frame asks for a shape of its own, which its per-axis fit does not need and the two rows it spans cannot give it");
  assert.equal(composition.frame2D.gridColumn, "1", "the 2D frame left the narrow column");
  assert.match(composition.frame2D.gridRow, /^1\s*\/\s*span\s*2$/, "the 2D frame no longer spans both rows, so the height the 3D frame cannot use is spent on nothing");
  assert.equal(composition.frame2D.canvasPosition, "absolute", "a canvas is in the flow of its frame, so the drawing's own intrinsic size feeds back into the row");
  assert.equal(composition.frame2D.maxHeight, "100%", "the 2D frame is not bounded by the grid area it spans");

  // The deck: the panel column's own box, in the second row of the wide column, a flex column inside, and
  // the page's only scroll container. Its box is the deck's own measured row and never a second reading of
  // what it carries --
  // that is what keeps the frame above it still -- so a crowded deck scrolls inside its own box rather than
  // asking the rows above it for room, and `position: relative` makes it the containing block for what its
  // own panels take out of flow. `overflow-y: scroll` is what a platform that draws a scrollbar is asked
  // for; the marker below is what the page paints whether or not it does.
  assert.equal(composition.deck.gridColumn, "2", "the panel deck left the wide column");
  assert.equal(composition.deck.gridRow, "2", "the panel deck is not in the second of the two rows");
  assert.equal(composition.deck.display, "flex", "the panel deck is not a flex column");
  assert.equal(composition.deck.flexDirection, "column", "the panel deck is not a column");
  assert.equal(composition.deck.alignSelf, null, "the deck sizes itself to its content again, so a selection's drawer moves the row above it");
  assert.equal(composition.deck.maxHeight, "none", "the deck is bounded rather than given the row, which is a second height a panel's content would be read against");
  assert.equal(composition.deck.position, "relative", "the deck is static, so a panel's out-of-flow child is positioned against the page instead");
  assert.equal(composition.deck.overflowY, "scroll", "the deck's overflow is not a scroll container, so a panel below its box is unreachable");
  // And it paints the raised surface across that box. The deck is the one element whose box the panels do
  // not cover: the flex gaps between them are the deck's own, and two of the panels it carries -- the legend
  // and the omitted-evidence sentence -- are not raised panels and declare no background of their own. A
  // transparent deck therefore shows the page's background through all of that, and the run of it is larger
  // than the share the bare-region outcome allows; painted, the covered term the bare reading above is taken
  // against is the deck's box exactly, at every geometry and in every state.
  assert.equal(
    composition.deck.background,
    "var(--graph-explorer-surface-raised)",
    "the deck is transparent, so the room its own panels do not fill is the page's background showing through rather than part of the column",
  );

  // The provenance drawer is the one panel the row cannot hold whole, so it is the one panel with a cap
  // and a container of its own inside it. The container -- not the panel -- is what scrolls, so the panel
  // can keep its own marker at its own edge while the definition list moves under it.
  assert.equal(composition.drawer.maxHeight, "var(--graph-explorer-drawer-max)", "the provenance drawer is uncapped, so a selected node's 438.6px drawer can only be read by scrolling the deck past it");
  assert.equal(composition.drawerMax.base, "--graph-explorer-deck-row", "the drawer's cap stopped being a length cut from the deck's own row");
  assert.equal(composition.drawer.display, "flex", "the capped panel is not a flex column, so its own container cannot be told to take what is left of it");
  assert.equal(composition.drawer.flexDirection, "column", "the capped panel is not a column");
  assert.equal(composition.drawer.position, "relative", "the drawer is static, so its own scroll marker is positioned against the page rather than against the panel it marks");
  assert.equal(composition.drawer.overflowY, null, "the panel itself scrolls, so its own marker would be a child of the scroller and scroll away from the edge it marks");
  assert.equal(composition.drawerScroll.overflowY, "auto", "the drawer's own container does not scroll, so a capped definition list is cut off with no way to read the rest");
  assert.equal(composition.drawerScroll.minHeight, "0", "the drawer's container cannot shrink below its content, so its cap does not bind");

  // The two markers: painted by this stylesheet rather than left to the platform (a host whose scrollbars
  // are overlays draws none at rest), in the very hues the platform's own bar is asked for above -- so the
  // affordance reads as that bar and never as a mark -- and never children of the box they mark, because an
  // absolutely positioned child of a scroll container scrolls away from the edge it exists to report.
  assert.equal(composition.marker.pointerEvents, "none", "the marker takes pointer events, so it stands between a reader and the panel edge under it");
  assert.equal(composition.marker.width, "10px", "the marker is not the width the platform's own bar is asked for");
  assert.equal(composition.marker.background, "#0c0c12", "the marker's track is no longer the track hue the platform's own bar is asked for");
  assert.equal(composition.deckMarkerShown, "block", 'the deck\'s marker is never shown, so a deck holding more than its box says nothing at rest');
  assert.equal(composition.deckMarker.display, "none", "the deck's marker is painted whether or not the deck overflows");
  assert.equal(composition.deckMarker.gridColumn, "2", "the deck's marker is not in the deck's own column");
  assert.equal(composition.deckMarker.gridRow, "2", "the deck's marker is not in the deck's own row, so it takes a row of the page for itself");
  assert.equal(composition.deckMarker.alignSelf, "stretch", "the deck's marker is not the height of the deck it marks");
  assert.equal(composition.drawerMarker.position, "absolute", "the drawer's marker is in the flow of the panel, so it takes room from the definition list");
  assert.equal(composition.drawerMarker.top, "0", "the drawer's marker does not start at the panel's own top edge");
  assert.equal(composition.drawerMarker.bottom, "0", "the drawer's marker does not reach the panel's own bottom edge, so it cannot report where in the list the reader is");
  assert.equal(composition.drawerMarker.right, "0", "the drawer's marker is not at the panel's own right edge");
  assert.equal(composition.markerThumb.position, "absolute", "the thumb is in the flow of the bar, so the bar's height is the thumb's rather than the box's");
  assert.equal(
    composition.markerThumb.background,
    composition.deckScrollbarThumbHue,
    "the thumb's hue is no longer the hue the platform's own bar is asked to paint its thumb in",
  );

  // What all of that is worth at both shipped geometries, in the browser's own arithmetic.
  for (const { name, width, height } of SHIPPED) {
    const viewport = { width, height };
    const { page, rows, deckRow, viewRow, frame2DHeight, column2D, column3D, frame3DWidth, frame3DHeight } = geometryAt(
      composition,
      viewport,
    );
    const arrivalContent = ARRIVAL_DECK_CONTENT_PX.get(height);
    const host = HOST_BOX_PX.get(height);
    assert.ok(host, `${name}: no browser reading of this geometry's boxes`);
    /** Close enough for the fractional columns, whose model shares a 1240px content box by weight. */
    const same = (actual, expected, what) => assert.ok(Math.abs(actual - expected) < 1e-9, `${name}: ${what} (${actual} against the ${expected} a browser lays out)`);

    // The page and the room, against the figures a browser lays out at this geometry rather than against
    // the model's own subtraction of the constants that produce them.
    same(page, host.page, "the root's box is not the page a browser lays out here");
    same(rows, host.room, "the room the two rows are divided out of is not the page less its own chrome");
    same(column2D, host.column2D, "the 2D view's column is not the narrow column a browser resolves");
    same(column3D, host.column3D, "the 3D view's column is not the wide column a browser resolves");
    assert.ok(viewRow > 0, `${name}: the deck's own row leaves the views' row nothing`);
    assert.ok(frame2DHeight > viewRow, `${name}: the 2D frame is not the taller of the two, so the height the 3D frame cannot use was not spent on it`);
    assert.ok(column2D < column3D, `${name}: the 3D column is not the wider of the two, so its uniform fit is measured against the wrong dimension`);

    // The row the deck gets, and the frame boxes that row leaves, in the terms the outcome is stated in: at
    // 1280x800 the four control panels and the legend are 419px and the row is 419px, so every one of them
    // is inside the deck's box on arrival and nothing is below a fold; the row is never *larger* than the
    // content either, because the clamp in `mount` is taken against the deck's measured content, so it
    // cannot reserve room its panels do not fill.
    //
    // The model takes the row as the measured content it is -- `ARRIVAL_DECK_CONTENT_PX`, the browser's own
    // reading -- and the checks below are the boxes that row produces against the browser's own boxes: the
    // views' row it leaves, the 2D frame's two-row height and the drawer's cap, which is the row less the
    // allowance the stylesheet takes off it. Comparing the row back against the constant the model was
    // handed, or against the other recorded constants, would restate the fixture rather than test the rule.
    same(deckRow, ARRIVAL_DECK_CONTENT_PX.get(height), "the model no longer divides the page by the deck's own measured arrival content");
    same(viewRow, host.viewRow, "the views' row is not what a browser has left of the page above the deck");
    same(frame2DHeight, host.frame2DHeight, "the 2D frame's two-row height is not what a browser lays out");
    assert.ok(deckRow >= LEGEND_BAND_PX, `${name}: the deck's row is ${deckRow.toFixed(1)}px against the ${LEGEND_BAND_PX}px legend, so the legend is below the fold on arrival`);

    // The frames' boxes, from the row above: the 3D frame *is* the cell the grid cuts -- its two dimensions
    // are the wide column's and the views' row's -- so the pane is painted to the edges of the room the
    // deck's row released and none of that room stands as a band of the root. The 2D frame is the taller of
    // the two boxes, spanning both rows.
    same(frame3DWidth, host.column3D, "the 3D frame's width is not the wide column's, so the frame stands inside its cell rather than being it");
    same(frame3DHeight, host.viewRow, "the 3D frame's height is not the views' row's, so the room the deck's row released stands unpainted below the pane");
    assert.ok(frame3DHeight < frame2DHeight, `${name}: the 3D frame is not shorter than the 2D frame that spans both rows`);

    // The bare-page reading, the shape the outcome is stated in: the root's own area, less what the two
    // frames cover, less the 3D pane's *cell* (the bed paints all of it -- the room beside a frame narrower
    // than its column at 1280x800 and the room below a frame shorter than its cell at 1400x1400), less the
    // deck's own box, is the page's background showing through. The grid's chrome and the deck's own flex
    // room are all that is left -- inside the 5% the outcome allows at both geometries, and the browser
    // reading is smaller still, because it counts the largest *connected* region rather than the total.
    const rootArea = (width - 2 * BODY_MARGIN_PX) * page;
    const covered = column2D * frame2DHeight + column3D * viewRow + column3D * Math.min(deckRow, arrivalContent);
    const bareFraction = (rootArea - covered) / rootArea;
    assert.ok(
      bareFraction < 0.05,
      `${name}: ${(bareFraction * 100).toFixed(1)}% of the root is background, over the 5% the outcome allows`,
    );

    // The drawer's cap: cut from the deck's row, with the legend's own band and the gap above it taken
    // out, so the legend and the drawer stand whole inside the deck at rest -- and large enough to read a
    // term and its value in, with the rest of the list reached by scrolling the drawer itself.
    const drawerMax = deckRow - composition.drawerMax.offsetPx;
    same(drawerMax, host.drawerMax, "the drawer's cap is not the deck's row less the allowance a browser lays out");
    assert.ok(
      drawerMax >= MIN_READABLE_DRAWER_PX,
      `${name}: the drawer's cap is ${drawerMax.toFixed(1)}px, under the ${MIN_READABLE_DRAWER_PX}px a reader needs to read a term in`,
    );
    assert.ok(
      drawerMax + LEGEND_BAND_PX + composition.root.gap <= deckRow + 1e-9,
      `${name}: the legend and a capped drawer take ${(drawerMax + LEGEND_BAND_PX + composition.root.gap).toFixed(1)}px of a ${deckRow.toFixed(1)}px deck, so one of them is pushed out of the deck at rest`,
    );
    assert.ok(
      drawerMax < DRAWER_NATURAL_HEIGHT_PX,
      `${name}: the drawer's cap is ${drawerMax.toFixed(1)}px, above the ${DRAWER_NATURAL_HEIGHT_PX}px a selected node's drawer carries -- so this geometry's cap is not the one the shipped reading was taken at`,
    );
  }

  // Every panel but the drawer is a content-sized item of the deck's column: no cap of its own, no
  // scrollbar of its own, and `flex-shrink: 0`, so a crowded deck scrolls as one box rather than squashing
  // the panel that made it crowded -- and a panel that becomes non-empty grows the *deck's* scroll, never
  // either frame's row.
  for (const selector of PANELS) {
    if (selector === ".graph-explorer-provenance-drawer") continue; // the one panel with a cap and a scroller of its own, checked above.
    const rules = rulesFor(desktop, selector);
    assert.equal(declarationIn(rules, "flex-shrink"), "0", `${selector} can shrink below its own content, so a crowded deck squashes it instead of scrolling`);
    assert.equal(declarationIn(rules, "max-height"), null, `${selector} carries a cap of its own, so its content can be cut off inside a panel no reader can scroll`);
    assert.equal(declarationIn(rules, "overflow-y"), null, `${selector} scrolls on its own, so the page has more scroll containers than it can mark`);
    assert.equal(declarationIn(rules, "box-sizing"), "border-box", `${selector}'s box no longer counts its own chrome`);
  }

  // A panel the page has nothing to say in is not laid out at all: no border, no background, no place in
  // the deck. The legend is in this group like the rest -- a document with no node has no kind to name and
  // no family to name, and the legend such a document leaves behind is an empty bordered box standing
  // open in the deck. The drawer is in it too, and stays in it because `mount` appends neither its
  // container nor its marker for a selection the controller does not find: a drawer kept out of the layout
  // by its own emptiness is still an empty drawer, not a drawer with furniture in it.
  const EMPTY_PANELS = [
    ".graph-explorer-provenance-drawer:empty",
    ".graph-explorer-dataset-limit-notice:empty",
    ".graph-explorer-omitted-evidence:empty",
    ".graph-explorer-legend:empty",
  ];
  for (const selector of EMPTY_PANELS) {
    assert.ok(
      rulesFor(desktop, selector).some((rule) => /display:\s*none/.test(rule)),
      `${selector} is not taken out of the layout, so a state with nothing to report there stands as an empty bordered box`,
    );
  }
  // And the rule is one rule for all four -- a selector list -- so a panel cannot drift out of the group
  // the way a per-panel copy of it would.
  const groupRule = rulesFor(desktop, ".graph-explorer-provenance-drawer:empty").join(" ");
  for (const selector of EMPTY_PANELS.slice(1)) {
    assert.ok(
      rulesFor(desktop, selector).every((rule) => groupRule.includes(rule.trim())),
      `${selector} hides through a rule of its own rather than the one group every empty panel hides through`,
    );
  }

  // The narrow layout is released from all of it: two stacked views need both their rows and the page's
  // own scroll, so the page bound stops sizing the root, the frames stop filling definite rows, the deck's
  // row stops bounding it, neither the deck nor the drawer scrolls inside a page that already is, and both
  // markers go with the boxes they marked -- the deck's in particular would be a fourth item in a
  // one-column grid, taking a row of its own out of the page.
  const media = css.slice(css.indexOf("@media (max-width: 720px)"));
  assert.match(media, /\.graph-explorer\s*\{[^}]*height:\s*auto;/, "the narrow layout no longer releases the page bound it stacks both views inside");
  assert.match(media, /\.graph-explorer\s*\{[^}]*max-height:\s*none;/, "the narrow layout still bounds the page it has to scroll");

  // The single declared column, and every child laid in it. This is the rule a host with nothing drawn
  // turns on, so it is pinned here rather than left to a browser: a child left at `grid-column: 2` in a
  // one-column grid does not sit in a second column, it *makes* one -- a grid with an item in column 2 has
  // two tracks, and the implicit one takes the room its item needs while the declared `1fr` beside it
  // resolves to zero. The frames span `1 / -1` of the two tracks the grid then has, so they are laid out
  // across a zero-width first track: both canvases keep the browser's own default box, nothing is drawn in
  // either, and the page reads as an explorer that failed to load. The deck is the item that made that
  // second track, so its placement is pinned here beside the row it takes -- the third row of a page that
  // sizes its own rows is an `auto` row, not the definite one the bounded desktop layout gives it.
  assert.match(media, /\.graph-explorer\s*\{[^}]*grid-template-columns:\s*1fr;/, "the narrow layout no longer declares the single column its children are laid in");
  assert.match(
    media,
    /\.graph-explorer-panels\s*\{[^}]*grid-column:\s*1\s*\/\s*-1;/,
    "the deck is not placed in the narrow layout's single declared column, so it makes an implicit second one beside it, the declared 1fr collapses to zero width and both frames are laid out across nothing",
  );
  assert.match(media, /\.graph-explorer-panels\s*\{[^}]*grid-row:\s*auto;/, "the deck keeps a definite row in a page that sizes its own rows, so the two views above it are not the page's first two rows");
  assert.match(media, /\.graph-explorer-panels\s*\{[^}]*overflow:\s*visible;/, "the narrow layout still scrolls the deck inside a page that is already scrolling");
  assert.match(
    media,
    /\.graph-explorer-view-2d-frame,\s*\n\s*\.graph-explorer-view-3d-frame\s*\{[^}]*grid-column:\s*1\s*\/\s*-1;[^}]*height:\s*100%;/,
    "the two frames are not both laid in the single declared column at the full height of their own row, so a stacked view has no box of its own to be drawn into",
  );
  assert.match(media, /\.graph-explorer-provenance-drawer[\s\S]{0,120}?max-height:\s*none;/, "the narrow layout still caps the drawer inside a page that is already scrolling");
  assert.match(
    media,
    /\.graph-explorer-scroll-marker\[data-overflow="true"\][\s\S]{0,80}?display:\s*none;/,
    "the narrow layout still shows a scroll marker, so the deck's takes a grid row of its own in a one-column page",
  );
});

test("each view is drawn into the box its own frame reports, and the two frames are different boxes", async () => {
  const css = desktopOf(withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8")));
  const composition = compositionOf(css);
  const viewport = { width: 1280, height: 800 };
  const { rows, column2D, frame2DHeight, frame3DWidth, frame3DHeight, deckRow, viewRow, page } = geometryAt(composition, viewport);
  // The page at this host as the literal a browser lays out -- 800px less the two 8px body margins -- so
  // this is compared against the page rather than against the model's own subtraction of the constants.
  assert.equal(page, HOST_BOX_PX.get(viewport.height).page, "the root's box is not the page a browser lays out at 1280x800");

  // The two boxes a browser lays the views out in at this host: the 2D frame its own column across both
  // rows, the 3D frame the wide column's first row -- the cell itself, wider than the 2D column and much
  // shorter than the 2D frame's two-row height. Node lays no grid out, so the host's boxes are supplied
  // here; what is checked below is that `mount` draws into the box each frame reports -- the two boxes are
  // deliberately different in both dimensions, so a module that measured one frame for both would be
  // caught.
  const box2D = { width: Math.floor(column2D), height: Math.floor(frame2DHeight) };
  const box3D = { width: Math.floor(frame3DWidth), height: Math.floor(frame3DHeight) };
  assert.notEqual(box3D.width, Math.floor(column2D), "the 3D frame's box is the 2D column, so this host could not tell the two frames' boxes apart");
  assert.notDeepEqual(box2D, box3D, "the two views were given the same box, so this host could not tell one frame's measurement from the other's");

  const viewBoxFor = (className) =>
    className === "graph-explorer-view-2d-frame" ? box2D : className === "graph-explorer-view-3d-frame" ? box3D : null;
  const { container } = createFakeContainer({ hostBox: (element) => viewBoxFor(element.className) });
  container.clientWidth = viewport.width - 2 * BODY_MARGIN_PX;
  container.clientHeight = page;

  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  const frame2D = findByClass(container, "graph-explorer-view-2d-frame");
  const frame3D = findByClass(container, "graph-explorer-view-3d-frame");
  assert.ok(canvas2D && frame2D && frame3D, "a host with layout got no view of its own");

  assert.deepEqual(
    [canvas2D.style.width, canvas2D.style.height],
    [`${box2D.width}px`, `${box2D.height}px`],
    "the 2D view is not the box its own frame reports: the column it has and both rows",
  );
  const [canvas3D, labelLayer] = frame3D.children;
  assert.deepEqual(
    [canvas3D.style.width, canvas3D.style.height, labelLayer.style.width, labelLayer.style.height],
    [`${box3D.width}px`, `${box3D.height}px`, `${box3D.width}px`, `${box3D.height}px`],
    "a 3D canvas is not the box the 3D frame reports",
  );
  assert.deepEqual([canvas2D.width, canvas2D.height], [box2D.width, box2D.height], "the 2D backing store left the box its frame reported");
  // The frames are the measured elements and the boxes the stylesheet sizes: they carry no inline size of
  // their own, so what `mount` measures is the host's box and never a value it wrote itself.
  for (const measured of [frame2D, frame3D]) {
    assert.equal(measured.style.width, "", "a measured frame was inline-sized");
    assert.equal(measured.style.height, "", "a measured frame was inline-sized");
  }

  // The deck the panels live in is not a box any canvas was drawn into: the two views are the only things
  // sized from a frame, and the deck's own height is the host's business.
  assert.ok(deckRow > 0 && deckRow < rows, "the deck's row is not part of the room the two rows were given");
  assert.ok(viewRow > 0, "the deck's row took the whole of the room, leaving the views nothing");
  assert.ok(box3D.width < box2D.width || box3D.height < box2D.height, "the two boxes are not two boxes at this host");

  explorer.unmount();
});
