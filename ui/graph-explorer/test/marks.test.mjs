import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import {
  BACKGROUND_HUE,
  EMPTY_EMPHASIS,
  LABEL_HUE,
  LABEL_MAX_WIDTH_PX,
  LABEL_ELLIPSIS,
  MARK_BASE_HUE,
  MARK_HUE_BY_KIND,
  RELATION_EMPHASIS_HUE,
  RELATION_EMPHASIS_WIDTH_PX,
  RELATION_HUE_BY_FAMILY,
  RELATION_STROKE_HUE,
  RELATION_STROKE_WIDTH_PX,
  coversNodeKindVocabulary,
  emphasisFromState,
  hueForKind,
  labelAnchorFor,
  labelTextFor,
  markForNode,
  nodeIsEmphasised,
  pixelRatioOf,
  relationIsEmphasised,
  strokeForRelation,
} from "graph-explorer/src/marks.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";
import { GRAPH_NODE_KINDS } from "graph-explorer/src/vocabularies.mjs";
import { nodeRadiusPx } from "graph-explorer/src/scene-projection.mjs";

const HEX_HUE = /^#[0-9a-f]{6}$/;

function node(overrides = {}) {
  return { id: "hm.concept.example", kind: "concept", label: "example", emphasisByLens: {}, ...overrides };
}

test("the mark table covers exactly the closed node-kind vocabulary: one entry per kind, no more, no less", () => {
  assert.equal(coversNodeKindVocabulary(MARK_HUE_BY_KIND), true);
  assert.equal(Object.keys(MARK_HUE_BY_KIND).length, GRAPH_NODE_KINDS.length);
  for (const kind of GRAPH_NODE_KINDS) assert.ok(kind in MARK_HUE_BY_KIND, `${kind} has no mark hue`);
});

test("a table missing a kind, and a table carrying an extra key, both fail the vocabulary check", () => {
  const missing = { ...MARK_HUE_BY_KIND };
  delete missing[GRAPH_NODE_KINDS[0]];
  assert.equal(coversNodeKindVocabulary(missing), false, "an unmapped kind must fail");

  const extra = { ...MARK_HUE_BY_KIND, "not-a-kind": "#ffffff" };
  assert.equal(coversNodeKindVocabulary(extra), false, "an extra key must fail");
});

test("every mark hue is a plain six-digit hue, and an unrecognised kind falls back to the vocabulary's own UNKNOWN tint", () => {
  for (const [kind, hue] of Object.entries(MARK_HUE_BY_KIND)) assert.match(hue, HEX_HUE, `${kind} carries no plain hue`);
  assert.equal(hueForKind("concept"), MARK_HUE_BY_KIND.concept);
  assert.equal(hueForKind("not-a-kind"), MARK_HUE_BY_KIND.UNKNOWN);
  assert.equal(hueForKind(undefined), MARK_HUE_BY_KIND.UNKNOWN);
});

test("a mark is a disc whose radius is the shared base-plus-lens-emphasis rule, and never a position", () => {
  for (const kind of GRAPH_NODE_KINDS) {
    const mark = markForNode(node({ kind }));
    assert.equal(mark.shape, "disc");
    assert.equal(mark.radius, nodeRadiusPx(undefined));
    assert.equal(mark.hue, MARK_HUE_BY_KIND[kind]);
  }
  const emphasised = markForNode(node({ kind: "primitive", emphasisByLens: { lens: 1 } }), { activeLensId: "lens" });
  assert.equal(emphasised.radius, nodeRadiusPx(1));
  assert.ok(emphasised.radius > markForNode(node({ kind: "primitive" })).radius);
  assert.equal("position" in markForNode(node()), false, "a mark carries no position of its own: the scene's is the only one");
});

test("a pair of lenses draws every node at the strongest emphasis either of them records, through this one table", () => {
  // What a two-lens comparison draws. Both views are handed both lens ids, and the mark for a node is the
  // strongest emphasis either lens records for it -- so a reader looking at a comparison sees what the pair
  // jointly marks out, and no node is dimmed because the lens that carries its number is the second of the
  // two. The reading lives here, in the one table both renderers draw from, rather than in either of them.
  const node_ = node({ kind: "primitive", emphasisByLens: { "lens.a": 1, "lens.b": 0.5, "lens.c": 0.25 } });
  const both = markForNode(node_, { activeLensIds: ["lens.a", "lens.b"] });
  assert.equal(both.radius, nodeRadiusPx(1), "the pair drew a node below the stronger of its two emphases");
  assert.deepEqual(
    markForNode(node_, { activeLensIds: ["lens.b", "lens.a"] }),
    both,
    "the order the pair was given in changed the mark it drew",
  );
  // The node the weaker lens alone carries is still drawn -- at that lens's own emphasis, not at nothing.
  const weakerOnly = node({ kind: "primitive", emphasisByLens: { "lens.b": 0.5 } });
  assert.equal(markForNode(weakerOnly, { activeLensIds: ["lens.a", "lens.b"] }).radius, nodeRadiusPx(0.5));
  assert.equal(markForNode(weakerOnly, { activeLensIds: ["lens.a"] }).radius, nodeRadiusPx(undefined), "a lens that records no emphasis for a node emphasised it anyway");
  // A single-entry list is not a comparison, and it reads exactly as that one lens does.
  assert.equal(markForNode(node_, { activeLensIds: ["lens.b"] }).radius, markForNode(node_, { activeLensId: "lens.b" }).radius);
  // A caller that passes both has the list win: a comparison is drawn as the pair it names, never as one of
  // them plus whatever the other option happened to carry.
  assert.equal(markForNode(node_, { activeLensId: "lens.c", activeLensIds: ["lens.a"] }).radius, nodeRadiusPx(1));
  // No pair at all is the single-lens reading, and no lens is the base mark -- the two paths the comparison
  // falls through to, pinned so the pair cannot leak into a frame that is not comparing.
  assert.equal(markForNode(node_, { activeLensId: "lens.c" }).radius, nodeRadiusPx(0.25));
  assert.equal(markForNode(node_, { activeLensIds: [] }).radius, nodeRadiusPx(undefined), "an empty pair emphasised a node, so a comparison of nothing drew something");
  assert.equal(markForNode(node_).radius, nodeRadiusPx(undefined));
  // A number that is not a number is not an emphasis: the pair takes the strongest *recorded* emphasis and
  // invents none for an entry a document left malformed.
  const malformed = node({ kind: "primitive", emphasisByLens: { "lens.a": "1", "lens.b": 0.5 } });
  assert.equal(markForNode(malformed, { activeLensIds: ["lens.a", "lens.b"] }).radius, nodeRadiusPx(0.5));
});

test("a ring is drawn only when the node is selected or otherwise emphasised", () => {
  assert.equal(markForNode(node()).ring, null);
  assert.equal(markForNode(node(), { selected: true }).ring.width > 0, true);
  assert.equal(markForNode(node(), { emphasised: true }).ring.width > 0, true);
  assert.equal(markForNode(node(), { selected: true }).radius, markForNode(node()).radius, "a ring never resizes the disc it surrounds");
});

test("a relation's stroke is plain, or the one emphasised stroke -- never keyed on the relation's own family", () => {
  const plain = strokeForRelation({ id: "r1", family: "cites" });
  const alsoPlain = strokeForRelation({ id: "r2", family: "encodes" });
  assert.deepEqual(plain, alsoPlain);
  assert.equal(plain.width, RELATION_STROKE_WIDTH_PX);
  assert.equal(plain.hue, RELATION_STROKE_HUE);
  const emphasised = strokeForRelation({ id: "r1", family: "cites" }, { emphasised: true });
  assert.equal(emphasised.width, RELATION_EMPHASIS_WIDTH_PX);
  assert.equal(emphasised.hue, RELATION_EMPHASIS_HUE);
  assert.ok(emphasised.width > plain.width);
});

test("the emphasis predicates single out exactly what the emphasis names", () => {
  const emphasis = { selectedId: "a", selectedRelationId: "r1", pathNodeIds: ["b"], pathRelationIds: ["r2"], expansionNodeIds: ["c"] };
  assert.equal(nodeIsEmphasised(emphasis, "b"), true);
  assert.equal(nodeIsEmphasised(emphasis, "c"), true);
  assert.equal(nodeIsEmphasised(emphasis, "a"), false, "the selected node is not path- or expansion-emphasised");
  assert.equal(nodeIsEmphasised(emphasis, "zz"), false);
  assert.equal(relationIsEmphasised(emphasis, "r1"), true);
  assert.equal(relationIsEmphasised(emphasis, "r2"), true);
  assert.equal(relationIsEmphasised(emphasis, "r3"), false);
  assert.equal(nodeIsEmphasised(EMPTY_EMPHASIS, "a"), false);
});

test("the emphasis a controller state implies carries the selection, the last replay and the last expansion", () => {
  assert.deepEqual(emphasisFromState({}), {
    selectedId: null,
    selectedRelationId: null,
    pathNodeIds: [],
    pathRelationIds: [],
    expansionNodeIds: [],
  });
  const emphasis = emphasisFromState({
    selectedId: "n1",
    selectedRelationId: null,
    lastReplay: { nodeIds: ["n1", "n2"], relationIds: ["r1"] },
    lastExpansion: { nodeIds: ["n3"] },
  });
  assert.equal(emphasis.selectedId, "n1");
  assert.deepEqual(emphasis.pathNodeIds, ["n1", "n2"]);
  assert.deepEqual(emphasis.pathRelationIds, ["r1"]);
  assert.deepEqual(emphasis.expansionNodeIds, ["n3"]);
  const relationSelected = emphasisFromState({ selectedId: "r9", selectedRelationId: "r9" });
  assert.equal(relationSelected.selectedId, null, "a selected relation does not also read as a selected node");
  assert.equal(relationSelected.selectedRelationId, "r9");
});

test("a label is the node's own, cut with an ellipsis past the fixed width, and the anchor sits one radius out", () => {
  assert.equal(labelTextFor(node({ label: "a short label" })), "a short label");
  assert.equal(labelTextFor(node({ label: "" })), "");
  assert.equal(labelTextFor({ id: "x", kind: "concept" }), "");
  const long = "x".repeat(1000);
  const cut = labelTextFor(node({ label: long }));
  assert.ok(cut.endsWith(LABEL_ELLIPSIS));
  assert.ok(cut.length < long.length);
  assert.ok(cut.length * 9 * 0.6 <= LABEL_MAX_WIDTH_PX + 1, "the cut label stays inside the fixed width");
  const mark = markForNode(node());
  assert.deepEqual(labelAnchorFor(mark, [100, 200]), [100 + mark.radius + 2, 203]);
  assert.deepEqual(labelAnchorFor({ radius: 6 }, [100, 200]), [108, 203], "the anchor follows the mark's own radius");
});

test("the table's constants are CSS pixels: a ratio-scaled draw scales the anchor's own offsets with it", () => {
  // The one decision this pins: every constant this table gives means CSS pixels, so a renderer drawing
  // into a backing store scaled by a device pixel ratio multiplies each one by that ratio -- the label
  // anchor's gap and baseline offset included -- rather than letting it shrink with the layout.
  assert.deepEqual(labelAnchorFor({ radius: 6 }, [100, 200], 1), [108, 203], "ratio 1 is the anchor itself");
  assert.deepEqual(labelAnchorFor({ radius: 6 }, [100, 200], 2), [116, 206], "ratio 2 doubles the offsets, not the position");
  assert.deepEqual(labelAnchorFor({ radius: 6 }, [100, 200], 1.5), [112, 204.5], "a fractional ratio scales the same way");
});

test("pixelRatioOf answers the ratio a view carries, and 1 for every view that carries none", () => {
  assert.equal(pixelRatioOf({}), 1);
  assert.equal(pixelRatioOf({ pixelRatio: undefined }), 1);
  assert.equal(pixelRatioOf({ pixelRatio: null }), 1);
  assert.equal(pixelRatioOf(undefined), 1);
  assert.equal(pixelRatioOf({ pixelRatio: 2 }), 2);
  assert.equal(pixelRatioOf({ pixelRatio: 1.5 }), 1.5);
  assert.equal(pixelRatioOf({ pixelRatio: 0 }), 1, "a zero ratio is no ratio to draw at");
  assert.equal(pixelRatioOf({ pixelRatio: -2 }), 1, "a negative ratio is no ratio to draw at");
  assert.equal(pixelRatioOf({ pixelRatio: Number.NaN }), 1);
  assert.equal(pixelRatioOf({ pixelRatio: "2" }), 1, "a ratio that is not a number is no ratio to draw at");
});

test("the untinted light mark is still the vocabulary's own UNKNOWN hue, and it is a light mark on the dark field", () => {
  assert.equal(MARK_HUE_BY_KIND.UNKNOWN, MARK_BASE_HUE);
  const channel = (hue, index) => Number.parseInt(hue.slice(1), 16) >> (index * 8) & 0xff;
  for (const hue of Object.values(MARK_HUE_BY_KIND)) {
    assert.ok(channel(hue, 0) + channel(hue, 1) + channel(hue, 2) > 3 * 200, `${hue} is not a light tint`);
  }
});

// ---------------------------------------------------------------------------------------------
// The kind channel, as a measured separation rather than a nominal one
// ---------------------------------------------------------------------------------------------

/** The three channels of a six-digit hue, red first. */
function channels(hue) {
  const value = Number.parseInt(hue.slice(1), 16);
  return [(value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff];
}

/** How far apart two hues are in the largest channel -- the Chebyshev distance between their RGB triples,
 *  which is the separation a reader gets from a nine-pixel swatch or a six-pixel disc: two hues that differ
 *  by this much in at least one channel are told apart at a glance, and two that do not are not. */
function separation(one, other) {
  const [a, b] = [channels(one), channels(other)];
  return Math.max(...a.map((value, index) => Math.abs(value - b[index])));
}

/** The closest pair in a table of hues, and how close it is -- found rather than named, so the assertion
 *  below cannot go stale when a hue moves: it reports the pair a reader would actually confuse. */
function closestPair(table) {
  const entries = Object.entries(table);
  let closest = { first: null, second: null, distance: Infinity };
  for (let first = 0; first < entries.length; first += 1) {
    for (let second = first + 1; second < entries.length; second += 1) {
      const distance = separation(entries[first][1], entries[second][1]);
      if (distance < closest.distance) closest = { first: entries[first][0], second: entries[second][0], distance };
    }
  }
  return closest;
}

/** The contrast ratio between two hues, as WCAG defines it. */
function contrastRatio(one, other) {
  const luminance = (hue) => {
    const [red, green, blue] = channels(hue).map((channel) => {
      const fraction = channel / 255;
      return fraction <= 0.03928 ? fraction / 12.92 : ((fraction + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
  };
  const [lighter, darker] = [luminance(one), luminance(other)].sort((a, b) => b - a);
  return (lighter + 0.05) / (darker + 0.05);
}

test("the kind hues are packed so that the closest pair is 31/255 apart, and the pair is named", () => {
  // The measured half of the kind channel. Before this work the closest two kinds were `concept` and
  // `figure` at 1/255 -- a difference no reader can see, on a channel the legend asks them to read -- and
  // the number below is what replaced it. It is asserted exactly, with the pair, so that a later change to
  // any hue has to keep the floor rather than quietly reintroduce a pair a reader cannot separate.
  const closest = closestPair(MARK_HUE_BY_KIND);
  assert.ok(
    closest.distance >= 31,
    `${closest.first} and ${closest.second} are only ${closest.distance}/255 apart in the largest channel: the two kinds are not separable at a glance`,
  );
  assert.equal(closest.distance, 31, "the kind table's closest pair moved: the number in this test and in the mark table's own comment describe the table that ships");
  assert.deepEqual(
    [closest.first, closest.second].sort(),
    ["concept", "domain"],
    "the kind table's closest pair is no longer the concept/domain pair the mark table names",
  );
  // Every other pair is at least as far apart as the closest one, which is what makes the number a floor
  // under every kind pair a reader can be shown rather than a fact about one pair.
  for (const [kind, hue] of Object.entries(MARK_HUE_BY_KIND)) {
    for (const [otherKind, otherHue] of Object.entries(MARK_HUE_BY_KIND)) {
      if (kind >= otherKind) continue;
      assert.ok(separation(hue, otherHue) >= 31, `${kind} and ${otherKind} are closer than the floor`);
    }
  }
  // And the floor is not bought by a dark mark or by a hue the label ink disappears into: every kind hue
  // is light (each channel at least 150 of 255), clears 9.3:1 against the field -- `ratio`'s `#db98f9` is
  // the least of them at 9.40:1 -- and stays under 3:1 from the label ink, which is the pair the plate
  // exists to fix and the reason the mark is never the surface a label is read on.
  for (const [kind, hue] of Object.entries(MARK_HUE_BY_KIND)) {
    for (const channel of channels(hue)) assert.ok(channel >= 150, `${kind}'s hue ${hue} is not a light mark on the dark field`);
    assert.ok(contrastRatio(hue, BACKGROUND_HUE) >= 9.3, `${kind}'s hue ${hue} is under 9.3:1 against the field`);
    assert.ok(contrastRatio(hue, LABEL_HUE) < 3, `${kind}'s hue ${hue} reaches 3:1 from the label ink, so a disc can dissolve into the label on it`);
  }
});

/** The colour the stylesheet paints the raised surface the legend's swatches sit on, read from the
 *  stylesheet so the contrast below is the one a reader actually gets rather than one this file assumes. */
async function legendSurfaceHue() {
  const css = await readFile(packagePath("src", "explorer.css"), "utf8");
  const match = /--graph-explorer-surface-raised:\s*(#[0-9a-fA-F]{6})\s*;/.exec(css);
  assert.ok(match, "explorer.css no longer declares the raised surface the legend's swatches are read against");
  return match[1];
}

test("the family hues are packed so that the closest pair is 35/255 apart, and every one of them is readable on both surfaces", async () => {
  const LEGEND_SURFACE_HUE = await legendSurfaceHue();
  const closest = closestPair(RELATION_HUE_BY_FAMILY);
  assert.ok(
    closest.distance >= 35,
    `${closest.first} and ${closest.second} are only ${closest.distance}/255 apart in the largest channel: the two families are not separable at a glance`,
  );
  assert.deepEqual(
    [closest.first, closest.second].sort(),
    ["combines_with", "opposes"],
    "the family table's closest pair is no longer the combines_with/opposes pair the mark table names",
  );
  // Every family hue a document can draw -- the vocabulary's own UNKNOWN fallback aside -- clears 6.6:1
  // against the field the strokes are drawn on and 5.9:1 against the raised surface the legend's swatches
  // sit on; UNKNOWN, which stands for a family outside the closed vocabulary rather than for a family,
  // clears 4:1 on both.
  for (const [family, hue] of Object.entries(RELATION_HUE_BY_FAMILY)) {
    const floor = family === "UNKNOWN" ? 4 : 6.6;
    assert.ok(contrastRatio(hue, BACKGROUND_HUE) >= floor, `${family}'s hue ${hue} is under ${floor}:1 against the field the strokes are drawn on`);
    assert.ok(contrastRatio(hue, LEGEND_SURFACE_HUE) >= (family === "UNKNOWN" ? 4 : 5.9), `${family}'s hue ${hue} is unreadable on the surface the legend sits on`);
  }
});
