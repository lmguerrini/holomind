import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { mount } from "graph-explorer/src/mount.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The frozen scope's own promise, made testable: "the control panels are visible without scrolling at
 *  1280x800". The geometry the promise is checked against is read from `src/explorer.css` itself -- the
 *  grid's padding, gap, two equal columns and definite top-row height, and the chrome (padding plus
 *  border) every panel row carries -- so the rule and the promise cannot drift apart: a stylesheet change
 *  that breaks the promise fails here, and a change that keeps it changes the numbers here with it.
 *
 *  The host is modelled exactly as a browser would lay the page out: the container spans the viewport
 *  less the user-agent stylesheet's default body margins (the generated page overrides no margin), the
 *  two views occupy the two columns of the definite top row, and `mount` sizes each canvas from the box
 *  it is given for its own view -- never from the container's width, which spans both columns and would
 *  overflow either one. */

/** The user-agent default body margin, in pixels, which the generated page never overrides. */
const BODY_MARGIN_PX = 8;

function escaped(selector) {
  return selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Every declaration block the stylesheet gives `selector`, in stylesheet order. */
function declarationBlocks(css, selector) {
  return [...css.matchAll(new RegExp(`${escaped(selector)}\\s*\\{([^}]*)\\}`, "g"))].map((match) => match[1]);
}

function declaration(blocks, property, selector) {
  for (const block of blocks) {
    const match = block.match(new RegExp(`${property}\\s*:\\s*([^;]+);`));
    if (match) return match[1].trim();
  }
  throw new Error(`explorer.css gives ${selector} no ${property} the viewport promise can be read from`);
}

function pixelLength(value, what) {
  const match = /^(\d+(?:\.\d+)?)px$/.exec(value);
  if (!match) throw new Error(`${what} is not the plain pixel length the promise is modelled on: ${value}`);
  return Number(match[1]);
}

/** The length one edge of a shorthand carries: its first value, so `6px 8px` answers 6 and `1px solid …`
 *  answers 1. */
function blockEdge(value, what) {
  return pixelLength(value.split(/\s+/)[0], what);
}

/** The grid geometry the explorer's own stylesheet lays a mounted scaffold into. */
function gridGeometryOf(css) {
  const root = declarationBlocks(css, ".graph-explorer");
  const panel = declarationBlocks(css, ".graph-explorer-expansion-controls");
  const panelPadding = declaration(panel, "padding", ".graph-explorer-expansion-controls");
  const panelBorder = declaration(panel, "border", ".graph-explorer-expansion-controls");
  return {
    padding: pixelLength(declaration(root, "padding", ".graph-explorer"), "the root padding"),
    gap: pixelLength(declaration(root, "gap", ".graph-explorer"), "the grid gap"),
    columns: declaration(root, "grid-template-columns", ".graph-explorer").split(/\s+/),
    viewRowHeight: pixelLength(declaration(root, "grid-template-rows", ".graph-explorer"), "the top grid row's height"),
    panelChrome: 2 * blockEdge(panelPadding, "a panel's block padding") + 2 * blockEdge(panelBorder, "a panel's border"),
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
 *  spans the viewport less the page's default body margins, and each view occupies one column of the
 *  definite top row. */
function hostAt(viewport, geometry) {
  const containerWidth = viewport.width - 2 * BODY_MARGIN_PX;
  const columnWidth = Math.floor((containerWidth - 2 * geometry.padding - geometry.gap) / geometry.columns.length);
  const viewBox = { width: columnWidth, height: geometry.viewRowHeight };
  const { container } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? viewBox : null,
  });
  container.clientWidth = containerWidth;
  container.clientHeight = viewport.height - 2 * BODY_MARGIN_PX;
  return { container, containerWidth, viewBox };
}

/** A CSS pixel length `mount` wrote, or a failure naming the element that never got one. */
function writtenPixels(value, what) {
  const parsed = Number.parseFloat(value);
  assert.ok(Number.isFinite(parsed) && parsed > 0, `${what} was never sized from its own box (${JSON.stringify(value)})`);
  return parsed;
}

test("at a 1280x800 host each view fits the column it occupies and every panel row stays inside the viewport", async () => {
  const css = await readFile(packagePath("src", "explorer.css"), "utf8");
  const geometry = gridGeometryOf(css);
  assert.deepEqual(geometry.columns, ["1fr", "1fr"], "the two views no longer share one row as two equal columns");
  assert.ok(css.includes(".graph-explorer-dataset-limit-notice:empty"), "an empty notice is no longer hidden, so the model below must count it");

  const viewport = { width: 1280, height: 800 };
  const { container, containerWidth, viewBox } = hostAt(viewport, geometry);
  assert.equal(containerWidth, 1264, "the host model no longer matches the viewport it is built from");
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });

  const root = container.children[0];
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

  // The two views' own widths, as written: each is the column it occupies, and together they take no more
  // than the container's own width -- the promise the container-sized canvas broke, at exactly this host.
  const viewWidths = [canvas2D, canvas3D].map((element) => writtenPixels(element.style.width, "a view canvas"));
  assert.ok(
    viewWidths[0] + viewWidths[1] <= containerWidth,
    `the two views are ${viewWidths[0]}px and ${viewWidths[1]}px wide together inside a ${containerWidth}px container`,
  );
  assert.deepEqual(viewWidths, [viewBox.width, viewBox.width], "a view was not sized by the column it occupies");
  const viewHeights = [canvas2D, canvas3D, labelLayer].map((element) => writtenPixels(element.style.height, "a view canvas"));
  assert.deepEqual(viewHeights, [viewBox.height, viewBox.height, viewBox.height], "a view was not sized by the row it occupies");
  assert.equal(canvas2D.width, viewBox.width, "the backing store left the CSS box the canvas occupies");
  assert.equal(labelLayer.style.width, canvas3D.style.width, "the label layer drifted from the canvas it lies over");

  // The height the top row occupies is at least the tallest size any view was given: a view sized taller
  // than its row overflows it, and a host that must scroll past the views to reach the panels is exactly
  // what this check exists to catch, so the model takes the maximum rather than the row's own height.
  const viewRowHeight = Math.max(geometry.viewRowHeight, ...viewHeights);
  // Every row below the views, in row order: the drawer, the notice (empty at mount, and the stylesheet
  // hides an empty notice), and the three control panels -- each an empty box carrying only its chrome.
  const panelRowHeights = [geometry.panelChrome, 0, geometry.panelChrome, geometry.panelChrome, geometry.panelChrome];
  const interRowGaps = geometry.gap * panelRowHeights.length;
  const rootHeight = 2 * geometry.padding + viewRowHeight + interRowGaps + panelRowHeights.reduce((sum, height) => sum + height, 0);
  const pageHeight = viewport.height - 2 * BODY_MARGIN_PX;
  assert.ok(
    rootHeight <= pageHeight,
    `the explorer stands ${rootHeight}px tall on a ${pageHeight}px page: the panels are below the fold at ${viewport.width}x${viewport.height}`,
  );
  const lastPanelRowBottom = rootHeight - geometry.padding;
  assert.ok(lastPanelRowBottom <= pageHeight, "the last panel row ends below the viewport");

  explorer.unmount();
});

/** The regression the frozen scope's resize promise stands on: a view that measures an element it has
 *  itself inline-sized measures the value it wrote, not the host's new box, and so stops re-fitting at the
 *  first resize. The host here is laid out by the stylesheet's own grid for whichever element occupies a
 *  view cell -- the canvas or the frame that holds it -- so the model stays honest whatever shape the
 *  scaffold gives the view, and this test fails on the latch alone. */
test("after the host itself is resized the drawn canvases follow the new host box, and the two views still fit the container", async () => {
  const css = await readFile(packagePath("src", "explorer.css"), "utf8");
  const geometry = gridGeometryOf(css);
  const document = await loadGoldenDocument();

  // The host's own viewport, mutable the way a real one is: both the container and the column a view
  // occupies are recomputed from whatever width it currently reports.
  const hostViewport = { width: 1280, height: 800 };
  const containerWidthOf = (viewportWidth) => viewportWidth - 2 * BODY_MARGIN_PX;
  const columnWidthOf = (viewportWidth) =>
    Math.floor((containerWidthOf(viewportWidth) - 2 * geometry.padding - geometry.gap) / geometry.columns.length);
  const viewClasses = ["graph-explorer-view-2d", "graph-explorer-view-2d-frame", "graph-explorer-view-3d-frame"];
  const { container, document: fakeDocument } = createFakeContainer({
    hostBox: (element) =>
      viewClasses.includes(element.className) ? { width: columnWidthOf(hostViewport.width), height: geometry.viewRowHeight } : null,
  });
  container.clientWidth = containerWidthOf(hostViewport.width);
  container.clientHeight = hostViewport.height - 2 * BODY_MARGIN_PX;

  const explorer = mount(container, { document, reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  const frame = findByClass(container, "graph-explorer-view-3d-frame");
  const [canvas3D, labelLayer] = frame.children;
  const wideColumn = columnWidthOf(hostViewport.width);
  assert.ok(canvas2D && canvas3D, "a view canvas was not built at all");
  assert.equal(canvas2D.style.width, `${wideColumn}px`, "the first draw did not size the 2D canvas by its own column");
  assert.equal(canvas2D.width, wideColumn, "the first draw's backing store left the column it occupies");

  // The host is resized -- a narrower page, so new columns -- and says so the only way a host can: the
  // boxes it reports change and a `resize` event arrives.
  hostViewport.width = 800;
  container.clientWidth = containerWidthOf(hostViewport.width);
  fakeDocument.defaultView.dispatch("resize", {});

  const narrowColumn = columnWidthOf(hostViewport.width);
  const containerWidth = containerWidthOf(hostViewport.width);
  assert.ok(narrowColumn !== wideColumn, "the resize model changed no column: the check below would prove nothing");
  assert.equal(canvas2D.style.width, `${narrowColumn}px`, "the 2D canvas kept the size it latched at mount");
  assert.equal(canvas2D.width, narrowColumn, "the 2D canvas's backing store did not follow the new host box");
  assert.equal(canvas2D.style.height, `${geometry.viewRowHeight}px`);
  assert.equal(canvas3D.style.width, `${narrowColumn}px`, "the 3D canvas kept the size it latched at mount");
  assert.equal(labelLayer.style.width, `${narrowColumn}px`, "the label layer kept the size it latched at mount");

  // The promise the container-sized canvas broke, still held after a resize: the two views together take
  // no more than the container's own new width.
  const viewWidths = [canvas2D, canvas3D].map((element) => writtenPixels(element.style.width, "a view canvas"));
  assert.ok(
    viewWidths[0] + viewWidths[1] <= containerWidth,
    `after the resize the two views are ${viewWidths[0]}px and ${viewWidths[1]}px wide together inside a ${containerWidth}px container`,
  );

  explorer.unmount();
});
