/** The panel column's row is the deck's own content, measured in the box the page stands in -- and the two
 *  things that measurement must leave out are the drawer a selection opens and the selection's own effect
 *  on the panels that stay.
 *
 *  Four arrangements of the page's height stood before this one, and each failed in the direction the
 *  others overcorrected. A row sized by its content let the drawer take its height *from the views*: the
 *  first selection grew the column and shrank both frames. A row given a definite budget no panel could
 *  re-cut kept the frames still, but it was a reservation: at 1400x1400 it held 574.55px for 309.71px of
 *  panels and 264.8px of the page stood empty below the views. A row cut to the 3D frame's own shape made
 *  the root's height intrinsic, so 582.89px of that viewport stood empty below the explorer. And a row made
 *  a share of the page -- `clamp(200px, 40% of the page, 380px)` -- was the reservation again in smaller
 *  clothes: 313.6px at 1280x800 against 419px of panels, so the expansion controls stood below the deck's
 *  visible bottom on arrival and a reader had to scroll a column that had room for them.
 *
 *  The rule in force is the measurement itself, written by `mount` and read by the stylesheet. The deck's own
 *  `scrollHeight` is what the panels need -- the same figure the scroll marker is painted from -- and the
 *  row is that figure with the drawer's box and the one gap it stands in taken back out, rounded up so a
 *  fraction of a pixel of rounding can never be a deck that overflows by it, and bounded by the room the
 *  root has left once the views' row keeps a floor. Beside it `mount` writes how tall the views' row came
 *  out, which is the rest of the root's rows. A page with no selection is therefore a
 *  deck whose box *is* its content: every panel the document carries stands whole, and there is nothing for
 *  the marker to report. A page with a selection is the same row with a capped drawer open inside it, which
 *  is the deck's own scroll -- and the marker's -- rather than a bite taken out of the frames above.
 *
 *  The measurement is taken in a *box* -- the root's own, whose width re-wraps the panels and whose height
 *  decides what is left for them -- and re-taken when that box changes, never merely because a draw
 *  happened. That is the second half of the rule and the half a selection depends on: the drawer stands
 *  438.59px tall and one control panel's own hint line goes as the selection arrives, so a row re-read on
 *  every draw would move by 17.39px on the first selection and re-fit both frames with it.
 *
 *  This file pins both halves a Node host can check. The stylesheet half is that the second row is one term
 *  (`minmax(0, var(--graph-explorer-deck-row))`, with `max-content` as the value a browser uses before the
 *  measurement lands), that no share of the page is left in it, that the drawer's cap and the view row's own
 *  figure are declared on the element `mount` writes the row to (a custom property is substituted where it
 *  is *declared*, so a term cut from a written value has to be declared where that value lands), and that
 *  the 3D frame's width is derived from the view row rather than from its column. The `mount` half is what
 *  `applyDeckRow` writes: a fake host states the deck's own numbers -- this double has no layout engine, so
 *  a test of a measurement has to state what is measured -- and the figures written back are read off the
 *  root's own style. */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { mount } from "graph-explorer/src/mount.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const DECK_ROW_VARIABLE = "--graph-explorer-deck-row";
const VIEW_ROW_VARIABLE = "--graph-explorer-view-row";
/** What the deck carries on arrival at 1280x800, from a browser reading of this exact scaffold: the legend,
 *  the omitted-evidence sentence and the three control panels. It is the row the page must arrive at, and
 *  the figure every assertion below is stated against. */
const ARRIVAL_DECK_CONTENT_PX = 419;
/** A selected node's drawer, from the same reading: 438.59px of definition list, longer than the whole row
 *  the rest of the deck measures. */
const DRAWER_NATURAL_HEIGHT_PX = 438.59;
/** What one control panel's own hint line costs the deck when a selection takes it away: the difference a
 *  row re-read on every draw would move the frames by. */
const SELECTION_PANEL_DELTA_PX = 17.39;
/** The gap the deck's own column puts between its panels, as the stylesheet resolves it. */
const DECK_GAP_PX = 8;
/** The root's own chrome -- its grid gap and padding -- the floor the views' row keeps, and the floor the
 *  deck's own row keeps, all as the stylesheet and `mount` state them. */
const ROOT_CHROME_PX = 24;
const MIN_VIEW_ROW_PX = 160;
const MIN_DECK_ROW_PX = 120;
/** A node this document carries: the one the other browser-free checks select. */
const SEED_ID = "hm.primitive.yijing.trigrams.qian";
/** The root's own box at 1280x800: the container's 1264px less the root's padding, 784px tall. */
const ROOT_WIDTH_PX = 1264;
const ROOT_HEIGHT_PX = 784;

/** The stylesheet without its prose: what its declarations say is the subject, and a comment quoting a
 *  declaration (as this stylesheet's own do) is not one. */
function withoutComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

/** The stylesheet above its one breakpoint: below it the page is deliberately released -- the rows are
 *  stacked rows of fixed height and neither the deck nor the drawer scrolls -- so a rule read from there
 *  would describe a layout the page does not use at 1280x800 or 1400x1400. */
function desktopOf(css) {
  const at = css.indexOf("@media");
  return at === -1 ? css : css.slice(0, at);
}

/** Every rule in `css` whose own selector list names `selector`, in stylesheet order. */
function rulesFor(css, selector) {
  const rules = [];
  for (const match of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selectors = match[1].split(",").map((candidate) => candidate.trim());
    if (selectors.includes(selector)) rules.push(match[2]);
  }
  return rules;
}

/** The value `rules` give `property`, from the first rule that carries it: a whole property name, so
 *  `height` never answers for `max-height`. */
function declarationIn(rules, property) {
  for (const rule of rules) {
    const match = rule.match(new RegExp(`(?:^|[^-\\w])${property}\\s*:\\s*([^;]+);`));
    if (match) return match[1].trim();
  }
  return null;
}

/** The value the *cascade* gives `property`: the last rule in stylesheet order that carries it, which is
 *  the one that wins among rules of equal specificity. The frames share a rule of their own above the two
 *  that place them, so a check of what a frame's width resolves to has to read the last word on it. */
function finalDeclarationIn(rules, property) {
  for (let index = rules.length - 1; index >= 0; index -= 1) {
    const match = rules[index].match(new RegExp(`(?:^|[^-\\w])${property}\\s*:\\s*([^;]+);`));
    if (match) return match[1].trim();
  }
  return null;
}

/** A track list split into tracks: on whitespace at no parenthesis depth. */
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

/** A host with a laid-out page: the container reports its width so `mount` builds both frames, the root
 *  reports the box its panels are measured in, and the deck's own numbers are assigned by each test -- this
 *  double has no layout engine, and a check of a measurement should state what is being measured. The
 *  computed style answers with the stylesheet's own chrome, because the drawer's contribution is taken out
 *  of the deck's content through the gap the deck's column puts between its panels. */
function hosted() {
  const boxFor = (element) => {
    if (element.className === "graph-explorer-view-2d-frame") return { width: 523, height: 768 };
    if (element.className === "graph-explorer-view-3d-frame") return { width: 545, height: 341 };
    return null;
  };
  const { container, document: fakeDocument } = createFakeContainer({ hostBox: boxFor });
  const chrome = { rowGap: `${DECK_GAP_PX}px`, gap: `${DECK_GAP_PX}px`, paddingTop: "8px", paddingBottom: "8px" };
  fakeDocument.defaultView.getComputedStyle = () => chrome;
  container.clientWidth = 1264;
  container.clientHeight = 784;
  return { container, fakeDocument, chrome };
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** The pixel figure `root`'s own style carries under `name`, as `mount` wrote it. */
function writtenPx(root, name) {
  const value = root.style.getPropertyValue(name);
  const match = /^(\d+(?:\.\d+)?)px$/.exec(value);
  assert.ok(match, `the root carries no ${name} (${JSON.stringify(value)})`);
  return Number(match[1]);
}

/** States the deck's own content and box the way a browser would report them -- how tall the box is, and
 *  how tall what it holds is -- in the root box `pagePx` tall, and tells the page to re-measure, which is
 *  what a host does by resizing. The root's height is what a re-measure is keyed on, so a test that wants
 *  the row re-read states a *different* page. */
function stateDeck(fakeDocument, deck, root, { contentPx, boxPx, pagePx }) {
  deck.scrollHeight = contentPx;
  deck.clientHeight = boxPx;
  if (Number.isFinite(pagePx)) root.clientHeight = pagePx;
  fakeDocument.defaultView.dispatch("resize", {});
}

test("the deck's row is the deck's own measurement, and the terms cut from it are declared where it lands", async () => {
  const css = desktopOf(withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8")));
  const rootRule = rulesFor(css, ".graph-explorer");
  const tracks = splitTracks(declarationIn(rootRule, "grid-template-rows") ?? "");
  assert.equal(tracks.length, 2, "the root no longer carries exactly the two rows the composition stands on");

  // The second row is one term: a variable this module measures and writes, floored at zero so a host too
  // short for both rows gives way to the deck's own scroll rather than overrunning the page.
  const second = /^minmax\(0,\s*var\((--[\w-]+)\)\)$/.exec(tracks[1]);
  assert.ok(second, `the deck's row is not a floored single term: ${JSON.stringify(tracks[1])}`);
  assert.equal(second[1], DECK_ROW_VARIABLE, "the deck's row is cut from something other than the row this module measures");
  assert.match(tracks[0], /^minmax\(0,\s*1fr\)$/, "the views' row is not the room the deck's row left");

  // And that term's own default is `max-content`: what a browser gives the row before the measurement
  // lands, which is the right answer for a host that lays the panels out by this same stylesheet. A share of
  // the page here -- the arrangement this rule replaced -- would be a row that stops being the deck's
  // content the moment the measurement is missing, and would put the expansion controls back below the fold
  // at 1280x800.
  const declared = declarationIn(rulesFor(css, ":root"), DECK_ROW_VARIABLE);
  assert.equal(declared, "max-content", `the row's own default is ${JSON.stringify(declared)}, not the content a browser would give it`);
  assert.ok(
    !/(?:^|[^-\w])--graph-explorer-deck\s*:/.test(css),
    "a share of the page is still declared for the deck somewhere, so the row has two readings again",
  );

  // The two terms cut from that row are declared on the element the row is written to -- on `.graph-explorer`
  // and not on `:root`, because a custom property's `var()` is substituted where it is declared: a term
  // declared on `:root` would be substituted against the `max-content` default and inherit the *invalid*
  // result of `calc(max-content - 76px)` down to the panels, which is a drawer with no cap at all and a
  // selection whose drawer can only be reached by scrolling the deck past it.
  const element = declarationIn(rootRule, "--graph-explorer-drawer-max");
  const cap = /^calc\(var\((--[\w-]+)\)\s*-\s*(\d+(?:\.\d+)?)px\)$/.exec(element ?? "");
  assert.ok(cap, `the drawer's cap is not the row less a fixed allowance: ${JSON.stringify(element)}`);
  assert.equal(cap[1], DECK_ROW_VARIABLE, "the drawer's cap is cut from a length other than the row the deck is sized by");
  assert.equal(
    declarationIn(rulesFor(css, ":root"), "--graph-explorer-drawer-max"),
    null,
    "the drawer's cap is declared on `:root`, where the row is still `max-content` and the substitution has nothing to cut from",
  );
  assert.equal(
    declarationIn(rulesFor(css, ".graph-explorer-provenance-drawer"), "max-height"),
    "var(--graph-explorer-drawer-max)",
    "the drawer is not capped by the term cut from the deck's row",
  );
  assert.equal(
    declarationIn(rootRule, VIEW_ROW_VARIABLE),
    "100%",
    "the views' row's own figure is not declared on the element the deck's row is written to, so the page keeps no statement of the height the deck's row left",
  );

  // The 3D frame takes the whole of the cell that figure and the column describe -- width and height both
  // the cell's own, no shape asked for -- so the frame's box and its cell are the same box and the room the
  // deck's row released is painted by the pane rather than left as a band of the root. A frame sized to the
  // cloud's own proportion instead (the arrangement the row's ceiling replaced) cannot fill that cell: at
  // 1280x800 it stood 511.5px in a 716.88px cell and at 1400x1400 524.16px in a 969.3px one, leaving 7.07%
  // and 18.26% of the root as flat bed.
  const frame3D = rulesFor(css, ".graph-explorer-view-3d-frame");
  assert.equal(finalDeclarationIn(frame3D, "width"), "100%", "the 3D frame's width is not its column's, so the frame stands inside its cell rather than being it");
  assert.equal(finalDeclarationIn(frame3D, "height"), "100%", "the 3D frame's height is not its row's, so the room the deck's row released stands unpainted below the pane");
  assert.equal(finalDeclarationIn(frame3D, "aspect-ratio"), "auto", "the 3D frame asks for a shape of its own again, which is a box that cannot fill the cell it is laid in");
  assert.equal(finalDeclarationIn(frame3D, "max-height"), "100%", "the 3D frame is unbounded by the row it stands in, so it can stand taller than the space left for it");
  assert.equal(finalDeclarationIn(frame3D, "align-self"), "stretch", "the 3D frame is not stretched down its cell, so its box and its cell disagree");
  assert.equal(finalDeclarationIn(frame3D, "justify-self"), "stretch", "the 3D frame is not stretched across its cell, so the column's own width is left unpainted");

  // And the cell the frame fills is painted in the pane's own surface before the frame is laid in it, so a
  // frame that ever falls short of its cell shows that surface rather than the page's background.
  const bed = declarationIn(rulesFor(css, ".graph-explorer::before"), "background");
  assert.equal(bed, "var(--graph-explorer-surface-raised)", "the 3D pane's own cell is unpainted, so the room the frame does not take is read as bare background");
  assert.ok(DRAWER_NATURAL_HEIGHT_PX > ARRIVAL_DECK_CONTENT_PX, "the fixture's drawer no longer outgrows the deck's arrival content, so this check would prove nothing");
  assert.ok(SELECTION_PANEL_DELTA_PX > 0, "the fixture's selection no longer moves a panel, so this check would prove nothing");
});

test("mount writes the deck's content as the row in the box it measured, and a selection does not move it", async () => {
  const { container, fakeDocument } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const root = container.children[0];
    const deck = findByClass(container, "graph-explorer-panels");
    const drawer = findByClass(container, "graph-explorer-provenance-drawer");
    assert.ok(root && deck && drawer, "the mounted page is missing the root, the deck or the drawer this check measures");

    // On arrival the deck holds the legend, the omitted-evidence sentence and the three control panels, and
    // its box is the row it was given: the row written back is that content, to the pixel -- and the views'
    // row's own figure is the rest of the root's rows, which is the row the 3D frame is.
    root.clientWidth = ROOT_WIDTH_PX;
    stateDeck(fakeDocument, deck, root, { contentPx: ARRIVAL_DECK_CONTENT_PX, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: ROOT_HEIGHT_PX });
    assert.equal(writtenPx(root, DECK_ROW_VARIABLE), ARRIVAL_DECK_CONTENT_PX, "the deck's row is not the height its own panels carry");
    assert.equal(
      writtenPx(root, VIEW_ROW_VARIABLE),
      ROOT_HEIGHT_PX - ROOT_CHROME_PX - ARRIVAL_DECK_CONTENT_PX,
      "the views' row is not what the root's own rows had left of the deck's",
    );
    const deckMarker = root.children[3];
    assert.equal(
      deckMarker.getAttribute("data-overflow"),
      "false",
      "a deck whose box is its own content is marked as overflowing, so the marker reports a scroll a reader cannot make",
    );

    // A selection opens the drawer. It is a panel of the deck like any other, so the deck's content is now
    // the resting content plus the drawer and the gap above it -- and the row is still the resting content,
    // which is the whole of what keeps the frames above it still.
    assert.ok(explorer.select(SEED_ID).found, "the fixture no longer carries the node this check selects");
    drawer.width = 716;
    drawer.height = DRAWER_NATURAL_HEIGHT_PX;
    const withDrawerPx = ARRIVAL_DECK_CONTENT_PX + DECK_GAP_PX + DRAWER_NATURAL_HEIGHT_PX;
    stateDeck(fakeDocument, deck, root, { contentPx: withDrawerPx, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: ROOT_HEIGHT_PX });
    assert.equal(writtenPx(root, DECK_ROW_VARIABLE), ARRIVAL_DECK_CONTENT_PX, "a selection moved the deck's row, so the drawer took its height from the frames above it");
    assert.ok(
      withDrawerPx - writtenPx(root, DECK_ROW_VARIABLE) > 0,
      "the deck no longer overflows with a drawer open, so this check would prove nothing about what the row leaves out",
    );
    assert.equal(
      deckMarker.getAttribute("data-overflow"),
      "true",
      "the deck holds more than its box with a drawer open and is not marked, so the overflow is invisible at rest",
    );

    // The other half of the rule: a *panel* changing height is not a re-measure. The selection took one
    // control panel's own hint line with it, so the deck's resting content is 17.39px shorter than it was --
    // and the row, in the box it was measured in, is where it was. A row that followed this number would
    // re-fit both frames on the first click of a selection.
    stateDeck(fakeDocument, deck, root, {
      contentPx: ARRIVAL_DECK_CONTENT_PX - SELECTION_PANEL_DELTA_PX,
      boxPx: ARRIVAL_DECK_CONTENT_PX,
      pagePx: ROOT_HEIGHT_PX,
    });
    assert.equal(
      writtenPx(root, DECK_ROW_VARIABLE),
      ARRIVAL_DECK_CONTENT_PX,
      "a panel's own content moved the row in the box the row was measured in, so a selection re-fits both frames",
    );

    // The box is what it is measured in: a host that re-wraps its panels is a new measurement, taken in the
    // box that re-wrapped them. The drawer is still open, so the deck's own content is the resting 500px
    // plus the drawer standing in it -- and what the row takes is still the 500.
    stateDeck(fakeDocument, deck, root, { contentPx: 500 + DECK_GAP_PX + DRAWER_NATURAL_HEIGHT_PX, boxPx: 500, pagePx: 1200 });
    assert.equal(writtenPx(root, DECK_ROW_VARIABLE), 500, "the deck's row did not follow the content it is measured from in a host that re-wrapped it");
    assert.equal(writtenPx(root, VIEW_ROW_VARIABLE), 1200 - ROOT_CHROME_PX - 500, "the views' row did not follow the deck's in a host that re-wrapped it");
  } finally {
    explorer.unmount();
  }
});

test("the row is clamped to the room the root leaves, and the views' floor is what clamps it", async () => {
  const { container, fakeDocument } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const root = container.children[0];
    const deck = findByClass(container, "graph-explorer-panels");
    root.clientWidth = ROOT_WIDTH_PX;

    // A host tall enough for the deck's own content gives the row that content...
    stateDeck(fakeDocument, deck, root, { contentPx: ARRIVAL_DECK_CONTENT_PX, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: ROOT_HEIGHT_PX });
    assert.equal(writtenPx(root, DECK_ROW_VARIABLE), ARRIVAL_DECK_CONTENT_PX, "a host with room to spare did not give the deck its own content");

    // ...a host with less room than that stops at the room its own rows left, so what the deck can no
    // longer show is the deck's own scroll and not the views' box...
    const tightPagePx = 500;
    stateDeck(fakeDocument, deck, root, { contentPx: ARRIVAL_DECK_CONTENT_PX, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: tightPagePx });
    const tightRoomPx = tightPagePx - ROOT_CHROME_PX - MIN_VIEW_ROW_PX;
    assert.ok(
      tightRoomPx > MIN_DECK_ROW_PX && tightRoomPx < ARRIVAL_DECK_CONTENT_PX,
      `the fixture's tight host leaves ${tightRoomPx}px, which is not between the deck's floor and its content, so this check would prove nothing`,
    );
    assert.equal(
      writtenPx(root, DECK_ROW_VARIABLE),
      tightRoomPx,
      `a host of ${tightPagePx}px gave the deck more than the ${tightRoomPx}px its own rows had left`,
    );
    assert.equal(
      writtenPx(root, VIEW_ROW_VARIABLE),
      tightPagePx - ROOT_CHROME_PX - tightRoomPx,
      "the views' row is not the floor it kept, so the row the 3D frame is given is not the height the clamp left",
    );

    // ...and a host shorter than even the two floors stops at the deck's own floor: the clamp gives way in
    // the views' favour, never to a row of nothing that leaves the marker no box to be painted on.
    const shortPagePx = 300;
    stateDeck(fakeDocument, deck, root, { contentPx: ARRIVAL_DECK_CONTENT_PX, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: shortPagePx });
    const roomPx = shortPagePx - ROOT_CHROME_PX - MIN_VIEW_ROW_PX;
    assert.ok(roomPx < MIN_DECK_ROW_PX, "the fixture's short host is not short enough to reach the deck's floor, so this check would prove nothing");
    assert.equal(
      writtenPx(root, DECK_ROW_VARIABLE),
      MIN_DECK_ROW_PX,
      `a host of ${shortPagePx}px gave the deck ${writtenPx(root, DECK_ROW_VARIABLE)}px rather than its floor of ${MIN_DECK_ROW_PX}px`,
    );
    assert.ok(
      writtenPx(root, DECK_ROW_VARIABLE) < ARRIVAL_DECK_CONTENT_PX,
      "the clamped row is not below the content it could not hold, so this check would prove nothing about the clamp",
    );
  } finally {
    explorer.unmount();
  }
});

/** A node of the golden document's own scene whose neighbourhood the document does not record: expanding it
 *  opens no layer and invents no neighbour, and the deck states that instead. */
const NO_NEIGHBOURHOOD_ID = "hm.operator.yijing.transformations.change-line";

/** How tall the notice that states it stands in the deck's own column, from a browser reading of this
 *  scaffold (46.78px): the deck's panels are all box-sized the same way, so a one-line notice is the same
 *  band as the omitted-evidence sentence. Recorded so the deck's content really does grow past the row. */
const NOTICE_BAND_PX = 46.78;

test("a notice the deck raises after the first measurement moves neither frame nor the deck's row", async () => {
  const { container, fakeDocument } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const root = container.children[0];
    const deck = findByClass(container, "graph-explorer-panels");
    const notice = findByClass(container, "graph-explorer-dataset-limit-notice");
    const canvas2D = findByClass(container, "graph-explorer-view-2d");
    const canvas3D = findByClass(container, "graph-explorer-view-3d");
    assert.ok(root && deck && notice, "the mounted page is missing the root, the deck or the notice panel this check reads");
    assert.ok(canvas2D && canvas3D, "the mounted page has no view canvases, so the frame check below would be about nothing");

    /** What each frame's view has been sized to, as the elements themselves report it. */
    const frames = () => [
      [canvas2D.style.width, canvas2D.style.height],
      [canvas3D.style.width, canvas3D.style.height],
    ];

    // The first measurement, in the box the row is measured in.
    root.clientWidth = ROOT_WIDTH_PX;
    stateDeck(fakeDocument, deck, root, { contentPx: ARRIVAL_DECK_CONTENT_PX, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: ROOT_HEIGHT_PX });
    const row = writtenPx(root, DECK_ROW_VARIABLE);
    const sizes = frames();
    assert.equal(row, ARRIVAL_DECK_CONTENT_PX, "the deck's row is not the height its own panels carry");
    assert.ok(
      sizes.every(([width, height]) => /px$/.test(width) && /px$/.test(height)),
      `the mount sized no view in CSS pixels at all (${JSON.stringify(sizes)}), so this check is about nothing`,
    );
    assert.equal(notice.textContent.trim(), "", "the notice panel carries text before anything was expanded");

    // The expansion the document cannot answer. A node of its own scene whose recorded neighbourhood is
    // empty is not a refusal and not an invented layer: the expansion finds the node and opens nothing, and
    // the deck says so in the notice panel -- which is a panel of the deck like any other and grows it, well
    // after the row was measured.
    const expansion = explorer.expand(NO_NEIGHBOURHOOD_ID);
    assert.ok(
      expansion.found && expansion.exhausted && expansion.layer === null && expansion.nodeIds.length === 0,
      `the fixture's node no longer expands to nothing (${JSON.stringify(expansion)})`,
    );
    assert.ok(notice.textContent.trim().length > 0, "the notice panel is still empty after an expansion the document could not answer, so the deck grew by nothing");
    const noticeContentPx = ARRIVAL_DECK_CONTENT_PX + DECK_GAP_PX + NOTICE_BAND_PX;
    stateDeck(fakeDocument, deck, root, { contentPx: noticeContentPx, boxPx: ARRIVAL_DECK_CONTENT_PX, pagePx: ROOT_HEIGHT_PX });

    // The row was measured once, in this box, and this is still this box: the notice is part of what the
    // deck carries and not part of what sizes it, so the deck's own box and the two frames above it stand
    // exactly where they stood before the expansion.
    assert.equal(
      writtenPx(root, DECK_ROW_VARIABLE),
      row,
      "a notice raised after the first measurement moved the deck's row, so expanding an unrecorded node re-fits both frames",
    );
    assert.equal(writtenPx(root, VIEW_ROW_VARIABLE), ROOT_HEIGHT_PX - ROOT_CHROME_PX - row, "the views' row moved with the notice, so the row the 3D frame is given is not the one the deck's row left");
    assert.deepEqual(frames(), sizes, "a notice raised after the first measurement resized a view, so the frames above the deck moved with the deck's text");
    assert.ok(
      noticeContentPx > writtenPx(root, DECK_ROW_VARIABLE),
      "the deck does not hold more than its row with the notice up, so this check would prove nothing about what the row leaves out",
    );
  } finally {
    explorer.unmount();
  }
});
