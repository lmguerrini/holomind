/** The second kind channel: the inner mark every renderer punches through a node's disc, read from the one
 *  table in `marks.mjs`. Four things are checked here, and each of them is the reason the table is shaped
 *  the way it is:
 *
 *  - it covers exactly the closed node-kind vocabulary, and every entry names a glyph this module builds;
 *  - no two kinds share a glyph, so the channel separates every pair without hue -- the point of having a
 *    second channel at all;
 *  - every glyph is convex and smaller than the disc it is punched through, so a mark is still a disc with
 *    a mark inside it and never a shape that reaches its own rim;
 *  - and the sixteen glyphs cover *different pixels* at the radius the document actually draws at, which is
 *    the claim the shape list alone does not make: at twelve pixels across, two different shapes can round
 *    to the same four pixels, and a channel that separates two kinds on paper but not on screen has not
 *    separated them. That last check reads the pixels through the reference rasteriser's own coverage rule
 *    (`polygonContainsPoint`), so it measures the geometry the renderers are handed rather than a second
 *    model of it. */

import { test } from "node:test";
import assert from "node:assert/strict";

import {
  BACKGROUND_HUE,
  INNER_MARK_CAP,
  INNER_MARK_GLYPHS,
  INNER_MARK_HUE,
  INNER_MARK_REACH,
  MARK_HUE_BY_KIND,
  MARK_INNER_BY_KIND,
  coversInnerMarkVocabulary,
  hueToRgba,
  innerMarkForKind,
  markForNode,
} from "graph-explorer/src/marks.mjs";
import { polygonContainsPoint, pixelColourAt, render } from "graph-explorer/src/raster.mjs";
import { GRAPH_NODE_KINDS } from "graph-explorer/src/vocabularies.mjs";
import { nodeRadiusPx } from "graph-explorer/src/scene-projection.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { createRenderer2D } from "graph-explorer/src/renderer2d.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const VIEW_2D = Object.freeze({ mode: "2d", viewport: { width: 640, height: 480 } });

/** The glyph each kind of the closed vocabulary draws, read off the shipped page and recorded here kind by
 *  kind: the vocabulary's own sixteen entries and the unknown glyph a kind outside it draws. It is the
 *  independent side of the mapping check below -- the module's own table is what that check reads through
 *  `markForNode`, so comparing a lookup back against the table it looked up in would prove nothing. */
const INNER_GLYPH_BY_KIND = Object.freeze({
  concept: "dot",
  symbol: "square",
  primitive: "diamond",
  operator: "triangle-up",
  topology: "triangle-down",
  lens: "triangle-right",
  ratio: "triangle-left",
  state: "bar-h",
  domain: "bar-v",
  work: "cross",
  author: "ex",
  tradition: "double-bar-h",
  edition: "double-bar-v",
  figure: "chevron-up",
  diagram: "chevron-down",
  UNKNOWN: "corner",
});

/** The pixels a kind's inner mark covers, as a sorted key list, at `radius` pixels per disc radius and
 *  with the mark's own centre at the given fractional offset inside its pixel cell -- a mark sits wherever
 *  the projection put it, so a glyph that only separates at one alignment has not separated anything. */
function coveredPixels(kind, radius, phase = 0) {
  const polygons = innerMarkForKind(kind).polygons.map((polygon) =>
    polygon.map(([x, y]) => [x * radius + phase, y * radius + phase]),
  );
  const reach = Math.ceil(radius * INNER_MARK_REACH) + 2;
  const covered = [];
  for (let dy = -reach; dy <= reach; dy += 1) {
    for (let dx = -reach; dx <= reach; dx += 1) {
      const x = dx + 0.5;
      const y = dy + 0.5;
      if (polygons.some((polygon) => polygonContainsPoint(polygon, x, y))) covered.push(`${dx},${dy}`);
    }
  }
  return covered.join(" ");
}

test("the inner-mark table covers exactly the closed node-kind vocabulary, and every entry names a glyph that exists", () => {
  assert.equal(coversInnerMarkVocabulary(), true);
  assert.equal(Object.keys(MARK_INNER_BY_KIND).length, GRAPH_NODE_KINDS.length);
  for (const kind of GRAPH_NODE_KINDS) {
    assert.ok(kind in MARK_INNER_BY_KIND, `${kind} carries no inner mark`);
    assert.ok(MARK_INNER_BY_KIND[kind] in INNER_MARK_GLYPHS, `${kind} names a glyph that does not exist`);
  }
  assert.equal(Object.keys(INNER_MARK_GLYPHS).length, GRAPH_NODE_KINDS.length, "the glyph table is not the vocabulary's size");
});

test("a table missing a kind, carrying an extra key, or naming a glyph that does not exist all fail the check", () => {
  const missing = { ...MARK_INNER_BY_KIND };
  delete missing[GRAPH_NODE_KINDS[0]];
  assert.equal(coversInnerMarkVocabulary(missing), false, "an unmapped kind must fail");

  const extra = { ...MARK_INNER_BY_KIND, "not-a-kind": "dot" };
  assert.equal(coversInnerMarkVocabulary(extra), false, "an extra key must fail");

  const typo = { ...MARK_INNER_BY_KIND, concept: "dot-that-does-not-exist" };
  assert.equal(coversInnerMarkVocabulary(typo), false, "a glyph name this module does not build must fail");
});

test("no two kinds share a glyph, so every pair of kinds is separable without hue", () => {
  const names = Object.values(MARK_INNER_BY_KIND);
  assert.equal(new Set(names).size, names.length, "two kinds carry the same inner mark");
  assert.equal(names.length, GRAPH_NODE_KINDS.length);
  // The hue channel and the shape channel are independent readings of the same kind: a table that got the
  // shapes right but the kind mapping wrong would still separate every pair, so the mapping is checked
  // against the vocabulary itself -- and against a reading of it recorded here, kind by kind, rather than
  // against the table the module looks the glyph up in. A kind that fell through to the unknown glyph, or
  // two kinds whose entries were swapped, would leave `new Set` above intact and still fail here.
  for (const kind of GRAPH_NODE_KINDS) {
    assert.equal(
      markForNode({ id: "n", kind, label: "n", emphasisByLens: {} }).inner.name,
      INNER_GLYPH_BY_KIND[kind],
      `a ${kind} node does not draw the glyph the shipped vocabulary gives it`,
    );
  }
});

test("a kind outside the vocabulary draws the UNKNOWN glyph, and never a neighbour's", () => {
  const unknown = innerMarkForKind("not-a-kind");
  assert.equal(unknown.name, MARK_INNER_BY_KIND.UNKNOWN);
  assert.equal(unknown.hue, INNER_MARK_HUE);
  assert.equal(unknown.hue, BACKGROUND_HUE, "the punch is drawn in the field's own colour or it is not a hole");
  assert.equal(innerMarkForKind(undefined).name, MARK_INNER_BY_KIND.UNKNOWN);
  assert.deepEqual(unknown.polygons, innerMarkForKind("UNKNOWN").polygons, "the fallback is not the vocabulary's own UNKNOWN glyph");
  assert.notDeepEqual(unknown.polygons, innerMarkForKind("concept").polygons, "an unrecognised kind drew a neighbour's glyph");
});

test("every glyph is convex, reaches no further than the table says, and stays well inside the disc", () => {
  for (const [name, polygons] of Object.entries(INNER_MARK_GLYPHS)) {
    assert.ok(polygons.length > 0, `${name} is an empty glyph`);
    for (const polygon of polygons) {
      assert.ok(polygon.length >= 3, `${name} carries a polygon with fewer than three vertices`);
      // Convexity: every cross product around the ring has the same sign. This is what lets the WebGL2
      // renderer fan-triangulate the same vertices the other three fill.
      const signs = new Set();
      for (let index = 0; index < polygon.length; index += 1) {
        const [ax, ay] = polygon[index];
        const [bx, by] = polygon[(index + 1) % polygon.length];
        const [cx, cy] = polygon[(index + 2) % polygon.length];
        signs.add(Math.sign((bx - ax) * (cy - by) - (by - ay) * (cx - bx)));
      }
      assert.equal(signs.size, 1, `${name} carries a non-convex polygon`);
      for (const [x, y] of polygon) {
        assert.ok(Math.hypot(x, y) <= INNER_MARK_CAP + 1e-9, `${name} reaches past the cap the table states`);
        assert.ok(
          Math.hypot(x, y) <= INNER_MARK_REACH * 1.35,
          `${name} reaches further past its nominal reach than its own corners explain`,
        );
      }
    }
  }
});

test("the sixteen glyphs cover different pixels at the radius the document draws at, so the channel survives rasterisation", () => {
  // `nodeRadiusPx` is the frozen radius rule: a base of six pixels for a node no lens emphasises, twelve for
  // one at the strongest emphasis the document records. Both are real radii the page draws marks at, and a
  // channel has to separate the kinds at both of them -- and at either of the two pixel alignments a mark's
  // centre can fall on.
  for (const radius of [nodeRadiusPx(undefined), nodeRadiusPx(1)]) {
    for (const phase of [0, 0.5]) {
      const patterns = new Map();
      for (const kind of GRAPH_NODE_KINDS) {
        const pattern = coveredPixels(kind, radius, phase);
        assert.notEqual(pattern, "", `${kind} draws no inner mark at all at radius ${radius}`);
        const twin = [...patterns.entries()].find(([, other]) => other === pattern);
        assert.equal(
          twin,
          undefined,
          `${kind} and ${twin?.[0]} cover the same pixels at radius ${radius}, phase ${phase}: their kinds are not separable without hue`,
        );
        patterns.set(kind, pattern);
      }
      assert.equal(patterns.size, GRAPH_NODE_KINDS.length);
    }
  }
});

test("the raster punches the kind's own glyph through the disc and leaves the disc's rim alone", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const raster = render(scene, VIEW_2D);
  // The node whose nearest neighbour on screen is furthest away: its own mark is the one no other mark can
  // cover, so a pixel read inside it is a fact about this mark's own disc and glyph.
  const drawn = [...raster.screenPositions.entries()];
  const [nodeId, position] = drawn
    .map(([id, at]) => [id, at, Math.min(...drawn.filter(([other]) => other !== id).map(([, other]) => Math.hypot(other[0] - at[0], other[1] - at[1])))])
    .sort((left, right) => right[2] - left[2])[0];
  const node = scene.nodes.find((candidate) => candidate.id === nodeId);
  const mark = markForNode(node);
  const radius = raster.nodeRadiusById.get(nodeId);
  assert.equal(radius, mark.radius);

  assert.deepEqual(
    pixelColourAt(raster, position[0], position[1]),
    [8, 8, 12, 255],
    "the mark's centre is not the hole the kind's own glyph punches",
  );
  // The rim is untouched: the glyph reaches half the radius at the very most, so the disc still reads as a
  // disc and the hit test -- which reads the radius and never the pixels -- still resolves the whole disc.
  const fill = hueToRgba(mark.hue);
  for (const [dx, dy] of [[0.75, 0], [-0.75, 0], [0, 0.75], [0, -0.75]]) {
    assert.deepEqual(
      pixelColourAt(raster, position[0] + radius * dx, position[1] + radius * dy),
      fill,
      `the mark is not its own kind's tint at ${dx},${dy} of its radius: the inner mark reached the rim`,
    );
  }
});

test("the Canvas2D renderer fills the same polygons, in the field's colour, after every disc it drew", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const { document: doc, container } = createFakeContainer();
  const canvas = doc.createElement("canvas");
  const context = canvas.getContext("2d");
  const renderer = createRenderer2D(canvas);
  const { screenPositions, radiusById } = renderer.draw(scene, VIEW_2D);

  // Every mark's own glyph, built from the same table the raster and the still read and scaled the way this
  // renderer scales it -- by the radius this frame drew the disc at, which already carries the backing
  // store's ratio. One `fill` per polygon, each in the field's own colour, in the scene's own node order.
  const expected = [];
  for (const node of scene.nodes) {
    const position = screenPositions.get(node.id);
    if (!position) continue;
    const radius = radiusById.get(node.id);
    for (const polygon of markForNode(node).inner.polygons) {
      expected.push(polygon.map(([x, y]) => [position[0] + x * radius, position[1] + y * radius]));
    }
  }
  assert.ok(expected.length > 0, "the golden scene asks this renderer for no inner mark at all");
  assert.equal(context.polygons.length, expected.length, "the Canvas2D renderer filled a different number of polygons from the table's own");
  context.polygons.forEach((polygon, index) => {
    assert.equal(polygon.fillStyle, INNER_MARK_HUE, "an inner mark was filled in a colour that is not the field's own");
    assert.deepEqual(polygon.points, expected[index], `inner mark ${index} is not the table's own polygon at the drawn radius`);
    // The pass is its own, after every disc: a glyph filled between two discs would be a glyph a later
    // neighbour could paint over, which is not the hole the other three renderers punch.
    assert.equal(polygon.arcsAtFill, context.arcs.length, "an inner mark was filled before every disc had been drawn");
  });
  // The discs themselves are untouched: one arc per drawn node, each in its own kind's tint, and not one
  // ring more than this frame's emphasis asked for.
  assert.equal(context.arcs.length, screenPositions.size, "the disc pass drew a different number of marks from the nodes it placed");
});
