/** AC2's second half, made checkable: a label pair the pass genuinely cannot separate is *named* -- by the
 *  plan, by the handle and on the page -- rather than drawn silently on top of a mark.
 *
 *  The placement pass seats a label at the position that collides least only once its whole ladder is
 *  exhausted, and it has always counted what that position still touches (`overlaps`). A count is not a
 *  name: a reader looking at a plate sitting on another plate, or on a mark, could be told *which* two
 *  things the frame could not separate, and until now nothing carried that. The plan now records
 *  the identity of every thing a fallback placement collides with (`overlapPartners`, as the document's
 *  own node or cluster id, and as the kind of drawn thing -- a node's label, the mark that label belongs
 *  to, or a cluster's name), `planPresentation` lists the pairs, `mount` exposes the list through its
 *  handle (`labelOverlaps()`) and states it in one sentence in the deck.
 *
 *  Two fixtures force the case. The first is hand-built -- nine nodes recorded at one point in a 120x90
 *  frame, where the ladder runs out of free positions and seats exactly one pair on a collision -- and is
 *  the same scene at a roomy frame, where nothing collides, as the canary that the assertion is about
 *  crowding rather than about the arithmetic being wrong everywhere. The second is the repository's own
 *  golden document at a 300x200 host box, where its *own* recorded positions leave three pairs no room,
 *  one of them in the 3D view: that is the recorded case, and it goes through `mount` end to end. */

import { test } from "node:test";
import assert from "node:assert/strict";

import { CLUSTER_NAME_KIND, NODE_LABEL_KIND, NODE_MARK_KIND, planPresentation } from "graph-explorer/src/labels.mjs";
import { mount } from "graph-explorer/src/mount.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The frame the hand-built fixture is crowded at, and the frame it is roomy at. Nine plates of a node
 *  label at one point fit inside the first and cannot fit inside a 120x90 frame: at 128x96 the ladder's
 *  last ring is the last position inside the frame, and one label is seated on a collision there. */
const TIGHT = { width: 120, height: 90 };
const ROOMY = { width: 640, height: 480 };

/** The host boxes the golden document is mounted into. The first is the box its own positions leave three
 *  label pairs no room in -- a small host, the shape a cramped window gives the two frames -- and the
 *  second is the box the rest of the suite mounts it at, where every label is seated clear.
 *
 *  The crowded box used to be 320x240. It is not any more: that box's three pairs were a cluster's name
 *  seated on a plate its own neighbourhood had already filled, and the pass now steps such a name outward
 *  into clear canvas instead, so a 320x240 host separates every name it is given and this fixture would
 *  have gone on passing without ever reaching the clause it exists for. A 300x200 host is one the document
 *  still cannot separate -- its own recorded positions put three pairs on top of one another there, one of
 *  them in the 3D view -- so the naming clause is still exercised rather than merely asserted. */
const CROWDED_HOST = { width: 300, height: 200 };
const ROOMY_HOST = { width: 620, height: 420 };

/** Nine nodes whose own recorded positions are the same point, so every one of their marks is drawn at the
 *  same place and their labels have to be pushed out of each other's way. */
function crowdedScene(count = 9) {
  const nodes = Array.from({ length: count }, (_, index) => ({ id: `n${index}`, label: `node${index}`, kind: "concept" }));
  return { nodes, clusters: { all: [] } };
}

function planAt(viewport, count = 9) {
  const scene = crowdedScene(count);
  const screenPositions = new Map();
  const radiusById = new Map();
  for (const node of scene.nodes) {
    screenPositions.set(node.id, [viewport.width / 2, viewport.height / 2]);
    radiusById.set(node.id, 5);
  }
  return planPresentation(scene, { screenPositions, radiusById, viewport });
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

test("a label the ladder cannot seat free carries the identity of what it was seated on, and of nothing else", () => {
  const tight = planAt(TIGHT);
  assert.deepEqual(
    tight.overlaps,
    [{ from: { kind: NODE_LABEL_KIND, id: "n8" }, to: { kind: NODE_LABEL_KIND, id: "n0" } }],
    "the frame that seats a label on a collision no longer reports the pair it could not separate",
  );
  const colliding = tight.labelRuns.filter((run) => run.overlaps > 0);
  assert.equal(colliding.length, 1, "the crowded fixture no longer reports exactly the one colliding label");
  const [run] = colliding;
  assert.equal(run.nodeId, "n8", "the colliding label is no longer the one the fixture forces");
  assert.deepEqual(
    run.overlapPartners,
    [{ kind: NODE_LABEL_KIND, id: "n0" }],
    "the run's own account of what it sits on does not name the label it was seated on",
  );
  assert.equal(run.overlaps, run.overlapPartners.length, "the count and the identities of a run's collisions disagree");
  // The pair is reported from the colliding side only: the label that got there first was seated clear, and
  // a plan that reported it as overlapping something would be naming a collision that is not drawn.
  for (const other of tight.labelRuns) {
    if (other.nodeId === run.nodeId) continue;
    assert.equal(other.overlaps, 0, `${other.nodeId} was seated clear and is reported as colliding`);
  }
  // Every run that collides nothing carries an empty list rather than an absent field, so a caller reads the
  // same two fields whatever the frame turned out to be.
  for (const other of tight.labelRuns) {
    assert.ok(Array.isArray(other.overlapPartners), `${other.nodeId}'s run carries no partner list at all`);
  }
});

test("the same scene at a frame with room reports no pair at all -- the canary for the fixture above", () => {
  const roomy = planAt(ROOMY);
  assert.deepEqual(roomy.overlaps, [], "a frame with room for every label reported a pair it could not separate");
  for (const run of roomy.labelRuns) {
    assert.equal(run.overlaps, 0, `${run.nodeId} was seated on a collision in a frame with room for it`);
    assert.deepEqual(run.overlapPartners, [], `${run.nodeId} carries a partner in a frame with room for it`);
  }
});

test("a host box the document's own positions crowd makes mount name the pairs, in the handle and on the page", async () => {
  const { container } = createFakeContainer({ hostBox: () => CROWDED_HOST });
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });

  const pairs = explorer.labelOverlaps();
  assert.ok(Array.isArray(pairs), "the handle carries no label pair list");
  assert.equal(pairs.length, 3, "the crowded host no longer leaves exactly the three pairs this fixture forces");
  assert.ok(
    pairs.some((pair) => pair.view === "3d"),
    "no pair is reported for the 3D view, which is the clause that was found unimplemented",
  );
  // The 3D pair, pinned: a cluster's name seated on a node's label, both named by the document's own ids.
  assert.deepEqual(
    pairs.find((pair) => pair.view === "3d"),
    { view: "3d", from: { kind: CLUSTER_NAME_KIND, id: "bridge:tradition:tradition.golden.snapshot-alchemical" }, to: { kind: NODE_LABEL_KIND, id: "hm.primitive.yijing.trigrams.kun" } },
    "the 3D pair is no longer the cluster name over the node label the fixture forces",
  );
  for (const pair of pairs) {
    assert.ok(["2d", "3d"].includes(pair.view), `a pair is reported for a view named ${pair.view}`);
  }

  // The page states the same pairs, in one sentence, in the deck -- not merely on the handle.
  const element = findByClass(container, "graph-explorer-label-overlap");
  assert.ok(element, "the page carries no sentence for the pairs it could not separate");
  const deck = findByClass(container, "graph-explorer-panels");
  assert.ok(deck && walk(deck).includes(element), "the sentence is not a panel of the deck, so a reader would not reach it");
  assert.ok(deck.children.includes(element), "the sentence is not a direct item of the deck's column, so its height is not the deck's to scroll");
  const sentence = element.textContent;
  assert.ok(
    sentence.startsWith("this frame could not separate 3 pairs of labels:"),
    `the sentence does not state how many pairs there are: ${JSON.stringify(sentence)}`,
  );
  for (const pair of pairs) {
    const phrase =
      pair.from.kind === CLUSTER_NAME_KIND
        ? `the name of cluster ${pair.from.id}`
        : pair.from.kind === NODE_MARK_KIND
          ? `the mark of node ${pair.from.id}`
          : `the label of node ${pair.from.id}`;
    assert.ok(sentence.includes(phrase), `the sentence does not name ${phrase}`);
    const other =
      pair.to.kind === CLUSTER_NAME_KIND
        ? `the name of cluster ${pair.to.id}`
        : pair.to.kind === NODE_MARK_KIND
          ? `the mark of node ${pair.to.id}`
          : `the label of node ${pair.to.id}`;
    assert.ok(sentence.includes(`${phrase} over ${other}`), `the sentence does not name the pair ${phrase} over ${other}`);
  }
  // The sentence is about the frame that is drawn, and the handle answers with the same list rather than a
  // copy a host can edit into disagreeing with it.
  assert.ok(Object.isFrozen(pairs), "the handle hands out a list a caller can rewrite in place");
  explorer.unmount();
});

test("a host box the document is comfortable in gets no element and no pair -- the canary for the test above", async () => {
  const { container } = createFakeContainer({ hostBox: () => ROOMY_HOST });
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  assert.deepEqual(explorer.labelOverlaps(), [], "a roomy host reports a pair it could not separate");
  assert.equal(findByClass(container, "graph-explorer-label-overlap"), null, "a roomy host carries a sentence about pairs it does not have");
  assert.equal(
    findByClass(container, "graph-explorer-panels").children.length,
    7,
    "the overlap sentence left an element behind in the deck of a document with no overlaps",
  );
  explorer.unmount();
});
