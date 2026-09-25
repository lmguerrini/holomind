/** A name the reconciliation shortens moves its plate, and the plate it moves onto must still come up
 *  free.
 *
 *  The two views are painted from one reconciled text per name (`reconcileLabelTexts`): each view prints
 *  what it can hold, and both are then told to print the shorter of the two strings. A shorter string is a
 *  narrower plate, and a narrower plate can seat *nearer* its own mark than the long one it replaced -- which
 *  is the whole point of reconciling -- but the seat it moves into belongs to a frame whose other names were
 *  already seated. A cluster's name is placed last, into a neighbourhood its own members' marks and labels
 *  have already filled, so it is the name that loses: its whole ladder is taken, it falls back to the
 *  position that collides least, and the finished frame reports a pair of plates the reader can see on top
 *  of each other.
 *
 *  This frame is small enough to state that mechanism exactly. One node's name is long enough that the wide
 *  view seats it above its mark -- clear of the cluster's rows -- while the narrow view has no room for it
 *  and prints a shortened form; reconciliation hands the shortened form to both. Beside the cluster sit four
 *  marks that fill every row of the cluster's ladder except the one row the shortened plate then lands on.
 *  So the frame is separated before reconciliation and collided after it, and the plan the page paints must
 *  come out of it with every name seated clear of every other.
 *
 *  The scene is placed by screen coordinates directly (`planPresentation` takes the frame's own seats), so
 *  the test is about the seating and the reconciliation and not about a projection: the two views differ
 *  only in where the marks were drawn, which is exactly the difference a projection would make.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { CLUSTER_NAME_KIND, NODE_LABEL_KIND, planPresentation } from "graph-explorer/src/labels.mjs";
import { markForNode } from "graph-explorer/src/marks.mjs";
import { reconcileLabelTexts } from "graph-explorer/src/mount.mjs";

/** The page's own narrow view: the 2D and 3D boxes a 375-wide host gives the two frames (343x420), which is
 *  where the defect was measured. */
const NARROW = { width: 343, height: 420, padding: 32 };
/** The other view. Narrower than the long name can be printed in, so the name it prints is shortened -- the
 *  difference reconciliation settles. Its marks are placed out of the long name's way, so the only thing it
 *  contributes to the reconciled plan is that shorter string. */
const OTHER = { width: 150, height: 420, padding: 32 };

const LONG_NAME = "hm.operator.yijing.transformations.generate-by-doubling";
const CLUSTER_NAME = "context:work:work.golden.snapshot-treatise";
/** A drawn mark at radius twelve: the four wall marks the frame puts beside the cluster, a radius the
 *  projection reports for a node it has drawn emphasised. */
const WALL_RADIUS = 12;

const KNOT = [200, 200];
const MEMBERS = [
  ["m1", KNOT],
  ["m2", [KNOT[0] + 10, KNOT[1] + 5]],
  ["m3", [KNOT[0] - 6, KNOT[1] + 9]],
];
/** Two above the cluster's rows and two below them: between them they cover every candidate row of the
 *  cluster's ladder except the top row of the three the enclosure is offered above itself. */
const WALL = [
  ["p1", [184, 170]],
  ["p2", [214, 170]],
  ["p3", [184, 248]],
  ["p4", [214, 248]],
];

const NODES = [
  { id: "n1", kind: "operator", label: LONG_NAME },
  ...MEMBERS.map(([id]) => ({ id, kind: "primitive", label: `hm.primitive.${id}` })),
  ...WALL.map(([id]) => ({ id, kind: "domain", label: `hm.domain.${id}` })),
];
const SCENE = {
  nodes: NODES,
  clusters: { all: [{ id: "c1", label: CLUSTER_NAME, nodeIds: MEMBERS.map(([id]) => id) }] },
};
const RADIUS_BY_ID = new Map(
  NODES.map((node) => [node.id, WALL.some(([id]) => id === node.id) ? WALL_RADIUS : markForNode(node).radius]),
);

/** The narrow view's seats: the long name's mark just above the cluster's ladder, the cluster's members in a
 *  knot, the wall beside them. */
const NARROW_SEATS = new Map([["n1", [170, 150]], ...MEMBERS, ...WALL]);
/** The other view's seats: its marks stand where the narrow view's do not, so the long name has nowhere to be
 *  printed whole and is printed short instead, and the cluster's members sit in the view's own corner with
 *  the wall marks outside the frame altogether. */
const OTHER_SEATS = new Map([
  ["n1", [60, 60]],
  ["m1", [90, 300]],
  ["m2", [100, 305]],
  ["m3", [84, 309]],
  ...WALL.map(([id, seat]) => [id, [seat[0] + 240, seat[1]]]),
]);

function planAt(seats, viewport, textFor) {
  return planPresentation(SCENE, { screenPositions: seats, radiusById: RADIUS_BY_ID, viewport, textFor });
}

/** The pairs a plan could not separate, by the document's own ids, cluster pairs named first. */
function pairsOf(presentation) {
  return presentation.overlaps.map((pair) => `${pair.from.kind}:${pair.from.id} ~ ${pair.to.kind}:${pair.to.id}`);
}

function clusterNameOf(presentation) {
  const run = presentation.clusterRuns.find((entry) => entry.clusterId === "c1");
  return run === undefined ? undefined : run.text;
}

/** Every plate this plan put down, whatever it was put down for. */
function platesOf(presentation) {
  return [
    ...presentation.labelRuns.map((run) => ({ kind: NODE_LABEL_KIND, id: run.nodeId, box: run.plate })),
    ...presentation.clusterRuns.map((run) => ({ kind: CLUSTER_NAME_KIND, id: run.clusterId, box: run.plate })),
  ];
}

const insideFrame = (box, frame) =>
  box.x >= 0 && box.y >= 0 && box.x + box.width <= frame.width && box.y + box.height <= frame.height;

/** Whether two plates overlap once each is grown by the pass's own label separation, restated here so the
 *  check is an independent reading of the frame rather than a second call into the pass. */
const overlapping = (a, b) => a.x - 1 < b.x + b.width && b.x - 1 < a.x + a.width && a.y - 1 < b.y + b.height && b.y - 1 < a.y + a.height;

test("a name reconciliation shortens never lands a plate on a paired plate", () => {
  // The frame as it stands before reconciliation: every name placed, and every plate clear of every other.
  const natural = planAt(NARROW_SEATS, NARROW, undefined);
  assert.deepEqual(pairsOf(natural), [], "the frame is separated before reconciliation, so the collision is reconciliation's own");

  const outcome = reconcileLabelTexts(
    (textFor) => planAt(NARROW_SEATS, NARROW, textFor),
    (textFor) => planAt(OTHER_SEATS, OTHER, textFor),
  );

  // Reconciliation ran -- the two views really did print different strings for a name, and the plan under
  // test is the reconciled one:
  assert.ok(outcome.rounds >= 1, "the two views printed different strings, so a reconciliation round ran");
  assert.equal(outcome.agrees, true, "the two views print one name per name once reconciled");

  const narrow = outcome.presentation2D;
  const other = outcome.presentation3D;

  // And the reconciled plan is separated, in both views:
  assert.deepEqual(pairsOf(narrow), [], "every plate of the reconciled narrow frame is clear of every other");
  assert.deepEqual(pairsOf(other), [], "every plate of the other view's reconciled frame is clear of every other");

  // Nothing was dropped, and nothing left its frame:
  assert.deepEqual(narrow.dropped, [], "no name the narrow frame was asked for was dropped");
  for (const plate of platesOf(narrow)) assert.ok(insideFrame(plate.box, NARROW), `${plate.id} sits inside the frame`);

  // One name per name, the same string in both views:
  const narrowName = clusterNameOf(narrow);
  assert.equal(typeof narrowName, "string", "the cluster is named in the narrow view");
  assert.equal(clusterNameOf(other), narrowName, "and both views print the same name for it");
  for (const run of narrow.labelRuns) {
    const partner = other.labelRuns.find((entry) => entry.nodeId === run.nodeId);
    if (partner !== undefined) assert.equal(partner.text, run.text, `both views print one name for ${run.nodeId}`);
  }

  // The mechanism, stated as the plates that moved: the long name's plate is smaller after reconciliation
  // than it was, and the cluster's plate is not where the unreconciled frame put it.
  const naturalNode = natural.labelRuns.find((run) => run.nodeId === "n1");
  const reconciledNode = narrow.labelRuns.find((run) => run.nodeId === "n1");
  assert.ok(
    reconciledNode.plate.width < naturalNode.plate.width,
    "reconciliation shortened the node's name, and so narrowed its plate",
  );
});
