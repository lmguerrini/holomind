/** R3, made checkable: a still's glyphs never leave the plate drawn for them.
 *
 *  A still is written without a font engine. Its plates are sized from the mark table's advance-ratio
 *  approximation, and an approximation is an estimate and never a ceiling: a run of `W` or `M` in a common
 *  system stack advances further per character than the widest class the table carries, so a `<text>`
 *  left to paint at its own font's advance puts ink past its plate and onto the dark field the plate exists
 *  to cover. The still now writes the run's own constraint -- `textLength` with
 *  `lengthAdjust="spacingAndGlyphs"`, the standard's own way of pinning a run's advance -- so the ink's
 *  extent is a fact about the markup rather than a hope about the font.
 *
 *  Node has no font engine, so the check models the ink with the one number a font stack would give a wide
 *  capital (`WIDE_GLYPH_ADVANCE_EM`, the 0.95 em this suite records) and reads the still's own account of how far
 *  the run advances: where the markup declares one, that is the ink's extent; where it does not, the font's
 *  own advance is. That single assumption is what makes the check able to fail -- and the wide-glyph
 *  fixture below is shown to be one the unchecked markup would have failed. */
import { test } from "node:test";
import assert from "node:assert/strict";

import { LEGEND_GROUP_OPEN, isWellFormedSvg, renderSVG } from "graph-explorer/scripts/svg.mjs";
import { LABEL_FONT_SIZE_PX, LABEL_PLATE_HUE, measureLabelTextWidthPx } from "graph-explorer/src/marks.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

/** The label the adversarial fixture carries: ten wide capitals, the failing case the ratio table is
 *  checked against. */
const WIDE_LABEL = "W".repeat(10);

/** The advance a common system stack gives a wide capital, as a fraction of the font size -- `W` and `M`
 *  run about 0.9 to 0.95 em in the stacks the still names. This is the one thing the check assumes, and it
 *  is deliberately the *widest* end of that range: a check that assumed the plate's own ratio would be
 *  assuming the very thing it is checking. */
const WIDE_GLYPH_ADVANCE_EM = 0.95;

const VIEWS = [Object.freeze({ mode: "2d" }), Object.freeze({ mode: "3d" })];

function platePattern() {
  return new RegExp(
    `<rect x="(-?[\\d.]+)" y="(-?[\\d.]+)" width="([\\d.]+)" height="([\\d.]+)" fill="${LABEL_PLATE_HUE}" />`,
    "g",
  );
}

/** Every label plate the still draws, in the order it writes them. An enclosure's own `<rect>` is stroked,
 *  never filled, and the field's is another colour, so this matches a plate and nothing else. */
function platesOf(svg) {
  return [...svg.matchAll(platePattern())].map((match) => ({
    x: Number(match[1]),
    y: Number(match[2]),
    width: Number(match[3]),
    height: Number(match[4]),
  }));
}

/** Every `<text>` the still writes, with the run's own declared advance where it declares one. */
function textsOf(svg) {
  return [...svg.matchAll(/<text x="(-?[\d.]+)" y="(-?[\d.]+)"([^>]*)>([^<]*)<\/text>/g)].map((match) => {
    const rest = match[3];
    const declared = /textLength="([\d.]+)"/.exec(rest);
    return {
      x: Number(match[1]),
      y: Number(match[2]),
      rest,
      text: match[4],
      // `undefined` where the markup declares no advance: the run then paints at whatever advance its own
      // font gives, which is the case this check exists to catch.
      textLength: declared === null ? undefined : Number(declared[1]),
    };
  });
}

/** The plates and the scene's own labelled runs, paired in the still's own write order: the still writes
 *  every leader, then every plate, then every glyph, and a plate and its run are pushed in one pass, so the
 *  i-th plate carries the i-th run. The legend is the last group in the document, so its own keys -- text
 *  with no plate, on the field -- are cut away at its opening tag and never counted as runs. */
function labelledRunsOf(svg) {
  const open = svg.indexOf(LEGEND_GROUP_OPEN);
  const scene = open === -1 ? svg : svg.slice(0, open);
  return { plates: platesOf(scene), texts: textsOf(scene).filter((text) => text.text.length > 0) };
}

/** The scene the golden document describes, with one node's own label replaced by `label`. Every recorded
 *  position, kind, cluster and relation is the document's own: only a display name changes, and no node,
 *  position or neighbourhood is invented. */
async function sceneWithLabel(label, nodeId) {
  const document_ = await loadGoldenDocument();
  const renamed = structuredClone(document_);
  const scene = createExplorerController(renamed).scene;
  const node = scene.nodes.find((candidate) => candidate.id === nodeId);
  assert.ok(node, `the golden document no longer records ${nodeId}`);
  node.label = label;
  return scene;
}

test("every labelled run a still writes is pinned inside the plate drawn for it", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  for (const view of VIEWS) {
    const svg = renderSVG(scene, view);
    assert.ok(isWellFormedSvg(svg), `the ${view.mode} still is not well-formed`);
    const { plates, texts } = labelledRunsOf(svg);
    assert.ok(plates.length > 0, `the ${view.mode} still draws no label plate at all`);
    assert.equal(texts.length, plates.length, `the ${view.mode} still writes a different number of runs from the plates it draws`);
    for (const [index, text] of texts.entries()) {
      const plate = plates[index];
      assert.ok(text.x >= plate.x, `${view.mode}: run ${JSON.stringify(text.text)} starts left of its own plate`);
      assert.ok(
        text.textLength !== undefined,
        `${view.mode}: run ${JSON.stringify(text.text)} declares no advance, so nothing holds it to its plate`,
      );
      assert.ok(
        text.x + text.textLength <= plate.x + plate.width + 1e-6,
        `${view.mode}: run ${JSON.stringify(text.text)} advances past the plate drawn for it`,
      );
      assert.ok(
        text.rest.includes('lengthAdjust="spacingAndGlyphs"'),
        `${view.mode}: run ${JSON.stringify(text.text)} adjusts only its spacing, so a glyph outline can still leave the plate`,
      );
    }
  }
});

test("a run of wide glyphs is pinned to its plate -- and the same run without the constraint would leave it", async () => {
  const scene = await sceneWithLabel(WIDE_LABEL, "hm.primitive.yijing.trigrams.qian");
  const svg = renderSVG(scene, { mode: "2d" });

  const { plates, texts } = labelledRunsOf(svg);
  const index = texts.findIndex((text) => text.text === WIDE_LABEL);
  assert.ok(index !== -1, "the still did not write the wide-glyph label the fixture carries");
  const text = texts[index];
  const plate = plates[index];

  const paintedPx = WIDE_GLYPH_ADVANCE_EM * LABEL_FONT_SIZE_PX * WIDE_LABEL.length;
  const measuredPx = measureLabelTextWidthPx(WIDE_LABEL, LABEL_FONT_SIZE_PX);
  assert.ok(
    measuredPx < paintedPx,
    `the fixture is no longer the failing case: the ratio table measures ${measuredPx}px for a run a wide-glyph font paints ${paintedPx}px wide`,
  );
  // The check above is capable of failing, shown on this very run: a plate is the run's own measured width
  // plus one padding a side, so a run painted at its font's advance would end past the plate's right edge.
  assert.ok(
    text.x + paintedPx > plate.x + plate.width,
    "the wide-glyph fixture no longer overflows: the check above could not fail on it",
  );
  // And with the still's own constraint, the same run stays on the plate.
  assert.ok(
    text.x + text.textLength <= plate.x + plate.width + 1e-6,
    "the wide-glyph run still advances past the plate drawn for it",
  );
});

test("a still at a frame too small to hold its names constrains every run it does write", async () => {
  // The crowded frame: plates pushed to the frame's own edges, and the ladder's fallback seating runs where
  // it can. A constraint read off the run's own plate has to survive that, so it is measured there too.
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const view = { mode: "2d", viewport: { width: 320, height: 240, padding: 12 } };
  const svg = renderSVG(scene, view);
  const { plates, texts } = labelledRunsOf(svg);
  assert.ok(texts.length > 0, "the crowded frame draws no labels at all, so there is nothing to check");
  for (const [index, text] of texts.entries()) {
    const plate = plates[index];
    assert.ok(text.textLength !== undefined, `the crowded frame left ${JSON.stringify(text.text)} unconstrained`);
    assert.ok(
      text.textLength <= plate.width + 1e-6 && text.x + text.textLength <= plate.x + plate.width + 1e-6,
      `the crowded frame let ${JSON.stringify(text.text)} out of its plate`,
    );
  }
});

test("the still's legend keys stand on a plate of the block's own, and every key is pinned inside it", async () => {
  // The legend occupies the same rectangle the scene is drawn in -- the still is exactly the frame it keys
  // -- so without a plate a reader of the tracked still reads family names through relation strokes and
  // enclosure outlines. The block stands on one opaque plate of the label plates' own hue, sized from its
  // own widest row, and each key is pinned to its own measured width exactly as a scene label's run is: the
  // plate is what hides the scene's ink, and the constraint is what keeps a key's own ink on the plate
  // whatever font the reading device resolves.
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const svg = renderSVG(scene, { mode: "2d" });
  const open = svg.indexOf(LEGEND_GROUP_OPEN);
  assert.ok(open !== -1, "the still writes no legend group");
  const legend = svg.slice(open);
  const plates = platesOf(legend);
  assert.equal(plates.length, 1, "the legend block does not stand on exactly one plate");
  const [plate] = plates;
  const keys = textsOf(legend).filter((key) => key.text.length > 0);
  assert.ok(keys.length > 0, "the legend carries no keys");
  for (const key of keys) {
    assert.ok(
      key.textLength !== undefined,
      `the legend key ${JSON.stringify(key.text)} declares no advance, so nothing holds it to the plate the block stands on`,
    );
    assert.ok(
      key.x >= plate.x && key.x + key.textLength <= plate.x + plate.width + 1e-6,
      `the legend key ${JSON.stringify(key.text)} leaves the plate its block stands on`,
    );
    assert.ok(
      key.y <= plate.y + plate.height + 1e-6,
      `the legend key ${JSON.stringify(key.text)} is written below the plate its block stands on`,
    );
  }
  // And the plate covers the whole block: the widest key's own row sits inside it on both sides, which is
  // what makes the plate a surface for the legend rather than a rectangle that happens to touch it.
  const widest = Math.max(...keys.map((key) => key.textLength));
  assert.ok(plate.width >= widest, "the legend's plate is narrower than the widest key it carries");
  // The check is capable of failing on a legend with no plate at all: the same reading of the scene's own
  // label runs, taken before the legend group, finds one plate per run and no run without one.
  const scene_ = labelledRunsOf(svg);
  assert.equal(scene_.plates.length, scene_.texts.length, "the scene's own runs no longer pair one plate to one label");
});
