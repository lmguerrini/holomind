import { test } from "node:test";
import assert from "node:assert/strict";

import {
  EMPTY_EMPHASIS,
  LABEL_MAX_WIDTH_PX,
  LABEL_ELLIPSIS,
  MARK_BASE_HUE,
  MARK_HUE_BY_KIND,
  RELATION_EMPHASIS_HUE,
  RELATION_EMPHASIS_WIDTH_PX,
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
