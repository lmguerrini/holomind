/** The pass seats cluster names hardest-first, and the frame says so.
 *
 *  The 3D column of a 1400x1400 host is the frame this exists for. Seated in the document's own cluster
 *  order, the name of `expansion:hm.primitive.yijing.trigrams.qian:1` is left with nowhere clear to go --
 *  every candidate the pass offers it, at every length of its elision ladder, is inside the frame and on
 *  a plate or a disc -- and it is drawn on a collision at (210.0, 397.5), exactly on top of the name of
 *  `bridge:tradition:tradition.golden.snapshot-alchemical`, which had room elsewhere and took that
 *  position first. Both names are readable only as a smear of overlapping glyphs.
 *
 *  The order was the whole of it: the same rule, seating the name with the fewest clear positions first,
 *  puts both down clear. These frames are the 3D columns of the two hosts the explorer is measured in, and
 *  the check is the pass's own promise -- a name is placed where it collides least only when its whole
 *  ladder is exhausted -- so it fails outright on a name seated on a collision in a frame with room.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { createRenderer3D } from "graph-explorer/src/renderer3d.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The 3D backing store of a host's 3D column: the column's own CSS box, at the ratio the view scales by.
 *  The widths are the ones a 1280x800 and a 1400x1400 host lay the two views out as. */
const COLUMNS = [
  { name: "a 1280x800 host's 3D column", width: 620, height: 420 },
  { name: "a 1400x1400 host's 3D column", width: 680, height: 420 },
];

async function presentation3DAt({ width, height }) {
  const { document } = createFakeContainer();
  const canvas = document.createElement("canvas");
  const renderer = createRenderer3D(canvas);
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const result = renderer.draw(scene, { mode: "3d", projection: "perspective", viewport: { width, height, padding: 48 }, pixelRatio: 1 }, {});
  return { scene, presentation: result.presentation, viewport: { width, height } };
}

function insideFrame(box, viewport) {
  return box.x >= 0 && box.y >= 0 && box.x + box.width <= viewport.width && box.y + box.height <= viewport.height;
}

test("every cluster name the document carries is seated, and none is seated on a collision, in the frames with room for them", async () => {
  for (const { name, width, height } of COLUMNS) {
    const { scene, presentation, viewport } = await presentation3DAt({ width, height });
    assert.equal(
      presentation.clusterRuns.length,
      scene.clusters.all.length,
      `${name}: the pass dropped a cluster's own name (${presentation.clusterRuns.length} of ${scene.clusters.all.length})`,
    );
    for (const run of presentation.clusterRuns) {
      assert.ok(insideFrame(run.plate, viewport), `${name}: ${run.clusterId}'s plate leaves the frame`);
      assert.ok(run.text.length > 0, `${name}: a placed cluster name carries no text`);
      assert.equal(
        run.overlaps,
        0,
        `${name}: ${run.clusterId} was seated on ${run.overlaps} collision(s) in a frame with room for it`,
      );
    }
  }
});

test("the crowded name and the name it was crowded by are both seated clear in the 1400x1400 3D column", async () => {
  // Named, so a later change to the rule has to answer for these two and not merely for a count.
  const CROWDED = "expansion:hm.primitive.yijing.trigrams.qian:1";
  const RIVAL = "bridge:tradition:tradition.golden.snapshot-alchemical";
  const { presentation } = await presentation3DAt({ width: 680, height: 420 });
  const byId = new Map(presentation.clusterRuns.map((run) => [run.clusterId, run]));
  for (const id of [CROWDED, RIVAL]) {
    const run = byId.get(id);
    assert.ok(run, `${id} carries no placed name`);
    assert.equal(run.overlaps, 0, `${id} is seated on a collision`);
  }
  const one = byId.get(CROWDED).plate;
  const other = byId.get(RIVAL).plate;
  const disjoint = one.x + one.width <= other.x || other.x + other.width <= one.x || one.y + one.height <= other.y || other.y + other.height <= one.y;
  assert.ok(disjoint, `${CROWDED} and ${RIVAL} are still drawn on top of one another`);
});
