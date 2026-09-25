/** R6: the half of the label work nothing checked -- the names of the document's own clusters.
 *
 *  A cluster's name is placed by the same ladder a node's label is, elided by the same rule, and sized by
 *  the same table; a cluster's plate is held to the same margins against the marks a reader is looking at.
 *  Every one of those was pinned for node labels and for nothing else: no check anywhere required an
 *  elided cluster name to end in the ellipsis or to be a prefix of the name the document records, none
 *  required a cluster's plate to clear a node's disc, and the accounting for a name the frame could not
 *  hold at all was only ever read for node labels.
 *
 *  These are the same predicates, on `clusterRuns`. The frames are the document's own: the golden scene at
 *  the two roomy boxes the rest of the suite draws it in, and the crowded frames as the canary that the
 *  disc check is about crowding -- at a 160x120 frame it is a frame the check *would* fail on if the plan
 *  ever crossed a disc silently. A name the frame cannot separate from a mark is not hidden by any of this:
 *  the crowded frames report the pair, which is checked here too.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import {
  CLUSTER_NAME_KIND,
  LABEL_DISC_CLEARANCE_PX,
  NODE_LABEL_KIND,
  NODE_MARK_KIND,
  planPresentation,
} from "graph-explorer/src/labels.mjs";
import { LABEL_ELLIPSIS, LABEL_PLATE_PADDING_X_PX, markForNode, measureLabelTextWidthPx } from "graph-explorer/src/marks.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import { fitProjectedToViewport } from "graph-explorer/src/viewport-fit.mjs";

import { loadGoldenDocument } from "./support/golden.mjs";

/** The frames with room: the 2D framing of a document-only host and the 3D column of the 620x420 box the
 *  suite's other label checks use. Both seat every name the document carries. */
const ROOMY = [
  { name: "2d 640x480", view: { mode: "2d" } },
  { name: "3d 620x420", view: { mode: "3d", projection: "perspective", viewport: { width: 620, height: 420, padding: 48 } } },
];

/** The frames with no room at all. Here names are elided to their floor and plates are seated where they
 *  collide least -- which is the case the reporting half of this file is about. */
const CROWDED = [
  { name: "3d 240x160", view: { mode: "3d", projection: "perspective", viewport: { width: 240, height: 160, padding: 48 } } },
  { name: "2d 160x120", view: { mode: "2d", viewport: { width: 160, height: 120, padding: 8 } } },
];

async function planAt(view) {
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const { screenPositions: projected, viewport } = projectSceneToScreen(scene, view);
  const screenPositions = (view.mode ?? "2d") === "3d" ? fitProjectedToViewport(projected, viewport) : projected;
  const radiusById = new Map(scene.nodes.map((node) => [node.id, markForNode(node).radius]));
  const presentation = planPresentation(scene, { screenPositions, radiusById, viewport });
  return { scene, presentation, viewport };
}

/** Whether `box` comes within `margin` of the disc centred at `centre` -- the same test the placement pass
 *  makes, restated here over the drawn boxes so the check is an independent reading of the frame the pass
 *  produced rather than a second call into the pass. */
function boxMeetsDisc(box, centre, radius, margin) {
  const nearestX = Math.min(Math.max(centre[0], box.x), box.x + box.width);
  const nearestY = Math.min(Math.max(centre[1], box.y), box.y + box.height);
  const dx = centre[0] - nearestX;
  const dy = centre[1] - nearestY;
  const reach = radius + margin;
  return dx * dx + dy * dy < reach * reach;
}

test("an elided cluster name is a prefix of the name the document records, cut with the ellipsis", async () => {
  for (const { name, view } of ROOMY) {
    const { scene, presentation } = await planAt(view);
    const recorded = new Map(scene.clusters.all.map((cluster) => [cluster.id, cluster.label ?? ""]));
    assert.ok(presentation.clusterRuns.length > 0, `${name}: no cluster name was placed at all`);
    const elided = presentation.clusterRuns.filter((run) => run.elided);
    // The canary: this frame really does elide names, so the predicates below are not about an empty list.
    assert.ok(elided.length > 0, `${name}: nothing was elided, so this frame cannot check an elided name`);

    for (const run of presentation.clusterRuns) {
      const full = recorded.get(run.clusterId);
      assert.ok(full, `${name}: ${run.clusterId} is not a cluster the document records`);
      if (!run.elided) {
        assert.equal(run.text, full, `${name}: ${run.clusterId} is not marked elided but is not the name the document records`);
        continue;
      }
      assert.ok(run.text.endsWith(LABEL_ELLIPSIS), `${name}: the elided name ${JSON.stringify(run.text)} does not end in the ellipsis`);
      const kept = run.text.slice(0, -LABEL_ELLIPSIS.length);
      assert.ok(kept.length > 0, `${name}: ${run.clusterId} was elided to nothing but the ellipsis`);
      assert.ok(full.startsWith(kept), `${name}: ${JSON.stringify(kept)} is not a prefix of the recorded name ${JSON.stringify(full)}`);
      assert.ok(run.text.length < full.length, `${name}: ${run.clusterId} is marked elided but is no shorter than its recorded name`);
      // The ellipsis is doing the work the frame needed: the plate is narrower than the one the full name
      // would have needed, which is the whole reason the name was cut.
      const fullWidth = measureLabelTextWidthPx(full, run.fontSizePx) + 2 * LABEL_PLATE_PADDING_X_PX;
      assert.ok(run.plate.width < fullWidth, `${name}: ${run.clusterId} was elided but its plate is as wide as the full name needs`);
    }
  }
});

test("no cluster plate is seated on a disc in a frame with room -- and the crowded frames report the ones that are", async () => {
  for (const { name, view } of ROOMY) {
    const { presentation } = await planAt(view);
    assert.ok(presentation.discs.length > 0, `${name}: the frame drew no discs, so clearing them is not a claim about anything`);
    for (const run of presentation.clusterRuns) {
      const met = presentation.discs.filter((disc) =>
        boxMeetsDisc(run.plate, disc.position, disc.radius, LABEL_DISC_CLEARANCE_PX),
      );
      assert.equal(met.length, 0, `${name}: ${run.clusterId} was seated on ${met.length} disc(s) in a frame with room for it`);
      assert.equal(run.overlaps, 0, `${name}: ${run.clusterId} reports a collision in a frame with room for it`);
    }
  }

  for (const { name, view } of CROWDED) {
    const { presentation } = await planAt(view);
    let seatedOnDisc = 0;
    for (const run of presentation.clusterRuns) {
      const met = presentation.discs.filter((disc) =>
        boxMeetsDisc(run.plate, disc.position, disc.radius, LABEL_DISC_CLEARANCE_PX),
      );
      if (met.length === 0) continue;
      seatedOnDisc += 1;
      // The canary for the check above: this frame is crowded enough that a plate really does sit on a
      // disc, and the run says so rather than the crossing being silent.
      assert.ok(run.overlaps > 0, `${name}: ${run.clusterId} sits on a disc and reports no collision`);
      assert.equal(
        run.overlapPartners.length,
        run.overlaps,
        `${name}: ${run.clusterId}'s own account of what it sits on does not match its count`,
      );
      // Every disc this plate was measured on is a partner the run carries: the count and the identities
      // are of the same things, so the sentence a caller builds from the partners names them all.
      for (const disc of met) {
        assert.ok(
          run.overlapPartners.some((partner) => partner.kind === NODE_MARK_KIND && partner.id === disc.nodeId),
          `${name}: ${run.clusterId} sits on ${disc.nodeId}'s mark and does not carry that mark as a partner`,
        );
      }
      // A name in a frame with no room can be seated on any of the four kinds of thing the pass draws --
      // another cluster's name as readily as a mark -- and each is named by the document's own id.
      for (const partner of run.overlapPartners) {
        assert.ok(
          [NODE_MARK_KIND, NODE_LABEL_KIND, CLUSTER_NAME_KIND].includes(partner.kind),
          `${name}: ${run.clusterId} was seated on something outside the four kinds the pass draws: ${partner.kind}`,
        );
        assert.ok(typeof partner.id === "string" && partner.id.length > 0, `${name}: what a name was seated on is not named by its id`);
      }
      // The same pair, in the plan's own list: a caller that reports what the frame could not separate
      // reads it there, so the two accounts have to agree.
      const pairs = presentation.overlaps.filter(
        (pair) => pair.from.kind === CLUSTER_NAME_KIND && pair.from.id === run.clusterId,
      );
      assert.ok(pairs.length > 0, `${name}: ${run.clusterId} sits on a disc but the plan lists no pair for it`);
      for (const partner of run.overlapPartners) {
        assert.ok(
          pairs.some((pair) => pair.to.kind === partner.kind && pair.to.id === partner.id),
          `${name}: the pair ${run.clusterId} over ${partner.id} is in the run and not in the plan`,
        );
      }
    }
    assert.ok(seatedOnDisc > 0, `${name}: no cluster plate met a disc, so this canary proves nothing about the frame above`);
  }
});

test("a cluster name the frame cannot hold is recorded as dropped, never silently missing", async () => {
  for (const { name, view } of [...ROOMY, ...CROWDED]) {
    const { scene, presentation } = await planAt(view);
    const droppedClusters = presentation.dropped.filter((entry) => "clusterId" in entry);
    // The accounting identity: every cluster the document records is either enclosed and named, or its name
    // is in the dropped list. A name is never simply absent from both.
    assert.equal(
      presentation.clusterRuns.length + droppedClusters.length,
      scene.clusters.all.length,
      `${name}: ${scene.clusters.all.length} clusters are recorded but ${presentation.clusterRuns.length} names and ${droppedClusters.length} drops account for them`,
    );
    for (const drop of droppedClusters) {
      assert.ok(
        scene.clusters.all.some((cluster) => cluster.id === drop.clusterId),
        `${name}: a dropped name belongs to no cluster the document records`,
      );
      assert.ok(typeof drop.text === "string" && drop.text.length > 0, `${name}: a dropped name says nothing about what was not drawn`);
    }
    // An enclosure is drawn for every cluster whose members the projection placed, whether or not its name
    // could be seated -- so the dropped list is a list of *names*, and the outlines are still all there.
    assert.equal(
      presentation.enclosures.length,
      scene.clusters.all.length,
      `${name}: an enclosure went missing with the name that could not be seated`,
    );
  }
});
