import { test } from "node:test";
import assert from "node:assert/strict";

import { LEGEND_GROUP_OPEN, isWellFormedSvg, renderSVG } from "graph-explorer/scripts/svg.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { createRenderer2D } from "graph-explorer/src/renderer2d.mjs";
import {
  BACKGROUND,
  render as referenceRaster,
  drawnEdgeSample,
  pixelColourAt,
  polygonContainsPoint,
} from "graph-explorer/src/raster.mjs";
import {
  EMPTY_EMPHASIS,
  BACKGROUND_HUE,
  MARK_BASE_HUE,
  RELATION_EMPHASIS_HUE,
  RELATION_EMPHASIS_WIDTH_PX,
  RELATION_STROKE_HUE,
  emphasisFromState,
  hueForKind,
  hueToRgba,
  innerMarkForKind,
  labelAnchorFor,
  labelTextFor,
  legendMembersOf,
  markForNode,
} from "graph-explorer/src/marks.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

const VIEW_2D = Object.freeze({ mode: "2d" });
const CIRCLE_PATTERN = /<circle cx="(-?[\d.]+)" cy="(-?[\d.]+)" r="(-?[\d.]+)"([^/]*)\/>/g;
// A label's `<text>` carries the run's own plate constraint after its baseline (`textLength` and
// `lengthAdjust`, see `scripts/svg.mjs`), and a legend key carries its hue there. `rest` is whatever
// attributes follow the baseline, so the pattern reads both without any of them being named here.
const TEXT_PATTERN = /<text x="(-?[\d.]+)" y="(-?[\d.]+)"([^>]*)>([^<]*)<\/text>/g;
const LINE_PATTERN = /<line x1="(-?[\d.]+)" y1="(-?[\d.]+)" x2="(-?[\d.]+)" y2="(-?[\d.]+)"([^/]*)\/>/g;

function matches(pattern, text, keys) {
  return [...text.matchAll(pattern)].map((match) => {
    const found = {};
    keys.forEach((key, index) => {
      found[key] = Number(match[index + 1]);
    });
    found.rest = match[keys.length + 1];
    return found;
  });
}

function circlesOf(svg) {
  return matches(CIRCLE_PATTERN, svg, ["cx", "cy", "r"]);
}

function textsOf(svg) {
  return [...svg.matchAll(TEXT_PATTERN)].map((match) => ({
    x: Number(match[1]),
    y: Number(match[2]),
    rest: match[3],
    text: match[4],
  }));
}

/** The still's own `<text>` elements that belong to the scene -- every label and enclosure name -- with
 *  the legend's own keys taken out. The legend is always the last group in the document, so the split is
 *  at its opening tag and nothing else: a check that counts labels counts labels. (The legend's own
 *  members and hues are held to the scene on their own terms in the family-channel suite, which checks
 *  the mounted explorer's legend and the still's against the same reading of the document.) */
function sceneTextsOf(svg) {
  const open = svg.indexOf(LEGEND_GROUP_OPEN);
  return textsOf(open === -1 ? svg : svg.slice(0, open));
}

function linesOf(svg) {
  return matches(LINE_PATTERN, svg, ["x1", "y1", "x2", "y2"]);
}

const POLYGON_PATTERN = /<polygon points="([^"]*)" fill="(#[0-9a-f]{6})" \/>/g;

function polygonsOf(svg) {
  return [...svg.matchAll(POLYGON_PATTERN)].map((match) => ({ points: match[1], fill: match[2] }));
}

/** Everything of a still that is not its legend: the scene's own marks, edges and labels. The legend is
 *  always the last group in the document, so the split is at its opening tag and nothing else. */
function sceneSectionOf(svg) {
  const open = svg.indexOf(LEGEND_GROUP_OPEN);
  return open === -1 ? svg : svg.slice(0, open);
}

function sameColour(a, b) {
  return a !== null && a[0] === b[0] && a[1] === b[1] && a[2] === b[2];
}

/** The node whose nearest neighbour on screen is furthest away: the one node whose own mark no other
 *  mark can cover, so a pixel read at its centre is a fact about its own disc. */
function mostIsolatedNode(raster) {
  const drawn = [...raster.screenPositions.entries()];
  let best = null;
  let bestDistance = -1;
  for (const [id, position] of drawn) {
    let nearest = Infinity;
    for (const [otherId, other] of drawn) {
      if (otherId === id) continue;
      nearest = Math.min(nearest, Math.hypot(other[0] - position[0], other[1] - position[1]));
    }
    if (nearest > bestDistance) {
      bestDistance = nearest;
      best = id;
    }
  }
  return best;
}

test("the raster and the SVG draw the same disc at the same radius for every node of the same scene", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const raster = referenceRaster(scene, VIEW_2D);
  const svg = renderSVG(scene, VIEW_2D);
  const circles = circlesOf(svg);
  assert.equal(circles.length, scene.nodes.length, "the SVG drew a different number of marks from the nodes the scene carries");

  for (const node of scene.nodes) {
    const [x, y] = raster.screenPositions.get(node.id);
    const circle = circles.find((candidate) => Math.abs(candidate.cx - x) < 0.006 && Math.abs(candidate.cy - y) < 0.006);
    assert.ok(circle, `no SVG mark sits where the raster drew ${node.id}`);
    const radius = raster.nodeRadiusById.get(node.id);
    assert.equal(circle.r, radius, `${node.id} is drawn at a different radius in the two renderings`);
    assert.equal(radius, markForNode(node).radius);
  }
});

test("the raster's marks are discs, and the SVG draws the same shape", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const raster = referenceRaster(scene, VIEW_2D);
  const node = scene.nodes.find((candidate) => candidate.id === mostIsolatedNode(raster));
  const position = raster.screenPositions.get(node.id);
  const radius = raster.nodeRadiusById.get(node.id);
  const fill = hueToRgba(markForNode(node).hue);

  // The mark's own kind tint, read in the annulus between the inner mark's own reach and the rim -- the
  // outer third of the disc, which no glyph reaches into (`INNER_MARK_CAP`, checked in the inner-mark
  // suite). The exact centre is no longer this mark's fill: it carries the second kind channel, and the
  // check that it does is the next test.
  for (const [dx, dy] of [[0.75, 0], [-0.75, 0], [0, 0.75], [0, -0.75]]) {
    assert.ok(
      sameColour(pixelColourAt(raster, position[0] + radius * dx, position[1] + radius * dy), fill),
      `the mark is not its own kind's tint at ${dx},${dy} of its own radius`,
    );
  }
  // A square of this half-extent would cover the diagonal corner; a disc does not.
  const diagonal = Math.round(radius * 0.9);
  assert.ok(
    !sameColour(pixelColourAt(raster, position[0] + diagonal, position[1] + diagonal), fill),
    "the raster's mark covers its own bounding box's corner: it is not a disc",
  );
  assert.ok(sameColour(pixelColourAt(raster, position[0] + radius - 1, position[1]), fill), "the mark stops short of its own radius");

  const circle = circlesOf(renderSVG(scene, VIEW_2D)).find(
    (candidate) => Math.abs(candidate.cx - position[0]) < 0.006 && Math.abs(candidate.cy - position[1]) < 0.006,
  );
  assert.ok(circle, "the SVG draws no mark where the raster drew this node");
  assert.equal(circle.r, radius, "the two renderings disagree on this node's radius");
});

test("the still punches the same inner mark through every disc that the raster fills, vertex for vertex", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const raster = referenceRaster(scene, VIEW_2D);
  const svg = renderSVG(scene, VIEW_2D);
  const sceneSection = sceneSectionOf(svg);
  const polygons = polygonsOf(sceneSection);
  assert.ok(polygons.length > 0, "the still draws no inner mark at all: the second kind channel is missing");
  // The still's own pass, after every disc: a `<polygon>` written before a `<circle>` would be a hole a
  // later mark could paint over, which is not the hole the other three renderers punch.
  assert.ok(
    sceneSection.lastIndexOf("<circle") < sceneSection.indexOf("<polygon"),
    "the still writes an inner mark before a disc: a mark can be painted over its own kind's hole",
  );

  // One list of vertices per scene node, in the scene's own order, built from the mark table the raster and
  // both browser renderers are handed -- the same reading of the same table, so a still that perturbed a
  // vertex, dropped a polygon or reordered them would not match. The seconds pass of the Canvas2D renderer
  // and the triangle pass of the WebGL2 one are held to this same list by their own suites.
  const expected = [];
  for (const node of scene.nodes) {
    const position = raster.screenPositions.get(node.id);
    if (!position) continue; // a node this view never placed draws no mark, exactly as the still leaves it.
    const radius = raster.nodeRadiusById.get(node.id);
    const inner = markForNode(node).inner;
    assert.equal(inner.hue, BACKGROUND_HUE, "a still's inner mark is not drawn in the field's own colour");
    for (const polygon of inner.polygons) {
      expected.push({
        points: polygon
          .map(([x, y]) => `${(position[0] + x * radius).toFixed(2)},${(position[1] + y * radius).toFixed(2)}`)
          .join(" "),
        fill: inner.hue,
      });
    }
  }
  assert.deepEqual(polygons, expected, "the still's inner marks are not the raster's own, vertex for vertex");

  // And the raster really fills them: at the isolated mark's centre there is the field's own colour, not the
  // mark's tint -- the hole the still's polygon cuts, cut into the buffer too.
  const isolated = mostIsolatedNode(raster);
  const position = raster.screenPositions.get(isolated);
  assert.ok(
    sameColour(pixelColourAt(raster, position[0], position[1]), BACKGROUND),
    "the raster painted the kind's tint over its own kind's inner mark",
  );
  assert.ok(
    !sameColour(pixelColourAt(raster, position[0], position[1]), hueToRgba(markForNode(scene.nodes.find((n) => n.id === isolated)).hue)),
    "the raster's marks carry no second kind channel at all",
  );
  assert.ok(
    polygonContainsPoint(
      markForNode(scene.nodes.find((n) => n.id === isolated)).inner.polygons[0].map(([x, y]) => [
        position[0] + x * raster.nodeRadiusById.get(isolated),
        position[1] + y * raster.nodeRadiusById.get(isolated),
      ]),
      position[0],
      position[1],
    ),
    "the isolated node's own glyph does not cover its own centre: the punch checked above is a coincidence",
  );
});

test("the still's legend swatches carry the kind's inner mark as well as its hue", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const svg = renderSVG(scene, VIEW_2D);
  const legend = svg.slice(svg.indexOf(LEGEND_GROUP_OPEN));
  const { kinds, families } = legendMembersOf(scene);

  // Every swatch row in document order, each with the polygons that follow it: a swatch's inner mark is
  // written immediately after the swatch's own `<rect>` and before the next one, so the pairing is a fact
  // about the document rather than about a layout the test recomputes.
  const rows = [];
  for (const [, tag, attributes] of legend.matchAll(/<(rect|polygon) ([^>]*?)\s*\/>/g)) {
    if (tag === "rect") {
      // The block's own plate is a rect too, and it is not a swatch: a swatch is the 9x9 square a mark's
      // bounding box occupies, which is the shape and the pairing this check is about.
      if (!/width="9" height="9"/.test(attributes)) continue;
      rows.push({ attributes, points: [] });
    } else {
      rows[rows.length - 1].points.push(attributes.match(/points="([^"]*)"/)[1]);
    }
  }
  assert.equal(rows.length, kinds.length + families.length, "the legend no longer keys every kind and family");

  const kindRows = rows.slice(0, kinds.length);
  kindRows.forEach((row, index) => {
    const swatchY = Number(row.attributes.match(/y="([\d.]+)"/)[1]);
    // A legend swatch stands for the 9×9 square a mark's bounding box occupies, with the swatch's own
    // half-size standing where a mark's radius stands -- so the entry's glyph is the mark's own vertices at
    // 4.5 pixels per unit, centred on the swatch, and never a second drawing of the same idea.
    assert.deepEqual(
      row.points,
      innerMarkForKind(kinds[index]).polygons.map((polygon) =>
        polygon.map(([x, y]) => `${(12.5 + x * 4.5).toFixed(2)},${(swatchY + 4.5 + y * 4.5).toFixed(2)}`).join(" "),
      ),
      `${kinds[index]}'s legend swatch does not carry that kind's own inner mark`,
    );
    assert.ok(legend.includes(`fill="${BACKGROUND_HUE}"`), "the swatch's inner mark is not drawn in the field's own colour");
  });
  // The family swatches are untouched: no family carries a kind, so no family row draws a polygon, and the
  // family channel stays exactly the hue channel it has always been.
  for (const row of rows.slice(kinds.length)) {
    assert.deepEqual(row.points, [], `a relation family's swatch grew a kind channel: ${row.attributes}`);
  }
});

test("the same emphasis draws the same ring in the raster and the SVG, and rings nothing else", async () => {
  const controller = createExplorerController(await loadGoldenDocument());
  const scene = controller.scene;
  const selectedId = "hm.primitive.yijing.trigrams.qian";
  controller.select(selectedId);
  const emphasis = emphasisFromState(controller.state);

  const raster = referenceRaster(scene, VIEW_2D, { emphasis });
  const svg = renderSVG(scene, VIEW_2D, { emphasis });
  const circles = circlesOf(svg);
  const rings = circles.filter((circle) => circle.rest.includes('fill="none"'));
  assert.equal(rings.length, 1, "the SVG rang a mark the emphasis did not single out");

  const position = raster.screenPositions.get(selectedId);
  const radius = raster.nodeRadiusById.get(selectedId);
  assert.equal(rings[0].cx, Number(position[0].toFixed(2)));
  assert.equal(rings[0].cy, Number(position[1].toFixed(2)));
  assert.equal(rings[0].r, Number((radius + 1).toFixed(2)), "the ring sits outside the disc, at the same radius in both");
  assert.ok(
    sameColour(pixelColourAt(raster, position[0] + radius + 1, position[1]), hueToRgba(String(rings[0].rest.match(/stroke="(#[0-9a-f]{6})"/)[1]))),
    "the raster painted no ring where the SVG drew one",
  );
  assert.equal(circles.length, scene.nodes.length + 1, "the SVG drew a mark the scene does not carry");
});

test("a lens's emphasis scales a node's radius the same way in the raster and the SVG", async () => {
  const controller = createExplorerController(await loadGoldenDocument());
  const scene = controller.scene;
  const lensId = scene.lensStates.find((lens) => Object.keys(lens.emphasis ?? {}).length > 0)?.lensId;
  assert.ok(lensId, "the golden scene carries no emphasised lens to draw");
  controller.compare([lensId]);
  const raster = referenceRaster(scene, VIEW_2D, { activeLensId: lensId });
  const svg = renderSVG(scene, VIEW_2D, { activeLensId: lensId });
  const circles = circlesOf(svg);

  let scaled = 0;
  for (const node of scene.nodes) {
    const [x, y] = raster.screenPositions.get(node.id);
    const circle = circles.find((candidate) => Math.abs(candidate.cx - x) < 0.006 && Math.abs(candidate.cy - y) < 0.006);
    assert.ok(circle);
    const expected = markForNode(node, { activeLensId: lensId }).radius;
    assert.equal(circle.r, expected, `${node.id} disagrees between the two renderings under the lens`);
    assert.equal(raster.nodeRadiusById.get(node.id), expected);
    if (expected > markForNode(node).radius) scaled += 1;
  }
  assert.ok(scaled > 0, "the chosen lens emphasised no node: the check proved nothing");
});

test("the raster records the placement pass's own runs, and the SVG draws the same text at the same place", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const raster = referenceRaster(scene, VIEW_2D);
  const svg = renderSVG(scene, VIEW_2D);
  const texts = sceneTextsOf(svg);

  // The placement pass is the only thing that decides where a label goes, and both renderings go through
  // it: the raster records its runs, the SVG draws them. They are the same runs, in the same order, at the
  // same coordinates -- the raster's own record is what the still would draw.
  assert.equal(raster.textRuns.length, texts.length, "the two renderings recorded a different number of labels");
  const labelled = scene.nodes.filter((node) => labelTextFor(node).length > 0);
  assert.equal(raster.presentation.labelRuns.length, labelled.length, "the placement pass dropped a label the scene carries");
  assert.equal(raster.presentation.clusterRuns.length, scene.clusters.all.length, "the placement pass encloses a different number of clusters from the ones the scene carries");

  raster.textRuns.forEach((run, index) => {
    assert.equal(texts[index].text, run.text, "the two renderings disagree on a label's own text");
    assert.deepEqual(
      [texts[index].x, texts[index].y],
      [Number(run.x.toFixed(2)), Number(run.y.toFixed(2))],
      "the two renderings put the same label in different places",
    );
  });

  // Every node run belongs to a node of the scene, and every one of them is on a plate of its own that no
  // other plate overlaps and no label's ink escapes -- the property the whole placement exists for, checked
  // on the runs both renderings actually used.
  const byId = new Map(raster.presentation.labelRuns.map((run) => [run.nodeId, run]));
  for (const node of labelled) {
    const run = byId.get(node.id);
    assert.ok(run, `${node.id} carries a label the placement pass never placed`);
    assert.equal(run.text.length > 0, true);
    assert.ok(run.plate.width > 0 && run.plate.height > 0);
    assert.ok(
      run.plate.x >= 0 && run.plate.y >= 0 && run.plate.x + run.plate.width <= 640 && run.plate.y + run.plate.height <= 480,
      `${node.id}'s label plate leaves the frame`,
    );
    assert.equal(run.overlaps, 0, `${node.id}'s label could not be placed clear of everything else`);
  }
  const plates = [...raster.presentation.labelRuns, ...raster.presentation.clusterRuns].map((run) => run.plate);
  for (let i = 0; i < plates.length; i += 1) {
    for (let j = i + 1; j < plates.length; j += 1) {
      const a = plates[i];
      const b = plates[j];
      const overlaps = a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
      assert.ok(!overlaps, `two plates overlap: ${JSON.stringify(a)} and ${JSON.stringify(b)}`);
    }
  }

  // And no label sits on another node's own disc: the placement pass's free test, checked here against the
  // radii the raster actually drew.
  for (const run of raster.presentation.labelRuns) {
    for (const node of scene.nodes) {
      if (node.id === run.nodeId) continue;
      const position = raster.screenPositions.get(node.id);
      const radius = raster.nodeRadiusById.get(node.id);
      const nearestX = Math.min(Math.max(position[0], run.plate.x), run.plate.x + run.plate.width);
      const nearestY = Math.min(Math.max(position[1], run.plate.y), run.plate.y + run.plate.height);
      assert.ok(
        Math.hypot(position[0] - nearestX, position[1] - nearestY) >= radius,
        `${run.nodeId}'s label plate crosses ${node.id}'s own disc`,
      );
    }
  }
});

test("the SVG escapes a label's own markup, and the raster carries the same text unmangled", async () => {
  // The label carries every character that must not reach an XML text node raw -- &, <, >, both quotes --
  // plus one non-ASCII character (a trigram, surrogate-safe in UTF-8 and UTF-16 alike) that must reach
  // the document as itself, not as an escape and not as a mangled byte pair.
  const label = `☰ a & b <c> "d" 'e'`;
  const scene = {
    nodes: [
      { id: "n1", label, kind: "concept", position: [0, 0, 0], emphasisByLens: {} },
      { id: "n2", label: "", kind: "concept", position: [10, 10, 0], emphasisByLens: {} },
    ],
    edges: [],
    lensStates: [],
    cameraPresets: [],
  };
  const svg = renderSVG(scene, VIEW_2D);
  assert.ok(isWellFormedSvg(svg), "the SVG is not a well-formed XML document");
  const texts = sceneTextsOf(svg);
  assert.equal(texts.length, 1, "a node the scene carries with no label got a label anyway");
  assert.equal(texts[0].text, "☰ a &amp; b &lt;c&gt; &quot;d&quot; &apos;e&apos;");
  assert.ok(svg.includes("☰"), "the non-ASCII character did not survive as itself");
  assert.ok(!svg.includes("<c>") && !svg.includes('"d"'), "the SVG emitted a label's markup as markup");

  const raster = referenceRaster(scene, VIEW_2D);
  assert.equal(raster.textRuns.length, 1);
  assert.equal(raster.textRuns[0].text, label, "the raster mangled the label's own text");
});

test("every still of the golden scene is a well-formed XML document, its labels escaped and its bytes untruncated", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  for (const view of [VIEW_2D, { mode: "3d", projection: "perspective" }]) {
    const svg = renderSVG(scene, view);
    assert.ok(isWellFormedSvg(svg), `the still for mode ${view.mode}/${view.projection ?? "2d"} is not well-formed XML`);
    assert.ok(!svg.includes("�"), "a still carries a truncated byte sequence");
    for (const text of textsOf(svg)) {
      assert.ok(!text.text.includes("<"), "a label's markup reached a still as markup");
    }
  }
});

test("an emphasised relation draws the emphasised stroke in both renderings, and only that relation does", async () => {
  const controller = createExplorerController(await loadGoldenDocument());
  const scene = controller.scene;
  const document = controller.document;
  const path = document.paths[0];
  controller.replay(path.id, { reducedMotion: true });
  const emphasis = emphasisFromState(controller.state);

  const raster = referenceRaster(scene, VIEW_2D, { emphasis });
  const svg = renderSVG(scene, VIEW_2D, { emphasis });
  const lines = linesOf(svg);
  assert.equal(lines.length, scene.edges.length);
  // Emphasis is the width channel: a relation the frame singled out carries a stroke wider than the plain
  // one. Every relation also carries a `stroke` of its own -- its family's hue -- so the stroke attribute
  // alone says nothing about emphasis, and the count below is of the wire alone.
  const overridden = lines.filter((line) => line.rest.includes(`stroke-width="${RELATION_EMPHASIS_WIDTH_PX}"`));
  assert.equal(overridden.length, path.relations.length, "the SVG emphasised a relation the frame did not single out");
  for (const line of overridden) {
    assert.equal(line.rest.match(/stroke="(#[0-9a-f]{6})"/)[1], RELATION_EMPHASIS_HUE);
  }
  for (const relationId of path.relations) {
    assert.deepEqual(
      [...drawnEdgeSample(raster, relationId)],
      hueToRgba(RELATION_EMPHASIS_HUE),
      `${relationId} was not drawn with the emphasised stroke in the raster`,
    );
  }

  const plain = referenceRaster(scene, VIEW_2D);
  const plainSvg = renderSVG(scene, VIEW_2D);
  // An untouched frame emphasises nothing: no line carries a width of its own. It does carry a stroke of
  // its own -- each relation its own family's hue (the family channel, below) -- so the claim here is about
  // emphasis, which is the channel that changes a relation's width, and not about the stroke attribute.
  const plainLines = linesOf(plainSvg);
  assert.equal(
    plainLines.filter((line) => line.rest.includes(`stroke-width="${RELATION_EMPHASIS_WIDTH_PX}"`)).length,
    0,
    "an untouched frame emphasised a relation",
  );
  assert.equal(plainLines.length, scene.edges.length, "the still no longer draws one line per relation");
  for (const edge of scene.edges) {
    assert.deepEqual([...drawnEdgeSample(plain, edge.id)], hueToRgba(RELATION_STROKE_HUE), `${edge.id} is not drawn in the plain stroke`);
  }
});

test("an untouched frame draws each node's own kind tint, over the dark field, in both renderings", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const svg = renderSVG(scene, VIEW_2D, { emphasis: EMPTY_EMPHASIS });
  const raster = referenceRaster(scene, VIEW_2D, { emphasis: EMPTY_EMPHASIS });
  assert.ok(svg.includes(`fill="${BACKGROUND_HUE}"`));
  assert.ok(svg.includes(`<g fill="${MARK_BASE_HUE}">`), "the SVG's mark group no longer carries the vocabulary's own light base");
  // The font stack's own double quotes ("Segoe UI") are escaped: an attribute delimited by `"` cannot
  // carry one raw and stay well-formed XML.
  assert.ok(
    svg.includes('font-family="system-ui, -apple-system, &quot;Segoe UI&quot;, Roboto, Helvetica, Arial, sans-serif"'),
    "the SVG labels carry no fixed system font stack, escaped as the attribute it is",
  );
  assert.ok(!svg.includes("@font-face") && !svg.includes("<script"));

  const circles = circlesOf(svg);
  assert.equal(circles.filter((circle) => circle.rest.includes('fill="none"')).length, 0, "an untouched frame ringed a mark");
  for (const node of scene.nodes) {
    const [x, y] = raster.screenPositions.get(node.id);
    const circle = circles.find((candidate) => Math.abs(candidate.cx - x) < 0.006 && Math.abs(candidate.cy - y) < 0.006);
    assert.ok(circle, `the SVG drew no mark for ${node.id}`);
    const hue = hueForKind(node.kind);
    if (hue === MARK_BASE_HUE) {
      assert.ok(!circle.rest.includes("fill="), `${node.id} carried a tint of its own for the untinted base hue`);
    } else {
      assert.equal(circle.rest.match(/fill="(#[0-9a-f]{6})"/)?.[1], hue, `${node.id} is not drawn in its own kind's tint`);
    }
    const rgba = hueToRgba(hue);
    assert.ok(
      raster.markColourKeys.has(`${rgba[0]},${rgba[1]},${rgba[2]}`),
      `the raster painted no mark in ${node.id}'s own kind tint`,
    );
  }
});

// P-6: the second screen-level parity row of the acceptance evidence. A-07 and the tests above pin the *reference*
// rasteriser against the SVG stills; nothing pinned the renderer a user of the bundle actually gets --
// `createRenderer2D`, the Canvas2D one -- against that same reference. It shares the projection math and
// the mark table by import, which is exactly why a drift there would be silent: these tests read both
// renderings of one scene under one view and require the same viewport, the same marks at the same
// screen positions and radii, the same label runs, the same drawn edge endpoints and the same answers to
// the same points. The renderer only ever runs where a `CanvasRenderingContext2D` exists, so the fake
// DOM's canvas stands in for one here, as it does for `mount` elsewhere in this suite.

/** The Canvas2D renderer's own frame of `scene` under `view`, drawn into the fake DOM's canvas and
 *  queried through the same renderer object that drew it (its `pick` and `endpointsOf` read the frame
 *  `draw` just produced, so a query here is a query about what was actually drawn). */
function canvas2DFrame(scene, view = {}, options = {}) {
  const { document } = createFakeContainer();
  const renderer = createRenderer2D(document.createElement("canvas"));
  const frame = renderer.draw(scene, view, options);
  return {
    frame,
    pick: (x, y) => renderer.pick(x, y),
    endpointsOf: (edgeId) => renderer.endpointsOf(edgeId),
  };
}

/** The sentences in which a Canvas2D frame and a reference raster disagree about one scene under one
 *  view: viewport, screen positions, radii, label runs and drawn edge endpoints. Empty means the two
 *  renderings agree on everything either of them records about the frame. */
function frameDisagreements(scene, label, raster, drawn) {
  const failures = [];
  const { frame } = drawn;
  if (frame.viewport.width !== raster.viewport.width || frame.viewport.height !== raster.viewport.height) {
    failures.push(
      `${label}: drew a ${frame.viewport.width}x${frame.viewport.height} viewport where the raster drew ${raster.viewport.width}x${raster.viewport.height}`,
    );
  }
  if (frame.screenPositions.size !== raster.screenPositions.size) {
    failures.push(
      `${label}: drew ${frame.screenPositions.size} marks where the raster drew ${raster.screenPositions.size}`,
    );
  }
  for (const [id, position] of raster.screenPositions) {
    const other = frame.screenPositions.get(id);
    if (!other || other[0] !== position[0] || other[1] !== position[1]) {
      failures.push(
        `${label}: ${id} sits at ${other ? `(${other[0]}, ${other[1]})` : "nowhere"} where the raster put it at (${position[0]}, ${position[1]})`,
      );
    }
  }
  for (const [id, radius] of raster.nodeRadiusById) {
    const other = frame.radiusById.get(id);
    if (other !== radius) {
      failures.push(`${label}: ${id} is drawn at radius ${other} where the raster drew ${radius}`);
    }
  }
  const rasterRuns = new Map(raster.textRuns.map((run) => [run.nodeId, run]));
  const drawnRuns = new Map(frame.textRuns.map((run) => [run.nodeId, run]));
  for (const [nodeId, run] of rasterRuns) {
    const other = drawnRuns.get(nodeId);
    if (!other || other.text !== run.text || other.x !== run.x || other.y !== run.y) {
      failures.push(
        `${label}: ${nodeId}'s label is drawn ${other ? `at (${other.x}, ${other.y})` : "nowhere"} where the raster drew it at (${run.x}, ${run.y})`,
      );
    }
  }
  for (const edge of scene.edges) {
    const rasterEndpoints = raster.endpointsOf(edge.id);
    const drawnEndpoints = drawn.endpointsOf(edge.id);
    if (JSON.stringify(drawnEndpoints) !== JSON.stringify(rasterEndpoints)) {
      failures.push(
        `${label}: ${edge.id} is drawn from ${drawnEndpoints ? `(${drawnEndpoints[0]}) to (${drawnEndpoints[1]})` : "nowhere"} where the raster drew it from (${rasterEndpoints?.[0]}) to (${rasterEndpoints?.[1]})`,
      );
    }
  }
  return failures;
}

test("the Canvas2D renderer and the reference rasteriser draw the same frame of the same scene", async () => {
  const controller = createExplorerController(await loadGoldenDocument());
  const scene = controller.scene;
  const lensId = scene.lensStates.find((lens) => Object.keys(lens.emphasis ?? {}).length > 0)?.lensId;
  assert.ok(lensId, "the golden scene carries no emphasised lens to compare frames under");
  controller.compare([lensId]);
  controller.select("hm.primitive.yijing.trigrams.qian");
  const emphasis = emphasisFromState(controller.state);

  const views = [
    ["the default viewport", { mode: "2d" }, {}],
    ["a viewport of its own", { mode: "2d", viewport: { width: 320, height: 220, padding: 12 } }, {}],
    ["a lens and a selection", { mode: "2d" }, { activeLensId: lensId, emphasis }],
  ];

  const failures = [];
  for (const [label, view, options] of views) {
    const raster = referenceRaster(scene, view, options);
    assert.equal(raster.screenPositions.size, scene.nodes.length, `${label}: the 2D projection left a node of the scene undrawn, so the comparison would prove less than it claims`);
    failures.push(...frameDisagreements(scene, label, raster, canvas2DFrame(scene, view, options)));
  }
  assert.equal(failures.length, 0, `the Canvas2D renderer and the reference raster drew different frames: ${failures.slice(0, 3).join(" | ")}`);
});

test("the Canvas2D renderer resolves the same picks as the reference rasteriser over the same frame", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const lensId = scene.lensStates.find((lens) => Object.keys(lens.emphasis ?? {}).length > 0)?.lensId;
  assert.ok(lensId, "the golden scene carries no emphasised lens to scale radii by");
  const view = { mode: "2d", viewport: { width: 320, height: 220, padding: 12 } };

  const raster = referenceRaster(scene, view, { activeLensId: lensId });
  const drawn = canvas2DFrame(scene, view, { activeLensId: lensId });

  // Every point is read off the raster's own drawn geometry -- its centres, its radii, its recorded
  // edge endpoints -- never recomputed, so a disagreement names something one of the two actually drew.
  const samples = [];
  for (const [id, position] of raster.screenPositions) {
    const [x, y] = position;
    const radius = raster.nodeRadiusById.get(id);
    samples.push([x, y, `the centre of ${id}`]);
    for (let step = 0; step < 8; step += 1) {
      const angle = (step * Math.PI) / 4;
      samples.push([x + Math.cos(angle) * (radius - 0.5), y + Math.sin(angle) * (radius - 0.5), `just inside ${id}'s own edge`]);
      samples.push([x + Math.cos(angle) * (radius + 0.5), y + Math.sin(angle) * (radius + 0.5), `just outside ${id}'s own edge`]);
    }
  }
  for (const edge of scene.edges) {
    const endpoints = raster.endpointsOf(edge.id);
    if (!endpoints) continue;
    samples.push([
      (endpoints[0][0] + endpoints[1][0]) / 2,
      (endpoints[0][1] + endpoints[1][1]) / 2,
      `the midpoint of ${edge.id}`,
    ]);
  }

  const disagreements = [];
  let insideAMark = 0;
  let outsideEveryMark = 0;
  for (const [x, y, where] of samples) {
    const theirs = drawn.pick(x, y);
    const ours = raster.pick(x, y);
    if (theirs === null) outsideEveryMark += 1;
    else insideAMark += 1;
    if (theirs !== ours) {
      disagreements.push(`${where} (${x}, ${y}): the Canvas2D renderer picks ${theirs} where the raster picks ${ours}`);
    }
  }
  assert.ok(insideAMark > 0, "no sampled point landed inside any drawn mark, so the pick comparison proved nothing");
  assert.ok(outsideEveryMark > 0, "no sampled point landed outside every drawn mark, so the pick comparison proved nothing");
  assert.equal(disagreements.length, 0, `the two renderings resolve the same points differently: ${disagreements.slice(0, 3).join(" | ")}`);
});
