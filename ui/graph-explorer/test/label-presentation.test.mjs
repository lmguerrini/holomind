/** The one placement pass, held to what it claims: a label sits on an opaque plate of the explorer's own
 *  surface, the plate is inside the frame, no plate touches another plate or another node's drawn disc, a
 *  label pushed away from its own mark carries a leader back to it, a label the frame cannot hold at its
 *  own length is elided -- from its own recorded text, never below four characters -- and the document's
 *  own clusters are drawn as enclosures around their members' drawn positions, each named.
 *
 *  These are the complaints the label pass answers, made checkable: the label that ran off the canvas (no plate, no
 *  elision), the label read against a mark it crossed (1.78:1), and the label that simply was not there.
 *  The pass is exercised at frames the golden document is actually measured in and at frames far too small
 *  for it, because the second case is where a placement rule that only works when there is room shows up.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { LABEL_DISC_CLEARANCE_PX, LABEL_SEPARATION_PX, planLabels, planPresentation } from "graph-explorer/src/labels.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import {
  BACKGROUND_HUE,
  CLUSTER_LABEL_GAP_PX,
  CLUSTER_PADDING_PX,
  LABEL_ELLIPSIS,
  LABEL_FONT_SIZE_PX,
  LABEL_HUE,
  LABEL_MAX_WIDTH_PX,
  LABEL_PLATE_HUE,
  LABEL_PLATE_PADDING_X_PX,
  labelTextFor,
  markForNode,
  measureLabelTextWidthPx,
} from "graph-explorer/src/marks.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

/** The frames the pass is exercised at. The first two are the view boxes measured on the golden
 *  document in -- the columns a 1280x800 and a 1400x1400 host lay the two views out as -- and they have room
 *  for the document: there the ladder's first-free-position rule has to hold outright. The last two do not,
 *  and they are here because that is where the rule's other half shows: elision, leaders, and a placement
 *  that collides least and says so. */
const FRAMES = [
  { name: "1280x800 columns", viewport: { width: 620, height: 420 }, pixelRatio: 1, roomy: true },
  { name: "1400x1400 columns", viewport: { width: 684, height: 420 }, pixelRatio: 1, roomy: true },
  { name: "a ratio-scaled 320x240 frame", viewport: { width: 640, height: 480, padding: 96 }, pixelRatio: 2, roomy: false },
  { name: "a frame far too small for the document", viewport: { width: 240, height: 160 }, pixelRatio: 1, roomy: false },
];

async function presentationAt(viewport, pixelRatio) {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const { screenPositions, radiusById } = projectSceneToScreen(scene, { mode: "2d", viewport }, { pixelRatio });
  const drawn = new Map();
  for (const node of scene.nodes) {
    if (screenPositions.has(node.id)) drawn.set(node.id, markForNode(node).radius * pixelRatio);
  }
  return { scene, presentation: planPresentation(scene, { screenPositions, radiusById: drawn, viewport, pixelRatio }) };
}

/** The contrast ratio between two hues, as WCAG defines it: the one measurement that answers "can this
 *  ink be read on this surface". */
function contrastRatio(one, other) {
  const luminance = (hue) => {
    const value = Number.parseInt(hue.slice(1), 16);
    const channels = [(value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff].map((channel) => {
      const fraction = channel / 255;
      return fraction <= 0.03928 ? fraction / 12.92 : ((fraction + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
  };
  const [lighter, darker] = [luminance(one), luminance(other)].sort((a, b) => b - a);
  return (lighter + 0.05) / (darker + 0.05);
}

function insideFrame(box, viewport) {
  return box.x >= 0 && box.y >= 0 && box.x + box.width <= viewport.width && box.y + box.height <= viewport.height;
}

/** The same two predicates the pass itself places by, with the same margin meaning: a pair closer than
 *  `margin` is not clear, and neither is a box that comes within `margin` of a disc. Written out here
 *  rather than exported from the module so a check reads the promise and not the code that keeps it. */
function platesOverlap(a, b, margin = 0) {
  return a.x - margin < b.x + b.width && b.x - margin < a.x + a.width && a.y - margin < b.y + b.height && b.y - margin < a.y + a.height;
}

function boxMeetsDisc(box, centre, radius, margin = 0) {
  const nearestX = Math.min(Math.max(centre[0], box.x), box.x + box.width);
  const nearestY = Math.min(Math.max(centre[1], box.y), box.y + box.height);
  return Math.hypot(centre[0] - nearestX, centre[1] - nearestY) < radius + margin;
}

test("at every frame measured, every label the document carries is placed, on a plate, inside the frame", async () => {
  for (const { name, viewport, pixelRatio } of FRAMES) {
    const { scene, presentation } = await presentationAt(viewport, pixelRatio);
    const labelled = scene.nodes.filter((node) => labelTextFor(node).length > 0);
    assert.equal(
      presentation.labelRuns.length,
      labelled.length,
      `${name}: the pass dropped a label the document carries (${presentation.labelRuns.length} of ${labelled.length})`,
    );
    assert.equal(
      presentation.enclosures.length,
      scene.clusters.all.length,
      `${name}: the pass left one of the document's own clusters unenclosed`,
    );
    assert.equal(
      presentation.clusterRuns.length,
      scene.clusters.all.length,
      `${name}: the pass dropped a cluster's own name`,
    );

    for (const run of [...presentation.labelRuns, ...presentation.clusterRuns]) {
      assert.ok(insideFrame(run.plate, viewport), `${name}: ${run.nodeId ?? run.clusterId}'s plate leaves the frame`);
      assert.equal(run.plate.width > 0 && run.plate.height > 0, true, `${name}: a plate with no extent`);
      assert.ok(run.text.length > 0, `${name}: a placed label carries no text`);
      assert.ok(run.x >= run.plate.x && run.x <= run.plate.x + run.plate.width, `${name}: a label's ink starts outside its own plate`);
    }
  }
});

test("the ink is read against the plate, and the plate is the surface: the recorded 1.78:1 is gone", async () => {
  // The two colours the label ink is actually read against wherever a plate was drawn: the measurement records
  // the ink against a mark it crossed at 1.78:1, and against the plate the ratio is what the platform's own
  // contrast rule asks a text label to clear.
  const onPlate = contrastRatio(LABEL_HUE, LABEL_PLATE_HUE);
  assert.ok(onPlate >= 4.5, `label ink on its own plate is ${onPlate.toFixed(2)}:1, under the 4.5:1 a label needs`);
  // And the plate is not a chip of its own colour: it is the explorer's own surface, so on the field it is
  // invisible and over a mark it reads as a clean cut.
  assert.equal(LABEL_PLATE_HUE, "#101016");
  assert.notEqual(LABEL_PLATE_HUE, LABEL_HUE);
  assert.notEqual(LABEL_PLATE_HUE, BACKGROUND_HUE);
  for (const { name, viewport, pixelRatio } of FRAMES) {
    const { presentation } = await presentationAt(viewport, pixelRatio);
    // There is a plate under every drawn label and under nothing else: no run without one. The frame is
    // first shown to have placed a run at all, or an empty list would satisfy "every run has a plate"
    // without there being a label on the page.
    assert.ok(presentation.labelRuns.length > 0, `${name}: the frame placed no label at all, so the plate check below is about an empty list`);
    assert.equal(presentation.labelRuns.filter((run) => run.plate).length, presentation.labelRuns.length, `${name}: a label was placed without a plate`);
  }
});

test("where the frame has room no two plates touch and no plate crosses a disc; where it does not, the overlap is reported", async () => {
  for (const { name, viewport, pixelRatio, roomy } of FRAMES) {
    const { presentation } = await presentationAt(viewport, pixelRatio);
    // The ladder's own promise, in the two frames measured from a real host: the first free candidate won,
    // so nothing was placed on a collision and every run says it carries none.
    const runs = [...presentation.labelRuns, ...presentation.clusterRuns];
    const nameOf = (run) => run.nodeId ?? run.clusterId;
    // Every touching pair, and every plate that crosses a disc it is not the label of. A plate may only
    // touch another plate if the run that was placed second says so: placement is in scene order and each
    // run sees everything placed before it, so a collision the pass did not report is a collision it did not
    // look for.
    const silentlyTouching = [];
    for (let i = 0; i < runs.length; i += 1) {
      for (let j = i + 1; j < runs.length; j += 1) {
        if (platesOverlap(runs[i].plate, runs[j].plate) && runs[i].overlaps === 0 && runs[j].overlaps === 0) {
          silentlyTouching.push(`${nameOf(runs[i])}/${nameOf(runs[j])}`);
        }
      }
    }
    for (const run of presentation.labelRuns) {
      for (const disc of presentation.discs) {
        if (disc.nodeId === run.nodeId) continue;
        if (boxMeetsDisc(run.plate, disc.position, disc.radius) && run.overlaps === 0) {
          silentlyTouching.push(`${nameOf(run)}/${disc.nodeId}`);
        }
      }
    }
    assert.deepEqual(silentlyTouching, [], `${name}: a plate touches something and no run reports the collision`);

    if (roomy) {
      // The ladder's own promise, in the two frames a real host lays the views out at: the first free
      // candidate won, so nothing was placed on a collision at all and every run says it carries none.
      for (const run of runs) {
        assert.equal(run.overlaps, 0, `${name}: ${nameOf(run)} was placed on a collision in a frame with room for it`);
      }
    } else {
      // A frame too small for the document is where a label is placed at the position that collides least
      // rather than dropped -- and every such placement is reported in the run's own `overlaps`, so a
      // crowded frame says so in data instead of quietly drawing two labels on top of each other. Nothing
      // here claims the crowding is pretty; it claims it is never silent.
      assert.ok(
        runs.some((run) => run.overlaps > 0),
        `${name}: the pass placed every label free in a frame this small, so the collision path was never exercised`,
      );
    }
  }
});

test("a label the frame cannot hold at its own length is elided from its own text, and never below four characters", async () => {
  const { scene, presentation } = await presentationAt({ width: 240, height: 160 }, 1);
  const byId = new Map(presentation.labelRuns.map((run) => [run.nodeId, run]));
  let elided = 0;
  for (const node of scene.nodes) {
    const run = byId.get(node.id);
    if (!run) continue;
    const source = labelTextFor(node);
    if (run.text === source) continue;
    elided += 1;
    assert.equal(run.elided, true, `${node.id}: a cut label is not marked as cut`);
    assert.ok(run.text.endsWith(LABEL_ELLIPSIS), `${node.id}: a cut label does not end in the ellipsis`);
    assert.ok(source.startsWith(run.text.slice(0, -1)), `${node.id}: a label was cut to a text that is not its own`);
    assert.ok(run.text.length >= 4, `${node.id}: a label was cut below the four characters that name anything (${run.text})`);
  }
  // The frame is small enough that the rule has to fire, or the check above proves nothing.
  assert.ok(elided > 0, "no label was elided in a frame far too small for the document");
});

test("a label the ladder pushed off its own ring carries a leader from the mark to its plate, and one that fits does not", async () => {
  for (const { name, viewport, pixelRatio } of FRAMES) {
    const { presentation } = await presentationAt(viewport, pixelRatio);
    let led = 0;
    for (const run of presentation.labelRuns) {
      const disc = presentation.discs.find((candidate) => candidate.nodeId === run.nodeId);
      const touching = boxMeetsDisc(run.plate, disc.position, disc.radius);
      if (run.step === 0) {
        assert.equal(run.leader, null, `${name}: ${run.nodeId}'s label sits in the mark's own ring and still carries a leader`);
        continue;
      }
      if (!run.leader) {
        // A box pushed out but still touching its own mark's disc needs no leader to say whose it is.
        assert.ok(touching, `${name}: ${run.nodeId}'s label was pushed away from its mark and carries no leader`);
        continue;
      }
      led += 1;
      const [fx, fy] = run.leader.from;
      const dx = fx - disc.position[0];
      const dy = fy - disc.position[1];
      assert.ok(
        Math.hypot(dx, dy) >= disc.radius - 1e-6,
        `${name}: ${run.nodeId}'s leader starts inside the mark it belongs to`,
      );
      const to = run.leader.to;
      assert.ok(
        to[0] >= run.plate.x - 1e-6 &&
          to[0] <= run.plate.x + run.plate.width + 1e-6 &&
          to[1] >= run.plate.y - 1e-6 &&
          to[1] <= run.plate.y + run.plate.height + 1e-6,
        `${name}: ${run.nodeId}'s leader ends away from the plate it points at`,
      );
    }
    assert.ok(led > 0, `${name}: no label had to be pushed away from its mark, so the leader rule was never exercised`);
  }
});

test("the document's own clusters are enclosed around their members' drawn positions, and named", async () => {
  const pixelRatio = 1;
  const { scene, presentation } = await presentationAt({ width: 620, height: 420 }, pixelRatio);
  const runsById = new Map(presentation.clusterRuns.map((run) => [run.clusterId, run]));
  for (const cluster of scene.clusters.all) {
    const enclosure = presentation.enclosures.find((candidate) => candidate.clusterId === cluster.id);
    assert.ok(enclosure, `${cluster.id} is one of the document's own clusters and was not enclosed`);
    const run = runsById.get(cluster.id);
    assert.ok(run, `${cluster.id}'s enclosure carries no name`);
    assert.ok(cluster.label.startsWith(run.text.replace(LABEL_ELLIPSIS, "")), `${cluster.id} was named with a text that is not its own`);

    // Every member the projection drew is inside the outline, with the pass's own padding around it, and the
    // outline is not a mark: it is drawn around where the members were put, never by moving one of them.
    let members = 0;
    for (const nodeId of cluster.nodeIds) {
      const disc = presentation.discs.find((candidate) => candidate.nodeId === nodeId);
      if (!disc) continue;
      members += 1;
      const [cx, cy] = disc.position;
      const r = disc.radius;
      assert.ok(
        cx - r >= enclosure.box.x && cx + r <= enclosure.box.x + enclosure.box.width,
        `${cluster.id}'s outline does not enclose ${nodeId} across`,
      );
      assert.ok(
        cy - r >= enclosure.box.y && cy + r <= enclosure.box.y + enclosure.box.height,
        `${cluster.id}'s outline does not enclose ${nodeId} down`,
      );
    }
    assert.ok(members > 0, `${cluster.id} encloses no member the projection drew`);
    // The name belongs to the enclosure it names: it is placed on that enclosure's own top edge, just inside
    // it, or just below its bottom edge -- within its horizontal span, and never out in the frame on its own
    // where a reader could not tell which cluster it belongs to. These are the positions the pass offers a
    // cluster name and no others, so the check is of the rule rather than of one frame's arithmetic.
    const epsilon = 1e-6;
    const gapPx = LABEL_FONT_SIZE_PX * pixelRatio + CLUSTER_LABEL_GAP_PX * pixelRatio;
    const span = enclosure.box;
    assert.ok(
      run.plate.x >= span.x - epsilon && run.plate.x <= Math.max(span.x, span.x + span.width - run.plate.width) + epsilon,
      `${cluster.id}'s name is placed outside its own enclosure's horizontal span`,
    );
    assert.ok(
      run.plate.y >= span.y - 2 * gapPx - run.plate.height - epsilon,
      `${cluster.id}'s name is placed more than two rows above its own enclosure`,
    );
    assert.ok(
      run.plate.y <= span.y + span.height + 2 * gapPx + epsilon,
      `${cluster.id}'s name is placed below its own enclosure`,
    );
  }
});

test("a cluster's outline gives its members the pass's padding in the pixels those members are drawn in, whatever the ratio", async () => {
  // The outline is drawn around the members' *device* positions, so every length added to them has to be in
  // device pixels: the pass's own margin is a CSS pixel figure and is scaled into them, exactly as the row a
  // cluster name is offered inside the outline and the outline's own stroke width already are. At ratio 1 the
  // two readings are the same number, which is why only a ratio sweep can tell them apart -- so this check
  // runs at both, and states the identity rather than an inequality: the outline's margin is the scaled
  // padding plus the largest drawn radius, no more and no less.
  for (const pixelRatio of [1, 2]) {
    const { scene, presentation } = await presentationAt({ width: 620, height: 420 }, pixelRatio);
    if (pixelRatio !== 1) {
      assert.notEqual(
        CLUSTER_PADDING_PX * pixelRatio,
        CLUSTER_PADDING_PX,
        `ratio ${pixelRatio}: the scaled margin is the unscaled one, so a check at this ratio could not tell a scaled outline from an unscaled one`,
      );
    }
    let checked = 0;
    for (const cluster of scene.clusters.all) {
      const enclosure = presentation.enclosures.find((candidate) => candidate.clusterId === cluster.id);
      assert.ok(enclosure, `ratio ${pixelRatio}: ${cluster.id} is one of the document's own clusters and was not enclosed`);
      const members = cluster.nodeIds
        .map((nodeId) => presentation.discs.find((disc) => disc.nodeId === nodeId))
        .filter(Boolean);
      assert.ok(members.length > 0, `ratio ${pixelRatio}: ${cluster.id} encloses no member the projection drew`);
      const xs = members.map((member) => member.position[0]);
      const ys = members.map((member) => member.position[1]);
      const largest = Math.max(...members.map((member) => member.radius));
      const pad = CLUSTER_PADDING_PX * pixelRatio + largest;
      const epsilon = 1e-6;
      assert.ok(
        Math.abs(enclosure.box.x - (Math.min(...xs) - pad)) < epsilon &&
          Math.abs(enclosure.box.y - (Math.min(...ys) - pad)) < epsilon,
        `ratio ${pixelRatio}: ${cluster.id}'s outline does not start the pass's own margin outside its outermost drawn member`,
      );
      assert.ok(
        Math.abs(enclosure.box.width - (Math.max(...xs) - Math.min(...xs) + 2 * pad)) < epsilon &&
          Math.abs(enclosure.box.height - (Math.max(...ys) - Math.min(...ys) + 2 * pad)) < epsilon,
        `ratio ${pixelRatio}: ${cluster.id}'s outline is not its members' own span grown by the pass's margin on both sides`,
      );
      // The same identity read the way a reader sees it: every member's disc has at least the scaled margin
      // of clear outline around it, whichever member is the widest and whichever sits outermost.
      for (const member of members) {
        const [cx, cy] = member.position;
        const r = member.radius;
        const slack = CLUSTER_PADDING_PX * pixelRatio - epsilon;
        assert.ok(
          cx - r - (enclosure.box.x) >= slack &&
            enclosure.box.x + enclosure.box.width - (cx + r) >= slack &&
            cy - r - enclosure.box.y >= slack &&
            enclosure.box.y + enclosure.box.height - (cy + r) >= slack,
          `ratio ${pixelRatio}: ${cluster.id}'s outline comes within less than the pass's own margin of a member's disc`,
        );
      }
      checked += 1;
    }
    assert.ok(checked > 0, `ratio ${pixelRatio}: the document carries no cluster to check`);
  }
});

test("a cluster none of whose members the projection drew is not enclosed, and no name is invented for it", async () => {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const viewport = { width: 620, height: 420 };
  const projection = projectSceneToScreen(scene, { mode: "2d", viewport });
  // A node the projection cannot place: the empty-view case, where a position the double range cannot
  // represent gives a non-finite screen coordinate. Nothing about the cluster changes; only its member's
  // drawn position goes away.
  const target = scene.clusters.all[0];
  const stripped = new Map(projection.screenPositions);
  for (const nodeId of target.nodeIds) stripped.set(nodeId, [Number.NaN, Number.NaN]);
  const others = scene.clusters.all.slice(1);
  for (const cluster of others) for (const nodeId of cluster.nodeIds) stripped.delete(nodeId);
  const presentation = planPresentation(scene, { screenPositions: stripped, radiusById: projection.radiusById, viewport });
  assert.ok(
    !presentation.enclosures.some((enclosure) => enclosure.clusterId === target.id),
    "a cluster with no drawn member was enclosed anyway",
  );
  assert.ok(
    !presentation.clusterRuns.some((run) => run.clusterId === target.id),
    "a name was invented for a cluster with no drawn member",
  );
});

test("a label is measured rather than counted: the same character count is a different width, and the cut follows the width", () => {
  // The third latent item: the plate was sized from the label's *character count* times one ratio,
  // which is exact for a lower-case Latin label and wrong by a factor of three for a label of CJK glyphs --
  // the ink then ran off the plate drawn for it. What replaced it measures each code point against the class
  // its advance belongs to, and cuts at the last length that fits. Both halves are checked here: that the
  // measurement is not the count (a wide glyph is wider than a narrow one, at the same length), and that the
  // cut follows the measurement (the same count of wide glyphs keeps fewer characters than of narrow ones).
  const wide = "漢".repeat(400);
  const narrow = "l".repeat(400);
  const wideCut = labelTextFor({ id: "x", kind: "concept", label: wide });
  const narrowCut = labelTextFor({ id: "x", kind: "concept", label: narrow });
  assert.ok(
    measureLabelTextWidthPx("漢", LABEL_FONT_SIZE_PX) > measureLabelTextWidthPx("l", LABEL_FONT_SIZE_PX),
    "a wide glyph is not measured wider than a narrow one",
  );
  for (const [what, cut] of [["wide", wideCut], ["narrow", narrowCut]]) {
    assert.ok(cut.endsWith(LABEL_ELLIPSIS), `the ${what} label was not cut at all`);
    assert.ok(
      measureLabelTextWidthPx(cut, LABEL_FONT_SIZE_PX) <= LABEL_MAX_WIDTH_PX,
      `the ${what} label measures ${measureLabelTextWidthPx(cut, LABEL_FONT_SIZE_PX)}px at ${LABEL_FONT_SIZE_PX}px type, past the ${LABEL_MAX_WIDTH_PX}px plate it is drawn on`,
    );
  }
  assert.ok(
    wideCut.length < narrowCut.length,
    `a label of wide glyphs kept ${wideCut.length} characters and one of narrow glyphs kept ${narrowCut.length}: the cut is still counting characters rather than measuring them`,
  );
  // And a label that fits is never cut, whatever its glyphs: measuring is what decides, not a length.
  assert.equal(labelTextFor({ id: "x", kind: "concept", label: "漢字" }), "漢字");
  assert.equal(labelTextFor({ id: "x", kind: "concept", label: "a short label" }), "a short label");
});

test("a caller with a font engine sizes its plates with it, and a caller without one keeps the ratio table", async () => {
  // The other half of the same latent item: the per-class ratios are an approximation of a font engine, and
  // a renderer that *has* one -- the two browser renderers, whose context is about to paint the glyphs --
  // should not draw on an approximation of itself. `options.measureText` is that engine, and the plate it
  // sizes is exactly as wide as it reports plus the plate's own padding, so the ink can never reach past the
  // plate's edge. Without it the ratios stand, unchanged, which is what the reference rasteriser and the SVG
  // still size theirs with.
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const viewport = { width: 684, height: 420 };
  const { screenPositions, radiusById } = projectSceneToScreen(scene, { mode: "2d", viewport });
  const fontPx = LABEL_FONT_SIZE_PX;
  const padding = 2 * LABEL_PLATE_PADDING_X_PX;
  const reported = new Map();
  const measureText = (text) => {
    // A font engine wider than the ratios by half again: every plate it sizes has to grow with it.
    const width = measureLabelTextWidthPx(text, fontPx) * 1.5;
    reported.set(text, width);
    return width;
  };
  const measured = planPresentation(scene, { screenPositions, radiusById, viewport, measureText });
  const approximated = planPresentation(scene, { screenPositions, radiusById, viewport });
  const runsOf = (presentation) => [...presentation.labelRuns, ...presentation.clusterRuns];
  assert.ok(runsOf(measured).length > 0, "the frame placed no label at all");
  for (const run of runsOf(measured)) {
    assert.ok(
      Math.abs(run.plate.width - (reported.get(run.text) + padding)) < 1e-9,
      `${run.nodeId ?? run.clusterId}: the plate is ${run.plate.width}px wide, not the ${reported.get(run.text)}px the engine reported plus its padding`,
    );
    assert.ok(
      run.x + reported.get(run.text) <= run.plate.x + run.plate.width,
      `${run.nodeId ?? run.clusterId}: the ink ends past the plate sized for it`,
    );
  }
  const widths = new Map(runsOf(approximated).map((run) => [run.text, run.plate.width]));
  for (const run of runsOf(measured)) {
    const approximatedWidth = widths.get(run.text);
    if (approximatedWidth === undefined) continue; // a longer text the wider plate made room for
    assert.ok(
      run.plate.width > approximatedWidth,
      `${run.nodeId ?? run.clusterId}: the plate is ${run.plate.width}px wide whether or not the engine was consulted`,
    );
  }
  for (const run of runsOf(approximated)) {
    assert.ok(
      Math.abs(run.plate.width - (measureLabelTextWidthPx(run.text, fontPx) + padding)) < 1e-9,
      `${run.nodeId ?? run.clusterId}: with no engine named, the plate is no longer the ratio table's own answer`,
    );
  }
});

test("a cluster whose name is shorter than the elision floor is still placed", () => {
  // The name the ladder could not reach: `planClusters` walked from the name's own length down to
  // `LABEL_MIN_CHARS`, so a two-character cluster name had no length to try and was dropped even with a free
  // candidate waiting for it. The floor is the name's own length when that is already shorter -- the rule
  // `placeOneLabel` has always used -- and this is the shortest name a document can carry.
  const scene = {
    nodes: [
      { id: "a", kind: "concept", label: "a" },
      { id: "b", kind: "concept", label: "b" },
    ],
    clusters: { all: [{ id: "c1", clusterId: "c1", label: "ab", nodeIds: ["a", "b"] }] },
  };
  const screenPositions = new Map([
    ["a", [120, 100]],
    ["b", [180, 140]],
  ]);
  const radiusById = new Map([
    ["a", 6],
    ["b", 6],
  ]);
  const presentation = planPresentation(scene, { screenPositions, radiusById, viewport: { width: 400, height: 300 } });
  assert.equal(presentation.clusterRuns.length, 1, "a two-character cluster name was dropped: the ladder never reached its own length");
  assert.equal(presentation.clusterRuns[0].text, "ab");
  assert.deepEqual(presentation.dropped, [], "a name that was placed is also reported as dropped");
});

test("a name the frame genuinely cannot hold is reported as dropped rather than only left out", async () => {
  // A frame smaller than one plate: every candidate is off the canvas at every length, so there is no
  // position to place the name in at all. What matters is that the plan says so. A name missing from the
  // frame with nothing said about it cannot be told apart from a name the document never carried.
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const viewport = { width: 24, height: 20 };
  const { screenPositions, radiusById } = projectSceneToScreen(scene, { mode: "2d", viewport });
  const presentation = planPresentation(scene, { screenPositions, radiusById, viewport });
  assert.ok(presentation.dropped.length > 0, "a frame smaller than a single plate dropped nothing, so this test proves nothing");
  const carried = scene.nodes.filter((node) => labelTextFor(node).length > 0).map((node) => node.id);
  const droppedNodeIds = presentation.dropped.filter((entry) => entry.nodeId !== undefined).map((entry) => entry.nodeId);
  assert.deepEqual(
    [...presentation.labelRuns.map((run) => run.nodeId), ...droppedNodeIds].sort(),
    carried.sort(),
    "the plan's placed and dropped node labels together are not the labels the document carries",
  );
  // The cluster names are accounted for by the same rule: every one the frame could not hold is in the same
  // list, named as the cluster it belongs to, and the ones that were placed are not.
  const droppedClusterIds = presentation.dropped.filter((entry) => entry.clusterId !== undefined).map((entry) => entry.clusterId);
  const carriedClusterIds = scene.clusters.all.filter((cluster) => cluster.label.length > 0).map((cluster) => cluster.id);
  assert.deepEqual(
    [...presentation.clusterRuns.map((run) => run.clusterId), ...droppedClusterIds].sort(),
    carriedClusterIds.sort(),
    "the plan's placed and dropped cluster names together are not the names the document carries",
  );
  for (const entry of presentation.dropped) {
    assert.ok(entry.text.length > 0, "a dropped name carries no text, so it cannot be told from a name never recorded");
  }
});

test("the collision margins are device pixels: two plates never sit closer than the pass promises, at any ratio", () => {
  // The two margins the pass keeps -- between two plates, and between a plate and a disc that is not its own
  // -- were the only placement constants left in CSS pixels while every other measurement here (the ring
  // step, the gap, the font size, the plate's own padding) was scaled into device pixels. On a 2x backing
  // store that made two plates a device pixel apart count as clear, and two opaque plates that touch read as
  // one block of ink. The rule is checked as the property it is, over the one thing that decides every gap:
  // where the marks are. The sweep is in tenths of a pixel through the whole range in which the two plates
  // are near each other, because the gap is a continuous function of the marks' own separation and a rule
  // that only holds at the values a test happened to try is not the rule under test.
  const sweep = (pixelRatio) => {
    const scene = {
      nodes: ["lens-a", "lens-b"].map((label, index) => ({
        id: `n${index}`,
        label,
        kind: "concept",
        position: [0, 0, 0],
        emphasisByLens: {},
      })),
      edges: [],
      lensStates: [],
      cameraPresets: [],
    };
    const viewport = { width: 420, height: 160 };
    for (let step = 0; step <= 800; step += 1) {
      const separation = step / 10;
      const screenPositions = new Map([
        ["n0", [60, 60]],
        ["n1", [60 + separation, 60]],
      ]);
      const radiusById = new Map([
        ["n0", 6 * pixelRatio],
        ["n1", 6 * pixelRatio],
      ]);
      const plan = planLabels(scene, { screenPositions, radiusById, viewport, pixelRatio });
      assert.equal(
        plan.labelRuns.length,
        2,
        `ratio ${pixelRatio}: the sweep lost a label at ${separation}px apart, so it proved nothing there`,
      );
      const [first, second] = plan.labelRuns.map((run) => run.plate);
      assert.ok(
        !platesOverlap(first, second, LABEL_SEPARATION_PX * pixelRatio),
        `ratio ${pixelRatio}: at ${separation}px apart two plates sit closer than the pass promises`,
      );
      for (const [index, run] of plan.labelRuns.entries()) {
        if (run.overlaps !== 0) continue; // a reported collision is the pass saying so, not hiding it
        const other = screenPositions.get(index === 0 ? "n1" : "n0");
        assert.ok(
          !boxMeetsDisc(run.plate, other, 6 * pixelRatio, LABEL_DISC_CLEARANCE_PX * pixelRatio),
          `ratio ${pixelRatio}: at ${separation}px apart a plate the pass called clear crosses a disc`,
        );
      }
    }
  };
  sweep(2);
  // And the same rule at ratio 1, where it has always held: the check above is not measuring the ratio alone.
  sweep(1);
});
