/** The lens-pair comparison, as one drawing under one projection (N10).
 *
 *  Pressing two lenses is the one reading the page draws as a *pair*, and until this work both views drew
 *  it only through the radius channel the mark table has always given several lenses -- a reader could see
 *  that a node was recorded by *one of the two* and had no way to see which, or that a node was recorded
 *  by both at all. What this file pins is the channel that answers that: with a pair chosen, the 2D view
 *  draws each node in one of three hues -- the first lens's own, the second lens's own, and a third for
 *  the nodes both of them record -- under the one projection that view always draws, with the radii still
 *  the combined rule they have always been.
 *
 *  The fixtures are the golden document's own emphasis entries, dealt out between two of its own lens
 *  states so that all three memberships are non-empty: nodes only the first lens records, nodes only the
 *  second records, and nodes both record. No entry is invented, summed or scaled -- the same numbers the
 *  document records, read through two of its own lens states -- which is the whole of what the page is
 *  allowed to say about a pair.
 *
 *  The hues' separation is measured here too, on the numbers the mark table ships: every pair of the
 *  three is at least 32/255 apart on its largest channel, so the three memberships are distinguishable as
 *  colours and not only as positions in a legend. The legend group that names them is pinned as well: it
 *  exists only while a pair is chosen, and its title names the view that carries the comparison. */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount, VIEWPORT_PADDING_CSS_PX } from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import { LENS_PAIR_HUES, lensPairClassFor, hueForKind, markForNode } from "graph-explorer/src/marks.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** The golden document with its own emphasis entries overlapping across two of its own lens states: the
 *  first lens keeps the first three quarters of the entries, the second takes the last three quarters, so
 *  some nodes are recorded by the first alone, some by the second alone, and some -- the middle half -- by
 *  both. Every value is the document's own, unchanged. */
async function withOverlappingLensEmphasis() {
  const split = structuredClone(await loadGoldenDocument());
  const lensWithEmphasis = split.lens_states.find((lens) => Object.keys(lens.emphasis).length > 0);
  const otherLens = split.lens_states.find((lens) => lens !== lensWithEmphasis);
  const entries = Object.entries(lensWithEmphasis.emphasis);
  const cut = Math.max(1, Math.floor(entries.length / 4));
  lensWithEmphasis.emphasis = Object.fromEntries(entries.slice(0, 3 * cut));
  otherLens.emphasis = Object.fromEntries(entries.slice(cut));
  return { split, firstLensId: lensWithEmphasis.lens_id, secondLensId: otherLens.lens_id };
}

/** The view the mounted page draws the 2D pane under in this file's no-layout host: the renderers' own
 *  640x480 default box, carried with the viewport padding `mount` itself hands a resolved layout, so the
 *  positions a draw paints at are the positions this projection computes. */
const MOUNTED_VIEW_2D = Object.freeze({ mode: "2d", viewport: { width: 640, height: 480, padding: VIEWPORT_PADDING_CSS_PX } });

/** The hue of every disc one draw painted, by node id: the arcs of *that* draw only (the fake context
 *  accumulates across draws, and an earlier frame's smaller disc would otherwise win the radius test
 *  below), and within it the arc at a node's own projected position with the smaller radius is the disc
 *  (a ring, where one was drawn, is the arc one pixel wider at the same centre). The hue is the fill style
 *  the pass had set when it asked for the arc. */
function discHuesByNodeId(scene, arcsOfOneDraw, view) {
  const { screenPositions } = projectSceneToScreen(scene, view ?? MOUNTED_VIEW_2D);
  const hues = new Map();
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const arcsHere = arcsOfOneDraw.filter((arc) => Math.abs(arc.x - position[0]) < 1e-9 && Math.abs(arc.y - position[1]) < 1e-9);
    if (arcsHere.length === 0) continue;
    const disc = arcsHere.reduce((smallest, arc) => (arc.radius < smallest.radius ? arc : smallest));
    hues.set(node.id, disc.fillStyle);
  }
  return hues;
}

function hexToRgb(hex) {
  const value = /^#([0-9a-f]{6})$/i.exec(hex);
  return [parseInt(value[1].slice(0, 2), 16), parseInt(value[1].slice(2, 4), 16), parseInt(value[1].slice(4, 6), 16)];
}

/** The two hues' separation on the channel they differ most on, in 255ths: the measurement the comparison
 *  has to clear for its three memberships to be distinguishable as colours. */
function largestChannelGap(hexA, hexB) {
  const [a, b] = [hexToRgb(hexA), hexToRgb(hexB)];
  return Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]), Math.abs(a[2] - b[2]));
}

test("the three pair hues are at least 32/255 apart on the largest channel, pairwise", () => {
  const hues = Object.values(LENS_PAIR_HUES);
  assert.equal(hues.length, 3, "the pair channel does not carry exactly three hues");
  for (const [index, hueA] of hues.entries()) {
    for (const hueB of hues.slice(index + 1)) {
      const gap = largestChannelGap(hueA, hueB);
      assert.ok(
        gap >= 32,
        `${hueA} and ${hueB} are only ${gap}/255 apart on their largest channel: the two memberships they stand for are not distinguishable as colours`,
      );
    }
  }
});

test("lensPairClassFor reads only the document's own emphasis entries, and a value of zero is still a recording", () => {
  const node = { kind: "concept", emphasisByLens: { lensA: 0, lensB: 0.5 } };
  assert.equal(lensPairClassFor(node, { primaryLensId: "lensA", secondaryLensId: "lensB" }), "both");
  assert.equal(lensPairClassFor(node, { primaryLensId: "lensA", secondaryLensId: "lensC" }), "primary");
  assert.equal(lensPairClassFor(node, { primaryLensId: "lensC", secondaryLensId: "lensB" }), "secondary");
  assert.equal(lensPairClassFor(node, { primaryLensId: "lensC", secondaryLensId: "lensD" }), null);
  // The degenerate pairs are no pair at all: nothing is classified, and nothing is drawn in the channel.
  assert.equal(lensPairClassFor(node, null), null);
  assert.equal(lensPairClassFor(node, { primaryLensId: "lensA" }), null);
  assert.equal(lensPairClassFor(node, { primaryLensId: 1, secondaryLensId: "lensB" }), null);
});

test("markForNode under a pair: the hue is the membership's own, and the radius is the combined rule the table has always given a pair", () => {
  const inBoth = { kind: "concept", emphasisByLens: { lensA: 0.2, lensB: 0.9 } };
  const inPrimaryOnly = { kind: "concept", emphasisByLens: { lensA: 0.9 } };
  const inNeither = { kind: "concept", emphasisByLens: {} };
  const pair = { primaryLensId: "lensA", secondaryLensId: "lensB", lensPair: undefined };
  const withPair = { activeLensIds: ["lensA", "lensB"], lensPair: { primaryLensId: "lensA", secondaryLensId: "lensB" } };
  assert.equal(markForNode(inBoth, withPair).hue, LENS_PAIR_HUES.both);
  assert.equal(markForNode(inPrimaryOnly, withPair).hue, LENS_PAIR_HUES.primary);
  assert.equal(markForNode(inNeither, withPair).hue, hueForKind(inNeither.kind), "a node neither lens records keeps its own kind hue under a pair");
  // The radius is untouched by the channel: it is the same combined reading a pair has always drawn.
  for (const node of [inBoth, inPrimaryOnly, inNeither]) {
    assert.equal(markForNode(node, withPair).radius, markForNode(node, { activeLensIds: ["lensA", "lensB"] }).radius);
  }
  // And the mark table without the pair channel -- the 3D view's own drawing -- keeps every kind hue.
  for (const node of [inBoth, inPrimaryOnly, inNeither]) {
    assert.equal(markForNode(node, { activeLensIds: ["lensA", "lensB"] }).hue, hueForKind(node.kind));
    assert.equal(markForNode(node, { activeLensIds: ["lensA", "lensB"] }, pair).radius, markForNode(node, { activeLensIds: ["lensA", "lensB"] }).radius);
  }
});

test("with two lenses pressed the 2D view draws each node in the hue its membership gives it, and nothing else changes", async () => {
  const { split, firstLensId, secondLensId } = await withOverlappingLensEmphasis();
  const scene = createExplorerController(split).scene;
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: split, reducedMotion: true });
  try {
    const canvas2D = findByClass(container, "graph-explorer-view-2d");
    const context = canvas2D.getContext("2d");
    const lensButtons = walk(findByClass(container, "graph-explorer-lens-controls")).filter((element) => element.tagName === "button");
    const buttonFor = (lensId) => lensButtons.find((button) => button.textContent === lensId);

    // The fixture's own precondition: all three memberships are non-empty, so a channel that collapsed any
    // of the three into another would fail the per-node check below rather than passing vacuously.
    const classes = new Map(scene.nodes.map((node) => [
      node.id,
      lensPairClassFor(node, { primaryLensId: firstLensId, secondaryLensId: secondLensId }),
    ]));
    for (const expected of ["primary", "secondary", "both", null]) {
      assert.ok(
        [...classes.values()].includes(expected),
        `the fixture carries no node of membership ${expected}: the per-node check below would not test it`,
      );
    }

    let marker = context.arcs.length;
    buttonFor(firstLensId).dispatch("click", {});
    // One lens is no pair: every disc keeps its own kind hue, the drawing the page has always made.
    let hues = discHuesByNodeId(scene, context.arcs.slice(marker));
    assert.ok(hues.size > 0, "the 2D view drew nothing");
    for (const node of scene.nodes) {
      if (hues.has(node.id)) assert.equal(hues.get(node.id), hueForKind(node.kind), "a single lens painted a node in a hue other than its own kind's");
    }

    marker = context.arcs.length;
    buttonFor(secondLensId).dispatch("click", {});
    const lastDraw = context.arcs.slice(marker);
    hues = discHuesByNodeId(scene, lastDraw);
    const expectedRadius = new Map(scene.nodes.map((node) => [node.id, markForNode(node, { activeLensIds: [firstLensId, secondLensId] }).radius]));
    const { screenPositions } = projectSceneToScreen(scene, MOUNTED_VIEW_2D);
    for (const node of scene.nodes) {
      if (!hues.has(node.id)) continue;
      const membership = classes.get(node.id);
      const expectedHue = membership === null ? hueForKind(node.kind) : LENS_PAIR_HUES[membership];
      assert.equal(hues.get(node.id), expectedHue, `${node.id} was not drawn in the hue its membership in the pair gives it`);
      const position = screenPositions.get(node.id);
      const disc = lastDraw
        .filter((arc) => Math.abs(arc.x - position[0]) < 1e-9 && Math.abs(arc.y - position[1]) < 1e-9)
        .reduce((smallest, arc) => (arc.radius < smallest.radius ? arc : smallest));
      assert.equal(disc.radius, expectedRadius.get(node.id), `${node.id}'s radius left the combined rule a pair has always drawn`);
    }

    // Unpicking the second lens takes the channel back out: one lens is one lens again.
    marker = context.arcs.length;
    buttonFor(secondLensId).dispatch("click", {});
    hues = discHuesByNodeId(scene, context.arcs.slice(marker));
    for (const node of scene.nodes) {
      if (hues.has(node.id)) assert.equal(hues.get(node.id), hueForKind(node.kind), "a lens left unpicked kept painting a node in a pair hue");
    }
  } finally {
    explorer.unmount();
  }
});

test("the legend group that names the pair exists only while a pair is chosen, and names the view that carries it", async () => {
  const { split, firstLensId, secondLensId } = await withOverlappingLensEmphasis();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: split, reducedMotion: true });
  try {
    const legend = findByClass(container, "graph-explorer-legend");
    const lensButtons = walk(findByClass(container, "graph-explorer-lens-controls")).filter((element) => element.tagName === "button");
    const buttonFor = (lensId) => lensButtons.find((button) => button.textContent === lensId);
    const pairGroups = () => walk(legend).filter((element) => element.className === "graph-explorer-legend-group" && element.textContent.includes("lens pair"));

    assert.equal(pairGroups().length, 0, "the legend named a lens pair before any pair was chosen");
    buttonFor(firstLensId).dispatch("click", {});
    assert.equal(pairGroups().length, 0, "the legend named a lens pair while a single lens was chosen");

    buttonFor(secondLensId).dispatch("click", {});
    const [group] = pairGroups();
    assert.ok(group, "the legend names no group for the chosen pair");
    // The title names the view that carries the comparison, because only one of the two views draws it.
    assert.match(walk(group).find((element) => element.className === "graph-explorer-legend-title").textContent, /2D view/);
    const entries = walk(group).filter((element) => element.className === "graph-explorer-legend-entry");
    const entryTexts = entries.map((entry) => entry.textContent);
    assert.deepEqual(
      entryTexts,
      [`${firstLensId} alone`, `${secondLensId} alone`, `both ${firstLensId} and ${secondLensId}`],
      "the pair's legend entries do not name the three memberships",
    );
    // Each entry's swatch is painted in the very hue the 2D pass draws that membership in, read from the
    // mark table the renderers draw from -- never a colour this page chose for itself.
    const swatchHue = (index) => walk(entries[index]).find((element) => element.className === "graph-explorer-legend-swatch").style.background;
    assert.deepEqual(
      entries.map((_, index) => swatchHue(index)),
      [LENS_PAIR_HUES.primary, LENS_PAIR_HUES.secondary, LENS_PAIR_HUES.both],
      "a pair legend swatch is not the hue its membership is drawn in",
    );

    // Unpicking either lens takes the group back out: the legend explains the reading on the page, and a
    // single lens is not that reading.
    buttonFor(firstLensId).dispatch("click", {});
    assert.equal(pairGroups().length, 0, "the legend still named a pair after one of its two lenses was unpicked");
  } finally {
    explorer.unmount();
  }
});
