import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { mount } from "graph-explorer/src/mount.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The frozen scope's promise for the panels, checked in the one state the first interaction reaches:
 *  "the control panels are visible without scrolling at 1280x800" has to hold after a node is selected,
 *  a path replayed and a neighbourhood expanded -- the state in which the provenance drawer carries its
 *  twenty-two terms and the replay and expansion panels carry their JSON.
 *
 *  Node lays no text out, so this file checks the two halves of that promise separately and neither of
 *  them by pretending: the stylesheet contract that makes the panels' place independent of what they
 *  carry (read straight from `src/explorer.css`, with the arithmetic the grid resolves), and the drawn
 *  view geometry that contract must leave alone (measured through the same host model the viewport test
 *  uses). The pixels themselves are pinned in a browser; what is pinned here is the rule that bounds
 *  them. */

const BODY_MARGIN_PX = 8; // the user-agent default the generated page never overrides.

/** The stylesheet without its prose: this file's subject is what the declarations say, and a comment
 *  quoting a declaration (as this stylesheet's own do) is not one. */
function withoutComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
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

function pixelLength(value, what) {
  const match = /^(\d+(?:\.\d+)?)px$/.exec(value ?? "");
  if (!match) throw new Error(`${what} is not the plain pixel length this model is built on: ${JSON.stringify(value)}`);
  return Number(match[1]);
}

/** The length one edge of a shorthand carries: its first value, so `6px 8px` answers 6. */
function blockEdge(value, what) {
  return pixelLength(value.split(/\s+/)[0], what);
}

/** The grid geometry and the page bound the explorer's own stylesheet lays a mounted scaffold into. */
function geometryOf(css) {
  const root = rulesFor(css, ".graph-explorer");
  const panel = rulesFor(css, ".graph-explorer-expansion-controls");
  return {
    padding: pixelLength(declarationIn(root, "padding"), "the root padding"),
    gap: pixelLength(declarationIn(root, "gap"), "the grid gap"),
    columns: declarationIn(root, "grid-template-columns").split(/\s+/),
    viewRowHeight: pixelLength(declarationIn(root, "grid-template-rows"), "the top grid row's height"),
    rootHeight: declarationIn(root, "height"),
    boxSizing: declarationIn(root, "box-sizing"),
    gridAutoRows: declarationIn(root, "grid-auto-rows"),
    alignContent: declarationIn(root, "align-content"),
    panelChrome:
      2 * blockEdge(declarationIn(panel, "padding"), "a panel's block padding") +
      2 * blockEdge(declarationIn(panel, "border"), "a panel's border"),
  };
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

test("the panel region is bounded by the page, so what the drawer carries cannot push the panels out of it", async () => {
  const css = withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8"));
  const geometry = geometryOf(css);
  const viewport = { width: 1280, height: 800 };
  const pageHeight = viewport.height - 2 * BODY_MARGIN_PX; // 784

  // The bound itself, in the two parts that actually bound anything.
  //
  // The root's own box: a *definite* height, never `max-height` -- a clamp shrinks the box without
  // resolving any track against it, so the content keeps its full height and spills out of the shrunken
  // box. And `border-box`, which keeps that figure the root's whole box rather than its content box.
  assert.equal(
    geometry.rootHeight,
    "calc(100vh - 16px)",
    "the explorer root is not bounded by the page (the user-agent's own 8px body margin, top and bottom), " +
      "so the panel rows below the views are as tall as the drawer's content and leave the viewport",
  );
  assert.equal(geometry.boxSizing, "border-box", "the root's page bound no longer counts its own padding, so it stands 16px taller than the page");

  // The tracks the panels sit in. This is the part an earlier version of this file got wrong, so it is
  // asserted directly: an `auto` implicit row takes its content's own height and is *not* shrunk by a
  // definite container height -- the definite height fixes the container's box, never the row's ceiling --
  // which is how a drawer of twenty-two terms pushed the panels past the fold. `minmax(0, 1fr)` is the
  // track that does resolve against a definite height, and its `0` floor removes the automatic minimum
  // size that would otherwise let a panel's own content raise its track's floor. Nothing here may be
  // `auto`, and no `align-content` may stand in for the sizing.
  assert.equal(
    geometry.gridAutoRows,
    "minmax(0, 1fr)",
    "the panel rows are not `minmax(0, 1fr)` tracks, so their height follows their content and the bound on the root cannot reach them",
  );
  assert.equal(geometry.alignContent, null, "an `align-content` value has appeared on the root: with the panel tracks sized from the container there is no free space for it to distribute, so it would only be a claim about a mechanism that is not the one in force");

  // The views keep their definite share: the bound must not have been bought by shrinking them.
  assert.equal(geometry.viewRowHeight, 420, "the top row lost the definite height the views are measured in");
  assert.deepEqual(geometry.columns, ["1fr", "1fr"], "the two views no longer share one row as two equal columns");

  // Every panel below the views is a scroll container of its own, and the `minmax(0, 1fr)` track it sits in
  // is what bounds it. `min-height: 0` is that panel's own half of the same bound: an item's automatic
  // minimum size is `min-content` by default, which would let a panel raise its own track's floor past the
  // share the track was given. With both in place the panel takes its share and scrolls -- so it holds all
  // of its content without any of that content setting a height.
  const panelRows = [
    ".graph-explorer-provenance-drawer",
    ".graph-explorer-dataset-limit-notice",
    ".graph-explorer-lens-controls",
    ".graph-explorer-path-controls",
    ".graph-explorer-expansion-controls",
  ];
  for (const selector of panelRows) {
    const rules = rulesFor(css, selector);
    assert.equal(declarationIn(rules, "min-height"), "0", `${selector} keeps an automatic minimum size, so its content sets its row's floor`);
    assert.equal(declarationIn(rules, "overflow-y"), "auto", `${selector} cannot scroll its own content, so the root has to grow for it`);
  }

  // The arithmetic those tracks perform: the views keep their definite 420px, the gaps between the rows
  // take theirs, and everything left over is divided *equally* among however many panel rows the scaffold
  // renders. The share is a function of the row count alone. Nothing in it is the drawer's content -- and
  // that is the point: the drawer's row is one of the rows sharing the remainder, so a drawer carrying
  // twenty-two terms instead of two cannot change its own track's height, and therefore cannot put a panel
  // below the fold. Which row counts are possible depends on the scaffold, not on the document's content;
  // both are checked, and in both the whole grid, padding included, comes out exactly the page.
  const contentBox = pageHeight - 2 * geometry.padding; // border-box: the padding is inside the bound
  const possiblePanelRows = [4, 5]; // drawer, lens, path, expansion -- and the dataset-limit notice when it has a sentence to show
  for (const panelRows of possiblePanelRows) {
    const gaps = geometry.gap * panelRows; // one between the view row and each panel row, and one between each pair of panel rows
    const share = (contentBox - geometry.viewRowHeight - gaps) / panelRows;
    assert.ok(
      share >= geometry.panelChrome,
      `with ${panelRows} panel rows the bounded root leaves each of them ${share}px, less than the ${geometry.panelChrome}px its own chrome draws: the grid would overflow the page`,
    );
    const wholeGrid = geometry.viewRowHeight + gaps + panelRows * share + 2 * geometry.padding;
    assert.ok(
      Math.abs(wholeGrid - pageHeight) < 1e-9,
      `with ${panelRows} panel rows the grid comes to ${wholeGrid}px on a ${pageHeight}px page at ${viewport.width}x${viewport.height}: a panel is below the fold, or the bound left room unused`,
    );
  }

  // The narrow layout is released from the bound: two stacked views need both their rows, and the promise
  // is the one made for the 1280x800 host. The rule is the stylesheet's own last word on the root's height.
  const media = css.slice(css.indexOf("@media (max-width: 720px)"));
  assert.match(media, /\.graph-explorer\s*\{[^}]*height:\s*auto;/, "the narrow layout no longer releases the page bound it stacks both views inside");
});

test("the bound leaves the drawn views exactly the size they had: each canvas is still its own column and row", async () => {
  const css = withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8"));
  const geometry = geometryOf(css);
  const viewport = { width: 1280, height: 800 };
  const containerWidth = viewport.width - 2 * BODY_MARGIN_PX;
  const columnWidth = Math.floor((containerWidth - 2 * geometry.padding - geometry.gap) / geometry.columns.length);
  const viewBox = { width: columnWidth, height: geometry.viewRowHeight };
  const { container } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? viewBox : null,
  });
  container.clientWidth = containerWidth;
  container.clientHeight = viewport.height - 2 * BODY_MARGIN_PX;

  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  const frame = findByClass(container, "graph-explorer-view-3d-frame");
  assert.ok(canvas2D && frame, "a host with layout got no view of its own");
  const [canvas3D, labelLayer] = frame.children;

  assert.deepEqual(
    [canvas2D.style.width, canvas3D.style.width, labelLayer.style.width],
    [`${columnWidth}px`, `${columnWidth}px`, `${columnWidth}px`],
    "a view is no longer the column the bounded grid lays out for it",
  );
  assert.deepEqual(
    [canvas2D.style.height, canvas3D.style.height, labelLayer.style.height],
    [`${viewBox.height}px`, `${viewBox.height}px`, `${viewBox.height}px`],
    "a view is no longer the definite row the bounded grid lays out for it",
  );
  assert.deepEqual([canvas2D.width, canvas2D.height], [columnWidth, viewBox.height], "the 2D backing store left the box its frame reported");

  explorer.unmount();
});
