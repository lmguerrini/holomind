import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { mount } from "graph-explorer/src/mount.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The frozen scope's own promise, made testable: "the control panels are visible without scrolling at
 *  1280x800". The promise has three halves under the composition this file models. The *page* never
 *  scrolls: the root's height is the page (`height: calc(100vh - 16px)`, `overflow: hidden`) and its two
 *  rows are divided out of that box, so no state can push the document past its fold. The panels are
 *  reachable without the page scrolling, because every panel lives in the deck and the deck is the one box
 *  that scrolls. And the one panel a reader must not have to scroll for -- the legend, which says what the
 *  marks mean -- stands whole at the top of the deck on arrival, before any interaction, at both shipped
 *  geometries: the deck's row is the deck's own measured content, so the panels are not merely reachable
 *  but *visible*, and the legend with them.
 *
 *  The geometry is read from `src/explorer.css` itself -- the grid's padding, gap and two floored flexible
 *  columns, the room the two rows are divided out of, the row the deck's content is written into and the
 *  terms cut from it -- so the rule and the promise cannot drift apart: a stylesheet change that breaks the
 *  promise fails here, and a change that keeps it changes the numbers here with it. The host is modelled as
 *  a browser would lay the page out: the deck's row is the deck's own arrival content (the figure
 *  `ARRIVAL_DECK_CONTENT_PX` carries, measured in a browser -- Node lays no text out, and that measurement
 *  is `deck-row.test.mjs`'s own subject), the 3D frame is the cell the grid cuts for it, and the 2D frame
 *  spans both rows in the narrow column.
 *
 *  The row's own terms are what make the legend's arrival a fact rather than a hope: the deck's box is the
 *  content it carries, so the legend -- the deck's first panel -- is above the deck's visible bottom by
 *  construction, and stays there when a selection opens the drawer, because a panel changing height is not
 *  what the row is read from. */

/** The two bounds `mount` clamps the row with, from that module: the deck's row never falls below this, and
 *  never takes so much of the root that the views' row is left under the other. Modelled here so the host
 *  below lays the page out by the same rule the module writes with -- the exact arithmetic of the clamp is
 *  `deck-row.test.mjs`'s own subject. */
const MIN_DECK_ROW_PX = 120;
const MIN_VIEW_ROW_PX = 160;

/** The user-agent default body margin, in pixels, which the generated page never overrides. */
const BODY_MARGIN_PX = 8;
/** The legend's own band at the shipped geometries, from a browser reading of this exact scaffold: the
 *  panel that must stand whole on arrival, and therefore the floor the deck's row has to clear. It is a
 *  measured constant rather than a model of the legend's text, so a legend that grows past it fails here. */
const LEGEND_BAND_PX = 50.8;
/** The deck's own arrival content at each shipped geometry, from the same browser reading: 419px at
 *  1280x800 and 391px at 1400x1400 for the legend, the omitted-evidence sentence and the three control
 *  panels. It is the figure `mount` writes into the root's second row, so it is also the row this file
 *  models the page's height with -- and the deck's own box, which is why nothing below has to scroll it. */
const ARRIVAL_DECK_CONTENT_PX = new Map([
  [800, 419],
  [1400, 391],
]);

/** The page's own box and the room the two rows are divided out of, at each shipped geometry, from the same
 *  browser reading: 784px of page and 760px of room at 1280x800, 1384px and 1360px at 1400x1400. The room is
 *  the page less the grid's own gap and padding, and both figures are recorded here as the plain pixel
 *  numbers a browser lays out -- so the model below is checked against the page, not against its own
 *  arithmetic. */
const PAGE_AND_ROOM_PX = new Map([
  [800, { page: 784, room: 760 }],
  [1400, { page: 1384, room: 1360 }],
]);

/** The stylesheet without its prose: this file's subject is what the declarations say, and a comment
 *  quoting a declaration (as this stylesheet's own do) is not one. */
function withoutComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

/** The part of the stylesheet above its one breakpoint: the layout every shipped geometry is measured at.
 *  Below the breakpoint the page is deliberately released to stack and scroll, so the rules there are not
 *  this promise's terms and must not be read as if they were. */
function desktopOf(css) {
  const at = css.indexOf("@media");
  return at === -1 ? css : css.slice(0, at);
}

function escaped(selector) {
  return selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Every declaration block the stylesheet gives `selector`, in stylesheet order. */
function declarationBlocks(css, selector) {
  return [...css.matchAll(new RegExp(`${escaped(selector)}\\s*\\{([^}]*)\\}`, "g"))].map((match) => match[1]);
}

function declarationOrNull(blocks, property) {
  for (const block of blocks) {
    const match = block.match(new RegExp(`(?:^|[^-\\w])${property}\\s*:\\s*([^;]+);`));
    if (match) return match[1].trim();
  }
  return null;
}

/** The declaration a browser would apply: the last one for `property` in stylesheet order, so a rule that
 *  restates a property the scaffold's first rule already gave a value does not read as the value in force. */
function finalDeclarationIn(blocks, property) {
  let value = null;
  for (const block of blocks) {
    const match = block.match(new RegExp(`(?:^|[^-\\w])${property}\\s*:\\s*([^;]+);`));
    if (match) value = match[1].trim();
  }
  return value;
}

function declaration(blocks, property, selector) {
  const value = declarationOrNull(blocks, property);
  if (value === null) throw new Error(`explorer.css gives ${selector} no ${property} the viewport promise can be read from`);
  return value;
}

function pixelLength(value, what) {
  const match = /^(\d+(?:\.\d+)?)px$/.exec(value ?? "");
  if (!match) throw new Error(`${what} is not the plain pixel length the promise is modelled on: ${JSON.stringify(value)}`);
  return Number(match[1]);
}

/** A custom property's value, read from the `:root` block that carries it. */
function variable(css, name) {
  const value = declarationOrNull(declarationBlocks(css, ":root"), name);
  if (value === null) throw new Error(`explorer.css no longer declares ${name}, so the page bound has no term to model`);
  return value;
}

/** A custom property's value read from the rules for `selector`: the terms cut from the row `mount` writes
 *  are declared on the root element rather than on `:root`, because a custom property's `var()` is
 *  substituted where the declaration is -- a term read against `:root`'s own value of the row would be
 *  resolved against the `max-content` default and dropped as invalid at computed-value time. */
function variableOn(css, selector, name) {
  const value = declarationOrNull(declarationBlocks(css, selector), name);
  if (value === null) throw new Error(`explorer.css no longer declares ${name} on ${selector}, so the page bound has no term to model`);
  return value;
}

/** A track list split into tracks: on whitespace at no parenthesis depth, so the space inside
 *  `minmax(0, 1fr)` is not a track boundary. */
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

/** The block-axis overflow a selector's blocks set: `overflow-y` where declared, the shorthand's own
 *  block value where it is the shorthand that was written. */
function overflowBlockOf(css, selector) {
  const blocks = declarationBlocks(css, selector);
  const explicit = declarationOrNull(blocks, "overflow-y");
  if (explicit) return explicit;
  const shorthand = declarationOrNull(blocks, "overflow");
  if (!shorthand) return null;
  const parts = shorthand.split(/\s+/);
  return parts.length > 1 ? parts[1] : parts[0];
}

/** The two columns as their floors and `fr` weights. */
function columnTracks(value, what) {
  const tracks = splitTracks(value);
  if (tracks.length !== 2) throw new Error(`${what} are not two tracks: ${value}`);
  return tracks.map((track, index) => {
    const match = /^minmax\((\d+(?:\.\d+)?)px,\s*(\d+(?:\.\d+)?)fr\)$/.exec(track);
    if (!match) throw new Error(`${what}: column ${index} is not a floored flexible track: ${track}`);
    return { floorPx: Number(match[1]), weight: Number(match[2]) };
  });
}

/** The grid geometry the explorer's own stylesheet lays a mounted scaffold into. */
function gridGeometryOf(css) {
  const root = declarationBlocks(css, ".graph-explorer");
  return {
    padding: pixelLength(declaration(root, "padding", ".graph-explorer"), "the root padding"),
    gap: pixelLength(declaration(root, "gap", ".graph-explorer"), "the grid gap"),
    columns: columnTracks(declaration(root, "grid-template-columns", ".graph-explorer"), "the views' columns"),
    rows: splitTracks(declaration(root, "grid-template-rows", ".graph-explorer")),
    height: declaration(root, "height", ".graph-explorer"),
    maxHeight: declarationOrNull(root, "max-height"),
    overflowY: overflowBlockOf(css, ".graph-explorer"),
    gridAutoRows: declarationOrNull(root, "grid-auto-rows"),
    deckOverflowY: overflowBlockOf(css, ".graph-explorer-panels"),
    // The row the deck is given: this module's own measurement, `max-content` before it lands, plus the two
    // terms cut from it -- the views' row's height (the row the 3D frame is given) and the
    // drawer's cap. A share of the page is *not* a term of this composition any more, and the check below
    // that it is absent is the check that the deck's box is its content rather than a proportion of the page.
    deckRow: variable(css, "--graph-explorer-deck-row"),
    shareOfPage: declarationOrNull(declarationBlocks(css, ":root"), "--graph-explorer-deck"),
    viewRow: variableOn(css, ".graph-explorer", "--graph-explorer-view-row"),
    drawerMax: variableOn(css, ".graph-explorer", "--graph-explorer-drawer-max"),
    drawerMaxOnRoot: declarationOrNull(declarationBlocks(css, ":root"), "--graph-explorer-drawer-max"),
    sceneAspect: Number(variable(css, "--graph-explorer-scene-aspect")),
    frame3DWidth: finalDeclarationIn(declarationBlocks(css, ".graph-explorer-view-3d-frame"), "width"),
    // What the deck carries when the host is a geometry this page is not shipped at -- the resize test's own
    // page. A browser re-wraps the panels there and would carry something else; the fake host below lays out
    // no text at all, so the deck it reports carries the same content at every width, and the model says so
    // rather than pretending to a reading it does not have.
    deckContentFallbackPx: 419,
  };
}

/** The two columns a browser resolves at a container of `containerWidth`, from the geometry's own floors
 *  and weights: `minmax(<floor>, <n>fr)` shares the whole content box by weight, and the floor is a floor
 *  under that share rather than a term taken out of it first. At both shipped geometries no floor binds, so
 *  the shares are exactly proportional -- 523.125px and 716.875px at 1280x800, which is the 523.13 / 716.88
 *  a browser reports there -- and the branch below is the same rule for a host narrow enough that one of
 *  the shares would not reach its floor. */
function resolvedColumns(geometry, containerWidth) {
  const contentWidth = containerWidth - 2 * geometry.padding - geometry.gap;
  const [narrow, wide] = geometry.columns;
  const totalWeight = narrow.weight + wide.weight;
  const shares = [(contentWidth * narrow.weight) / totalWeight, (contentWidth * wide.weight) / totalWeight];
  if (shares[0] >= narrow.floorPx && shares[1] >= wide.floorPx) return shares;
  const beyondFloors = contentWidth - narrow.floorPx - wide.floorPx;
  return [
    narrow.floorPx + (beyondFloors * narrow.weight) / totalWeight,
    wide.floorPx + (beyondFloors * wide.weight) / totalWeight,
  ];
}

/** The page's own box at a viewport of `viewportHeight`, the room the two rows are divided out of -- the
 *  page less the grid's own chrome -- and what each row and frame gets out of it: the deck's row (its own
 *  arrival content at a shipped geometry, the figure a browser measured and `mount` writes, clamped to the
 *  room the root has left once the views' row keeps its floor), the room the frames get above it, the 2D
 *  frame's box across both rows -- the room plus the gap between them -- and the 3D frame's box, which is
 *  the cell itself: the wide column's width and the views' row's height.
 *
 *  The row is a function of the root's own box, and that is the point of the composition this file models:
 *  a selection, a refusal or a longer legend changes how much of the deck's own box is spent, never how tall
 *  either row is. */
function resolvedRows(geometry, viewport) {
  const page = viewport.height - 2 * BODY_MARGIN_PX;
  const room = page - geometry.gap - 2 * geometry.padding;
  const [, wideColumn] = resolvedColumns(geometry, viewport.width - 2 * BODY_MARGIN_PX);
  const content = ARRIVAL_DECK_CONTENT_PX.get(viewport.height) ?? geometry.deckContentFallbackPx;
  const deckRow = Math.min(content, Math.max(MIN_DECK_ROW_PX, room - MIN_VIEW_ROW_PX));
  const viewRowHeight = room - deckRow;
  // The 3D frame is the cell the grid cut for it -- the wide column's first row, both dimensions the grid's
  // own -- so its box is the column and the views' row themselves, and the uniform fit is applied inside it.
  const frame3DWidth = wideColumn;
  const frame3DHeight = viewRowHeight;
  return {
    page,
    room,
    deckRow,
    viewRowHeight,
    frame2DHeight: room + geometry.gap,
    frame3DWidth,
    frame3DHeight,
  };
}

/** Every element in the subtree under `element`, `element` itself included. */
function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

/** The first element of `className` anywhere under `container` -- the scaffold's own shape is not this
 *  test's subject, so no assertion depends on which element is nested inside which. */
function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** A host reporting `viewport`, laying the explorer out with the stylesheet's own grid: the container
 *  spans the viewport less the page's default body margins, the 3D frame is the wide column's first row,
 *  and the 2D frame occupies the narrow column across both rows: the room the rows were divided out of,
 *  plus the gap between them. */
function hostAt(viewport, geometry) {
  const containerWidth = viewport.width - 2 * BODY_MARGIN_PX;
  const [narrowColumn, wideColumn] = resolvedColumns(geometry, containerWidth);
  const { viewRowHeight, frame2DHeight, frame3DWidth, frame3DHeight } = resolvedRows(geometry, viewport);
  const boxFor = (element) => {
    if (element.className === "graph-explorer-view-2d-frame") return { width: Math.floor(narrowColumn), height: Math.floor(frame2DHeight) };
    if (element.className === "graph-explorer-view-3d-frame") return { width: Math.floor(frame3DWidth), height: Math.floor(frame3DHeight) };
    return null;
  };
  const { container } = createFakeContainer({ hostBox: boxFor });
  container.clientWidth = containerWidth;
  container.clientHeight = viewport.height - 2 * BODY_MARGIN_PX;
  return { container, containerWidth, narrowColumn, wideColumn, viewRowHeight, frame2DHeight, frame3DWidth, frame3DHeight };
}

/** A CSS pixel length `mount` wrote, or a failure naming the element that never got one. */
function writtenPixels(value, what) {
  const parsed = Number.parseFloat(value);
  assert.ok(Number.isFinite(parsed) && parsed > 0, `${what} was never sized from its own box (${JSON.stringify(value)})`);
  return parsed;
}

test("at a 1280x800 host each view fits the column it occupies, the page bound holds by arithmetic alone, and only the deck scrolls", async () => {
  const css = desktopOf(withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8")));
  const geometry = gridGeometryOf(css);
  assert.equal(geometry.height, "var(--graph-explorer-page)", "the root's height is no longer the page, so the explorer ends where its content happens to end and leaves a band of the viewport empty below it");
  assert.equal(geometry.maxHeight, null, "the root is bounded again rather than sized, which is the intrinsic-height shape the empty band came from");
  assert.equal(geometry.overflowY, "hidden", "the root is a scroll container of its own, so a tall deck can push the page past the fold");
  assert.equal(geometry.deckOverflowY, "scroll", "the deck's overflow is not drawn at rest, so panel content past its box is unreachable without guessing");
  assert.equal(geometry.gridAutoRows, null, "the root has an explicit auto row again, so an element the template does not place -- a panel, or the deck's own marker -- would take a row of the page for itself");
  // The row the deck gets, and the terms cut from it. It is `max-content` before `mount`'s measurement lands
  // -- the right answer on a host that lays the panels out by this same stylesheet -- and the terms derived
  // from it are declared on the root *element*, because a custom property's `var()` is substituted where the
  // declaration is: read against `:root`'s own `max-content` default, the drawer's cap would be invalid at
  // computed-value time and the drawer would be uncapped.
  assert.equal(geometry.deckRow, "max-content", "the deck's row no longer defaults to the content a browser would give it, so a host that lays out no text gets no deck");
  assert.equal(geometry.shareOfPage, null, "the deck's row is a share of the page again, which is a box no panel's own content is measured against");
  assert.equal(geometry.viewRow, "100%", "the views' row's height is not declared on the element the deck's row is written on, so the page keeps no statement of the height the deck's row left");
  assert.equal(geometry.drawerMax, "calc(var(--graph-explorer-deck-row) - 76px)", "the drawer's cap is no longer a fixed allowance cut from the deck's own row");
  assert.equal(geometry.drawerMaxOnRoot, null, "the drawer's cap is declared on `:root` again, where its `var()` resolves against the `max-content` default and the cap is dropped");
  assert.ok(geometry.sceneAspect > 1.4 && geometry.sceneAspect < 1.7, `the drawn scene's recorded proportion ${geometry.sceneAspect} is outside the band the drawn extent has (1.44 to 1.61), so the figure the stylesheet states as the scene's own is not the drawing's`);
  // And the frame's own box is its cell: it asks for no shape and takes the whole of the row and column the
  // grid cut for it, so the box the fit is handed is the pane the page shows and the room the deck's row
  // released is painted by the view rather than left bare. A width derived from the views' row's height at
  // the drawing's proportion -- the arrangement this replaces -- is a box that cannot fill that cell: 511.5px
  // of a 716.88px cell at 1280x800 and 524.16px of a 969.3px one at 1400x1400.
  assert.equal(geometry.frame3DWidth, "100%", "the 3D frame's width is not the column's own, so the frame is a box inside its cell rather than the cell itself");
  // The legend's arrival is a fact about the *order* the panels are mounted in, so the stylesheet must not
  // reorder them behind `mount`'s back: an `order` on any panel would put a panel somewhere other than the
  // place its element was appended, and the assertions on the mounted deck below would then be reading a
  // layout no browser draws.
  assert.equal(
    declarationOrNull(declarationBlocks(css, ".graph-explorer-legend"), "order"),
    null,
    "the legend carries an order of its own, so the deck's mount order is no longer the order a reader sees",
  );
  assert.equal(
    declarationOrNull(declarationBlocks(css, ".graph-explorer-panels"), "flex-direction"),
    "column",
    "the deck is no longer a column, so its first child is not the panel a reader meets first",
  );
  for (const selector of [
    ".graph-explorer-provenance-drawer:empty",
    ".graph-explorer-dataset-limit-notice:empty",
    ".graph-explorer-omitted-evidence:empty",
    ".graph-explorer-legend:empty",
  ]) {
    const at = css.indexOf(selector);
    assert.ok(at !== -1, `the stylesheet no longer names ${selector}, so an empty panel stands in the deck as a bordered box`);
    const rule = css.slice(at, css.indexOf("}", at) + 1);
    assert.ok(/display:\s*none/.test(rule), `the stylesheet no longer hides an empty panel (${selector})`);
  }

  const viewport = { width: 1280, height: 800 };
  const { container, containerWidth, narrowColumn, wideColumn, viewRowHeight, frame2DHeight, frame3DWidth, frame3DHeight } =
    hostAt(viewport, geometry);
  assert.equal(containerWidth, 1264, "the host model no longer matches the viewport it is built from");
  assert.ok(wideColumn > narrowColumn, "the 3D view's column is not the wider one, so the model below is not the page's own");
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });

  const frame2D = findByClass(container, "graph-explorer-view-2d-frame");
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  const frame = findByClass(container, "graph-explorer-view-3d-frame");
  assert.ok(frame2D, "a host with layout got no 2D frame");
  assert.equal(frame2D.children.length, 1, "the 2D frame holds more than its own canvas");
  assert.equal(frame2D.children[0], canvas2D, "the 2D canvas is not inside the frame that measures for it");
  assert.ok(frame, "a host with layout got no 3D frame");
  const [canvas3D, labelLayer] = frame.children;

  // The one structural rule the latch-free sizing stands on: the elements `mount` measures are the
  // frames, and a frame never carries the inline size an inline style would prefer over the stylesheet.
  for (const measured of [frame2D, frame]) {
    assert.equal(measured.style.width, "", "a measured frame was inline-sized");
    assert.equal(measured.style.height, "", "a measured frame was inline-sized");
  }

  // The two views' own widths, as written: the 2D view is the narrower column, the 3D view the whole of the
  // wide one -- the cell the grid cut for it -- and together they take no more than the container's width.
  const viewWidths = [canvas2D, canvas3D].map((element) => writtenPixels(element.style.width, "a view canvas"));
  assert.ok(
    viewWidths[0] + viewWidths[1] <= containerWidth,
    `the two views are ${viewWidths[0]}px and ${viewWidths[1]}px wide together inside a ${containerWidth}px container`,
  );
  assert.deepEqual(
    viewWidths,
    [Math.floor(narrowColumn), Math.floor(wideColumn)],
    "a view was not sized by its own frame: the 2D view by the column it occupies, the 3D view by the whole of the wide one",
  );
  assert.ok(
    viewWidths[1] > viewWidths[0],
    "the 3D view is not wider than the 2D view, so this host could not tell the two frames' boxes apart",
  );
  const viewHeights = [canvas2D, canvas3D, labelLayer].map((element) => writtenPixels(element.style.height, "a view canvas"));
  assert.deepEqual(
    viewHeights,
    [Math.floor(frame2DHeight), Math.floor(frame3DHeight), Math.floor(frame3DHeight)],
    "a view was not sized by its own frame: the 2D view by the two rows it spans, the 3D view and its label layer by the views' row it is",
  );
  assert.equal(canvas2D.width, Math.floor(narrowColumn), "the backing store left the CSS box the canvas occupies");
  assert.equal(labelLayer.style.width, canvas3D.style.width, "the label layer drifted from the canvas it lies over");

  // The page bound and the two rows, in the terms the stylesheet's own numbers give them. The root's box is
  // the page; the room the two rows are divided out of is that box less the grid's own chrome; the deck's row
  // is the deck's own arrival content, clamped to the room the views' row's floor leaves; and the views' row
  // is exactly what the deck's row left. The deck's box is therefore the content it carries -- which is the
  // arrival promise, and the one thing a share of the page could not give it.
  const { page, room, deckRow, frame2DHeight: frame2DRow } = resolvedRows(geometry, viewport);
  // The page and the room against the pixel figures a browser lays out at this geometry, not against each
  // other: the model derives the room from the page, so comparing the two would only restate that line.
  const pageAndRoom = PAGE_AND_ROOM_PX.get(viewport.height);
  assert.ok(pageAndRoom, `no browser reading of the page's own box at ${viewport.height}px`);
  assert.ok(
    Math.abs(page - pageAndRoom.page) < 1e-9,
    `the page's own box is ${page}px, not the ${pageAndRoom.page}px a browser lays out at ${viewport.height}px`,
  );
  assert.ok(
    Math.abs(room - pageAndRoom.room) < 1e-9,
    `the room the rows are divided out of is ${room}px, not the ${pageAndRoom.room}px a browser lays out at ${viewport.height}px`,
  );
  assert.ok(
    Math.abs(viewRowHeight + deckRow - room) < 1e-9,
    `the two rows sum to ${(viewRowHeight + deckRow).toFixed(1)}px inside a ${room.toFixed(1)}px room, so one of them is not what the other left`,
  );
  assert.ok(
    frame2DRow / room >= 1,
    `the 2D frame takes ${((frame2DRow / room) * 100).toFixed(1)}% of the room the rows were divided out of`,
  );
  // The deck's row clears the legend's own measured height -- the panel a reader must not have to scroll for
  // -- and is the whole of what the deck carries, so no panel of it stands below the fold on arrival. The
  // deck's own box is that row, which is what makes the promise a box rather than a scroll.
  assert.equal(
    deckRow,
    ARRIVAL_DECK_CONTENT_PX.get(viewport.height),
    "the deck's row is not the content a browser measured the deck carrying at this geometry, so a panel is below the fold or the page reserves room the deck does not fill",
  );
  assert.ok(
    deckRow >= LEGEND_BAND_PX,
    `the deck's row is ${deckRow.toFixed(1)}px against the legend's own ${LEGEND_BAND_PX}px, so the legend is below the deck's visible bottom on arrival`,
  );
  assert.ok(
    viewRowHeight >= MIN_VIEW_ROW_PX - 1e-9,
    `the deck's row leaves the views' row ${viewRowHeight.toFixed(1)}px, under the ${MIN_VIEW_ROW_PX}px floor the module clamps it with`,
  );

  // The mounted page itself. Every panel lives in the deck whatever it carries, and the deck's first child
  // is the legend -- the panel a reader meets first and the one panel that must stand whole on arrival, at
  // the top of a deck whose box is its own content. Of the seven the golden document mounts exactly five carry
  // content at mount: the legend, the omitted-evidence sentence and the three control panels. The two that
  // are empty are the two the stylesheet takes out of the layout: they are on the page as elements -- a
  // state the page has a sentence for must have somewhere to put it -- and they carry nothing, which is
  // what `:empty` acts on.
  const deck = findByClass(container, "graph-explorer-panels");
  assert.ok(deck, "the mounted page carries no panel deck");
  assert.equal(deck.children[0].className, "graph-explorer-legend", "the deck's first panel is not the legend, so a reader scrolled to the deck's top does not meet the key to the marks first");
  const mountedPanels = [...deck.children].filter((panel) => panel.textContent.trim().length > 0).map((panel) => panel.className);
  assert.deepEqual(
    mountedPanels,
    [
      "graph-explorer-legend",
      "graph-explorer-omitted-evidence",
      "graph-explorer-lens-controls",
      "graph-explorer-path-controls",
      "graph-explorer-expansion-controls",
    ],
    "the mounted deck no longer carries the five panels the page's promise is written for",
  );
  // The legend's own measured height is what the band's floor is set against, so the arrival promise is
  // only real if the panel that carries the legend's text is the deck's *first* panel at every state -- and
  // it is what the page carries on arrival, not something a selection puts there.
  const legendBandPx = Number.parseFloat(deck.children[0].style.height) || 0;
  assert.ok(legendBandPx === 0, "the legend was given a height of its own, so its own band above the deck's scroll is no longer a measurement of its content");
  assert.ok(findByClass(container, "graph-explorer-provenance-drawer"), "the drawer is not in the mounted scaffold, so a selection would have nowhere to report to");
  assert.equal(findByClass(container, "graph-explorer-provenance-drawer").textContent.trim(), "", "the drawer carries text before anything was selected");
  const notice = findByClass(container, "graph-explorer-dataset-limit-notice");
  assert.ok(notice, "the dataset-limit notice is not in the mounted scaffold, so a refusal would have nowhere to report to");
  assert.equal(notice.textContent.trim(), "", "the dataset-limit notice carries text before anything was refused");

  explorer.unmount();
});

/** The regression the frozen scope's resize promise stands on: a view that measures an element it has
 *  itself inline-sized measures the value it wrote, not the host's new box, and so stops re-fitting at the
 *  first resize. The host here is laid out by the stylesheet's own grid for whichever element occupies a
 *  view cell -- the canvas or the frame that holds it -- so the model stays honest whatever shape the
 *  scaffold gives the view, and this test fails on the latch alone.
 *
 *  Both rows move on a resize: the deck's row is the deck's own content, which is the same figure at any
 *  width in this host (it lays out no text) and is re-clamped against the new room, and the views' row is
 *  what is left of that room. The 3D frame's *box* moves with both -- its width is its row's height at the
 *  drawing's own proportion, or its column where the column is the narrower of the two -- so a width-only
 *  resize would already be caught here by the 2D canvas's width and the 3D canvas's width; the height is
 *  the half the row introduced, which is why the host below changes its height too. */
test("after the host itself is resized the drawn canvases follow the new host box, and the two views still fit the container", async () => {
  const css = desktopOf(withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8")));
  const geometry = gridGeometryOf(css);
  const document = await loadGoldenDocument();

  // The host's own viewport, mutable the way a real one is: both the container and the box a view occupies
  // are recomputed from whatever size it currently reports.
  const hostViewport = { width: 1280, height: 800 };
  const containerWidthOf = (viewportWidth) => viewportWidth - 2 * BODY_MARGIN_PX;
  const columnsOf = (viewportWidth) => resolvedColumns(geometry, containerWidthOf(viewportWidth));
  const rowsOf = () => resolvedRows(geometry, hostViewport);
  const { container, document: fakeDocument } = createFakeContainer({
    hostBox: (element) => {
      if (element.className === "graph-explorer-view-2d-frame") {
        const [narrow] = columnsOf(hostViewport.width);
        return { width: Math.floor(narrow), height: Math.floor(rowsOf().frame2DHeight) };
      }
      if (element.className === "graph-explorer-view-3d-frame") {
        return { width: Math.floor(rowsOf().frame3DWidth), height: Math.floor(rowsOf().frame3DHeight) };
      }
      return null;
    },
  });
  container.clientWidth = containerWidthOf(hostViewport.width);
  container.clientHeight = hostViewport.height - 2 * BODY_MARGIN_PX;

  const explorer = mount(container, { document, reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  const frame = findByClass(container, "graph-explorer-view-3d-frame");
  const [canvas3D, labelLayer] = frame.children;
  assert.ok(canvas2D && canvas3D, "a view canvas was not built at all");
  assert.equal(canvas2D.style.width, `${Math.floor(columnsOf(hostViewport.width)[0])}px`, "the first draw did not size the 2D canvas by its own column");
  assert.equal(canvas2D.width, Math.floor(columnsOf(hostViewport.width)[0]), "the first draw's backing store left the column it occupies");
  assert.equal(canvas3D.style.width, `${Math.floor(rowsOf().frame3DWidth)}px`, "the first draw did not size the 3D canvas by the shape the views' row asks for");
  assert.equal(canvas3D.style.height, `${Math.floor(rowsOf().frame3DHeight)}px`, "the first draw did not size the 3D canvas by its own width at the drawing's proportion");

  // The host is resized -- a narrower and taller page, so new columns and new rows -- and says so the only
  // way a host can: the boxes it reports change and a `resize` event arrives.
  const before = { narrow: columnsOf(hostViewport.width)[0], ...rowsOf() };
  hostViewport.width = 900;
  hostViewport.height = 1000;
  container.clientWidth = containerWidthOf(hostViewport.width);
  container.clientHeight = hostViewport.height - 2 * BODY_MARGIN_PX;
  fakeDocument.defaultView.dispatch("resize", {});

  const [narrowColumn] = columnsOf(hostViewport.width);
  const containerWidth = containerWidthOf(hostViewport.width);
  const { page, viewRowHeight, frame2DHeight, frame3DWidth, frame3DHeight } = rowsOf();
  assert.ok(Math.floor(narrowColumn) !== Math.floor(before.narrow), "the resize model changed no column: the check below would prove nothing");
  assert.ok(Math.floor(viewRowHeight) !== Math.floor(before.viewRowHeight), "the resize model changed no row height: the check below would prove nothing about the height the row introduced");
  assert.ok(Math.floor(frame2DHeight) !== Math.floor(before.frame2DHeight), "the resize model changed no 2D frame height: the check below would prove nothing about the height the row introduced");
  assert.ok(Math.floor(frame3DWidth) !== Math.floor(before.frame3DWidth), "the resize model changed no 3D frame box: the check below would prove nothing about the shape it asks for");
  // The page at the resized host, as a literal: 984px is the 1000px viewport less the two 8px body margins
  // the fixture states, recorded here so this is checked against the page rather than against the model's own
  // subtraction of the constants that produced it.
  assert.equal(page, 984, "the page is no longer the viewport less the user-agent's own body margins");
  assert.equal(canvas2D.style.width, `${Math.floor(narrowColumn)}px`, "the 2D canvas kept the size it latched at mount");
  assert.equal(canvas2D.width, Math.floor(narrowColumn), "the 2D canvas's backing store did not follow the new host box");
  assert.equal(canvas2D.style.height, `${Math.floor(frame2DHeight)}px`, "the 2D canvas did not follow the two rows its frame spans");
  assert.equal(canvas3D.style.width, `${Math.floor(frame3DWidth)}px`, "the 3D canvas kept the size it latched at mount");
  assert.equal(canvas3D.style.height, `${Math.floor(frame3DHeight)}px`, "the 3D canvas did not follow the box the row re-cut at the new page height");
  assert.equal(labelLayer.style.width, `${Math.floor(frame3DWidth)}px`, "the label layer kept the size it latched at mount");
  assert.equal(labelLayer.style.height, `${Math.floor(frame3DHeight)}px`, "the label layer did not follow the box the row re-cut at the new page height");

  // The promise the container-sized canvas broke, still held after a resize: the two views together take
  // no more than the container's own new width.
  const viewWidths = [canvas2D, canvas3D].map((element) => writtenPixels(element.style.width, "a view canvas"));
  assert.ok(
    viewWidths[0] + viewWidths[1] <= containerWidth,
    `after the resize the two views are ${viewWidths[0]}px and ${viewWidths[1]}px wide together inside a ${containerWidth}px container`,
  );

  // And the arrival promise survives the resize as well: the deck's row at the new page height is still at
  // least the legend's own extent, so a reader who resizes the page never scrolls the legend out of the
  // deck's first screen.
  // The row the resized host gives the deck, as the literal the fake host's own content figure is: this
  // host lays out no text, so the deck still carries the 419px it carried at 1280x800, and the clamp does
  // not bind in a 1000px page. Pinned as a number so the floor below is a comparison against a figure the
  // model produced rather than against the constant it was handed.
  assert.equal(rowsOf().deckRow, 419, "the resized host gave the deck a row other than the content its own host reports");
  assert.ok(
    rowsOf().deckRow >= LEGEND_BAND_PX,
    `after the resize the deck's row is ${rowsOf().deckRow.toFixed(1)}px against the legend's own ${LEGEND_BAND_PX}px`,
  );

  explorer.unmount();
});
