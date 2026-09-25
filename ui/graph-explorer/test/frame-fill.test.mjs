/** The 3D frame is the cell the grid cut for it -- the whole of the wide column's first row, not a box of
 *  the drawing's own shape standing inside it.
 *
 *  The rule this file replaces derived the frame's *width* from the views' row's height at the drawn
 *  scene's own proportion (`min(100%, calc(var(--graph-explorer-view-row) * var(--graph-explorer-scene-aspect)))`,
 *  `height: auto`, `aspect-ratio: var(--graph-explorer-scene-aspect)`), which made the frame the drawing's
 *  shape -- and a box that is the drawing's shape cannot fill a cell that is not. At 1280x800 the frame was
 *  511.5px of a 716.88px cell (71.4%), leaving a 111x341px strip on the left and a 95x341px strip on the
 *  right; at 1400x1400 it was 786.25x524.16 of a 786.25x969.3 cell (54.1%), leaving a 786x445px band below
 *  it. Those regions are the root's own raised surface showing through -- 7.07% of the root at the first
 *  geometry and 18.26% at the second, past the 5% the composition allows -- and they are the flat bed the
 *  deck's row had just released, which is the defect this arrangement closes.
 *
 *  The rule in force asks for no shape at all: `width: 100%` and `height: 100%` of the grid area, stretched
 *  on both axes, with `aspect-ratio: auto`. The frame's box and its cell are then the same box within a
 *  pixel at every geometry, and the room the deck's row released is painted by the pane. The fit is still
 *  uniform (`viewport-fit.mjs`), so a cell that is not the drawing's own proportion letterboxes the drawing
 *  *inside* the frame the view owns, at the centre of the pane -- room that belongs to the drawing's own
 *  margin rather than to the layout.
 *
 *  This file checks the rule twice: textually, against the stylesheet the page ships (`src/explorer.css`, and
 *  the bundled copy under `dist/` the served page actually loads), so that an `aspect-ratio` of `1.5 / 1` --
 *  literal or through the scene's own figure -- fails here; and by arithmetic, on the recorded cell boxes at
 *  both shipped geometries, so that the box the rule hands the fit is the cell and the withdrawn rule's box
 *  is shown to be short of it by more than the composition allows. */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile, rm } from "node:fs/promises";
import path from "node:path";
import { fitProjectedToViewport, frameUsageOf } from "graph-explorer/src/viewport-fit.mjs";
import { buildIntoScratch } from "./support/built-page.mjs";

const packagePath = (...parts) => new URL(`../${parts.join("/")}`, import.meta.url);

/** The stylesheet without its comments, so a rule's declarations are the ones a browser reads. */
const withoutComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, "");

/** Every block in the stylesheet whose selector list names `selector`, in file order. */
function allRulesFor(css, selector) {
  const blocks = [];
  let from = 0;
  for (;;) {
    const at = css.indexOf(selector, from);
    if (at < 0) return blocks;
    const open = css.indexOf("{", at);
    const close = css.indexOf("}", open);
    if (open < 0 || close < 0) return blocks;
    blocks.push(css.slice(open + 1, close));
    from = close;
  }
}

/** The last declaration of `property` in a block, trimmed, or null. */
function declarationIn(block, property) {
  if (block === null) return null;
  const pattern = new RegExp(`(?:^|;)\\s*${property}\\s*:([^;]*)`, "g");
  let value = null;
  for (const match of block.matchAll(pattern)) value = match[1].trim();
  return value;
}

/** The recorded cell boxes: the wide column's first row at the two shipped geometries, read from the page
 *  in the browser (root 1264x784 and 1384x1384, columns 523.13/716.88 and 573.75/786.25, rows 341/419 and
 *  969/391). The frame's box is compared against these, so a rule that hands the fit a different box is
 *  read here as the band it leaves. */
const CELLS = [
  { geometry: "1280x800", cell: { w: 716.875, h: 341 }, root: { w: 1264, h: 784 } },
  { geometry: "1400x1400", cell: { w: 786.25, h: 969 }, root: { w: 1384, h: 1384 } },
];

/** The box a set of frame declarations hands the fit. A rule that asks for no shape gives the fit the cell
 *  itself; a rule that asks for one derives its width from the row's height at that shape (the withdrawn
 *  form) and its height back out of the width. */
function frameBoxUnder(declarations, cell) {
  const shape = declarations.aspectRatio;
  if (shape === "auto") return { w: cell.w, h: cell.h };
  const ratio = shape === "--graph-explorer-scene-aspect" ? 1.5 : Number.parseFloat(shape);
  if (!Number.isFinite(ratio) || ratio <= 0) return { w: cell.w, h: cell.h };
  const w = Math.min(cell.w, cell.h * ratio);
  return { w, h: w / ratio };
}

/** The one rule for the 3D frame that states its shape: the shared frame rule above it declares the box
 *  sizing both frames have in common, and the narrow-host rule below it is the same promise made for a
 *  stacked host. */
const frameRuleOf = (css) => allRulesFor(css, ".graph-explorer-view-3d-frame").find((block) => declarationIn(block, "aspect-ratio") !== null) ?? null;

const declarationsOf = (block) => ({
  width: declarationIn(block, "width"),
  height: declarationIn(block, "height"),
  minHeight: declarationIn(block, "min-height"),
  maxHeight: declarationIn(block, "max-height"),
  alignSelf: declarationIn(block, "align-self"),
  justifySelf: declarationIn(block, "justify-self"),
  aspectRatio: declarationIn(block, "aspect-ratio"),
});

test("the shipped stylesheet gives the 3D frame its whole cell and no shape of its own", async () => {
  const sheets = [
    { name: "src/explorer.css", css: withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8")) },
  ];
  // The bundled copy is built into a scratch directory, as the bundle tests do, so a clean checkout (no dist/
  // yet) still reads exactly the stylesheet a build ships.
  const { distRoot, scratchRoot } = await buildIntoScratch();
  try {
    const bundled = withoutComments(await readFile(path.join(distRoot, "src", "explorer.css"), "utf8")).toString();
    sheets.push({ name: "dist/src/explorer.css", css: bundled });
  } finally {
    await rm(scratchRoot, { recursive: true, force: true });
  }

  for (const sheet of sheets) {
    const block = frameRuleOf(sheet.css);
    assert.ok(block, `${sheet.name} has no rule for the 3D frame`);
    const declarations = declarationsOf(block);
    assert.equal(
      declarations.aspectRatio,
      "auto",
      `${sheet.name}: the 3D frame asks for a shape of its own (${declarations.aspectRatio}), so it is a box standing inside its cell rather than the cell itself`,
    );
    assert.equal(declarations.width, "100%", `${sheet.name}: the 3D frame's width is not its column's`);
    assert.equal(declarations.height, "100%", `${sheet.name}: the 3D frame's height is not its row's, so the room the deck's row released stands unpainted`);
    assert.equal(declarations.minHeight, "0", `${sheet.name}: the 3D frame cannot shrink below its own canvas, so a canvas can size the row the deck lives beside`);
    assert.equal(declarations.maxHeight, "100%", `${sheet.name}: the 3D frame is unbounded against the row it stands in`);
    assert.equal(declarations.alignSelf, "stretch", `${sheet.name}: the 3D frame is not stretched down its cell`);
    assert.equal(declarations.justifySelf, "stretch", `${sheet.name}: the 3D frame is not stretched across its cell`);
    assert.doesNotMatch(
      block,
      /--graph-explorer-view-row|--graph-explorer-scene-aspect/,
      `${sheet.name}: the 3D frame's box is derived from a measured length or the drawing's proportion again, which is a box that cannot fill its cell`,
    );

    // The narrow-host rules fill their own rows for the same reason, and the ones that state an aspect say
    // the same thing the desktop rule does.
    for (const narrow of allRulesFor(sheet.css, ".graph-explorer-view-3d-frame")) {
      if (declarationIn(narrow, "aspect-ratio") !== null) {
        assert.equal(declarationIn(narrow, "aspect-ratio"), "auto", `${sheet.name}: a 3D frame rule asks for a shape of its own`);
      }
    }
  }
});

test("the frame's box is the cell at both shipped geometries, and the shape it used to ask for falls short of it by more than the layout allows", async () => {
  const css = withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8"));
  const declarations = declarationsOf(frameRuleOf(css));

  // A consistency check on the arithmetic below rather than a check of the stylesheet: `frameBoxUnder` hands
  // a frame that asks for no shape the cell itself, so the two boxes are the same by construction. What the
  // declarations say is pinned textually in the test above, against the shipped stylesheet and the bundled
  // copy of it.
  for (const { geometry, cell, root } of CELLS) {
    const box = frameBoxUnder(declarations, cell);
    assert.ok(
      Math.abs(box.w - cell.w) <= 1 && Math.abs(box.h - cell.h) <= 1,
      `the model no longer hands a frame that asks for no shape the whole cell at ${geometry} (${box.w}x${box.h} in a ${cell.w}x${cell.h} cell)`,
    );

    // The counterfactual the rule is stated against: the box the withdrawn width derivation hands the fit,
    // and the share of the root it leaves as the root's own surface showing through. Both geometries are
    // past the 5% the composition allows, which is why the rule in force asks for no shape at all.
    const withdrawn = frameBoxUnder({ ...declarations, aspectRatio: "--graph-explorer-scene-aspect", alignSelf: "start", justifySelf: "center" }, cell);
    const bare = (cell.w * cell.h - withdrawn.w * withdrawn.h) / (root.w * root.h);
    assert.ok(
      Number.isFinite(bare) && bare > 0.05,
      `at ${geometry} the withdrawn rule leaves ${(100 * bare).toFixed(2)}% of the root unpainted, which is not the band this rule exists to close`,
    );
  }
});

/** A cloud in the drawn scene's own proportion (the projection is nearly 3:2), placed off the origin so the
 *  fit has to move it as well as scale it. Two points are enough: the fit and the usage read the extent. */
const CLOUD = new Map([
  ["west", [0, 0]],
  ["east", [1.5, 1]],
]);

/** What the fit makes of that cloud in `box`: the drawn extent in pixels, and the fraction of the frame the
 *  dimension that set the fit's scale ends up carrying -- `frameUsageOf`'s own reading, the one a frame
 *  that letterboxes is measured by (the letterbox's depth is a fact about the two proportions, not about
 *  the framing). */
function fitIn(box) {
  const viewport = { width: box.w, height: box.h };
  const fitted = fitProjectedToViewport(CLOUD, viewport);
  const usage = frameUsageOf(fitted, viewport);
  return {
    ink: { w: usage.widthFraction * box.w, h: usage.heightFraction * box.h },
    limitingFraction: usage.limitingFraction,
    limitingDimension: usage.limitingDimension,
  };
}

test("the frame the cell gives the fit is one the projection fills to the fit's own limit -- and the withdrawn box shrank the drawing", async () => {
  const css = withoutComments(await readFile(packagePath("src", "explorer.css"), "utf8"));
  const declarations = declarationsOf(frameRuleOf(css));

  for (const { geometry, cell } of CELLS) {
    const now = fitIn(frameBoxUnder(declarations, cell));
    assert.ok(
      now.limitingFraction >= 0.8,
      `at ${geometry} the drawing spans ${(100 * now.limitingFraction).toFixed(1)}% of the frame in the ${now.limitingDimension} that limits the fit, short of the 80% the composition asks for`,
    );

    const withdrawn = fitIn(frameBoxUnder({ ...declarations, aspectRatio: "--graph-explorer-scene-aspect" }, cell));
    assert.ok(
      now.ink.w >= withdrawn.ink.w - 0.5 && now.ink.h >= withdrawn.ink.h - 0.5,
      `at ${geometry} the frame takes the cell but the fit draws less of the scene than the withdrawn box did (${now.ink.w.toFixed(0)}x${now.ink.h.toFixed(0)} against ${withdrawn.ink.w.toFixed(0)}x${withdrawn.ink.h.toFixed(0)})`,
    );
  }
});
