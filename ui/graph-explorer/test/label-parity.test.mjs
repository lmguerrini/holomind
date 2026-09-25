/** One name per label, in both views (Q2).
 *
 *  The two views fit the same scene into two different frames -- the 2D pane a per-axis fit with its own
 *  viewport padding, the 3D pane one uniform scale -- so the two ladders place the same names with
 *  different room to print them in, and until this work a node could be `change-line` in one view and
 *  `change-li…` in the other: the same mark, on the same page, under two names.
 *
 *  What this file pins is the rule that ends that: the mount runs a placement pass on scratch canvases,
 *  reconciles what the two frames would print (for every name at least one view placed, the shorter of the
 *  two printed strings), and hands the reconciled text back to both views as the starting text of every
 *  label -- iterating the two until they agree, because shortening one name's start moves the plates
 *  around it and a single round can leave one frame eliding below the shared start. The promise is per
 * *name*: for every node label and every cluster name the two views print, both print the same string,
 *  character for character, and where either view elides, both print the same run ending in the same
 *  ellipsis -- because both start from the same recorded text and shorten it only by cutting characters
 *  off its end, so the shorter run is a prefix of the longer one, and a prefix the longer view already
 *  placed is a string the shorter view places too.
 *
 *  The reconciliation is checked end to end through the renderers' own `textFor` option, at two frames of
 *  deliberately different aspect, on the golden document and on one with its own names stretched long --
 *  the long fixture is what makes the test fail without the rule, because its two natural drawings
 *  disagree (asserted, not assumed, before the reconciled drawings are checked). */

import { test } from "node:test";
import assert from "node:assert/strict";

import { reconcileLabelTexts, VIEWPORT_PADDING_CSS_PX } from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { createRenderer2D } from "graph-explorer/src/renderer2d.mjs";
import { createRenderer3D } from "graph-explorer/src/renderer3d.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The two frames this file draws into, of deliberately different aspect so the two ladders make
 *  different elision decisions: the 2D pane the narrower column the page gives it, the 3D pane the wider
 *  one, as the shipped stylesheet lays them out at a 1280x800 host. */
/** The padding is the literal the parity claim below was measured with, not the module's own constant: the
 *  check at the end of this file compares this figure against `VIEWPORT_PADDING_CSS_PX`, and a view built
 *  from the constant would make that comparison a restatement of this line. */
const VIEW_2D = Object.freeze({
  mode: "2d",
  viewport: { width: 523, height: 437, padding: 32 },
});
const VIEW_3D = Object.freeze({ mode: "3d", projection: "perspective", viewport: { width: 717, height: 437 } });

/** The golden document with its own names stretched long -- every node label and every cluster label
 *  carrying a suffix of its own -- so the two frames' ladders have names long enough to elide
 *  differently. No name is invented: each is the document's own label with more of the same characters. */
async function withLongNames() {
  const stretched = structuredClone(await loadGoldenDocument());
  for (const [index, node] of stretched.semantic.nodes.entries()) {
    node.label = `${node.label}.a-name-stretched-long-enough-to-elide-${index}`;
  }
  for (const [index, cluster] of stretched.presentation.visible_clusters.entries()) {
    cluster.label = `${cluster.label}-an-enclosure-named-at-length-${index}`;
  }
  return stretched;
}

/** A run as an elision of the text it stands for: the whole text, or the text's own first characters
 *  ending in the one ellipsis the placement pass writes. */
function isElisionOf(printed, full) {
  return printed === full || (printed.endsWith("…") && full.startsWith(printed.slice(0, -1)));
}

/** The names one presentation printed, by the key the reconciliation keys them by. */
function printedMapOf(presentation) {
  const printed = new Map();
  for (const run of presentation?.labelRuns ?? []) printed.set(`node:${run.nodeId}`, run.text);
  for (const run of presentation?.clusterRuns ?? []) printed.set(`cluster:${run.clusterId}`, run.text);
  return printed;
}

/** Runs the whole parity claim over one document: the two natural drawings, the reconciliation of what
 *  they printed (the mount's own rule, iterated to its fixed point), and the very maps that rule settled
 *  on -- checked against each other and against the texts the scene itself carries. */
async function assertParity(name, buildDocument, { requireNaturalDisagreement } = {}) {
  const document_ = await buildDocument();
  const scene = createExplorerController(document_).scene;
  const { document: fakeDocument } = createFakeContainer();
  const canvas2D = fakeDocument.createElement("canvas");
  const canvas3D = fakeDocument.createElement("canvas");

  // The two natural drawings first, so a disagreement below is over what the frames print of their own
  // accord -- before any reconciliation touched a start.
  const natural2D = createRenderer2D(canvas2D).draw(scene, VIEW_2D).presentation;
  const natural3D = createRenderer3D(canvas3D).draw(scene, VIEW_3D).presentation;
  const naturalPrinted2D = printedMapOf(natural2D);
  const naturalPrinted3D = printedMapOf(natural3D);
  if (requireNaturalDisagreement) {
    const disagreements = [...naturalPrinted2D.entries()].filter(([key, text]) => naturalPrinted3D.get(key) !== undefined && naturalPrinted3D.get(key) !== text);
    assert.ok(
      disagreements.length > 0,
      `${name}: the two natural drawings agree on every name, so nothing below tests the reconciliation`,
    );
  }

  // The page's own reconciliation, over the page's own drawing calls: both views drawn from the recorded
  // texts, reconciled, and drawn again from the reconciled starts until the two agree -- the same thunks
  // `mount` hands the rule, with the views this file named.
  const outcome = reconcileLabelTexts(
    (textFor) => createRenderer2D(canvas2D).draw(scene, VIEW_2D, { textFor }).presentation,
    (textFor) => createRenderer3D(canvas3D).draw(scene, VIEW_3D, { textFor }).presentation,
  );
  assert.ok(outcome.texts.size > 0, `${name}: neither view placed a single name`);
  if (requireNaturalDisagreement) {
    assert.ok(outcome.rounds > 0, `${name}: the reconciliation ran no round, though the natural drawings disagree`);
    assert.equal(outcome.agrees, true, `${name}: the reconciliation did not settle within its rounds`);
  }
  const printed2D = printedMapOf(outcome.presentation2D);
  const printed3D = printedMapOf(outcome.presentation3D);

  // The promise itself: every name both views print, they print identically -- 0 differ.
  const namesBothPrinted = [...printed2D.keys()].filter((key) => printed3D.has(key));
  assert.ok(namesBothPrinted.length > 0, `${name}: the two views place no name in common, so the parity claim is vacuous`);
  const differing = namesBothPrinted.filter((key) => printed2D.get(key) !== printed3D.get(key));
  assert.deepEqual(
    differing.map((key) => [key, printed2D.get(key), printed3D.get(key)]),
    [],
    `${name}: ${differing.length} of ${namesBothPrinted.length} names print different strings in the two views`,
  );

  // And each printed string is the name's own: the full text, or its own first characters ending in the
  // ellipsis -- never an invented name, never a middle cut, never two different ellipses. The same check
  // over the reconciled starts themselves says no start was invented either.
  const fullTextOf = (key) => {
    const [kind, id] = [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
    if (kind === "node") return String(scene.nodes.find((node) => node.id === id)?.label ?? "");
    return String(scene.clusters.all.find((cluster) => cluster.id === id)?.label ?? "");
  };
  for (const [key, text] of [...printed2D, ...printed3D, ...outcome.texts]) {
    const full = fullTextOf(key);
    assert.ok(full.length > 0, `${name}: a run was placed for ${key}, which the scene does not carry`);
    assert.ok(isElisionOf(text, full), `${name}: ${key} prints ${JSON.stringify(text)}, which is not its own text ${JSON.stringify(full)}`);
  }

  return { namesBothPrinted: namesBothPrinted.length, elided: [...printed2D.values()].filter((text) => text.endsWith("…")).length };
}

test("the golden document prints one string per name in both views", async () => {
  const { namesBothPrinted, elided } = await assertParity("the golden document", loadGoldenDocument);
  assert.ok(namesBothPrinted >= 30, `the golden document printed only ${namesBothPrinted} names in both views`);
  assert.ok(elided > 0, "the golden document elided no name in either view, so the elision half of the claim is untested");
});

test("a document whose names are long enough to elide differently prints one string per name in both views", async () => {
  // The fixture the claim is really about: the two natural drawings disagree (asserted inside), and the
  // reconciled drawings agree on every name both place. This is the test that fails without the rule --
  // with no `textFor`, the two views print the two strings their own ladders chose.
  const { namesBothPrinted, elided } = await assertParity("the long-name document", withLongNames, {
    requireNaturalDisagreement: true,
  });
  assert.ok(elided > 0, "the long-name fixture elided no name, so the elision half of the claim is untested");
  assert.ok(namesBothPrinted > 0);
});

test("the mount's own 2D padding is the padding the parity claim was measured with", async () => {
  // The 2D view's placement depends on the viewport padding the page hands it, so the claim above is only
  // the page's claim while VIEW_2D carries the mount's own number. This pins the two together: if the
  // mount's padding moves, this file's view must move with it or the parity it checks is a different
  // parity from the page's.
  assert.equal(
    VIEW_2D.viewport.padding,
    VIEWPORT_PADDING_CSS_PX,
    "the mount's viewport padding has moved away from the figure this file's views are drawn with, so the parity checked above is not the page's",
  );
  // And the frozen 2D projection honours it: the same scene, projected with and without the padding,
  // places at least one node at a different point -- the padding is live, not decorative.
  const scene = createExplorerController(await loadGoldenDocument()).scene;
  const withPadding = projectSceneToScreen(scene, VIEW_2D).screenPositions;
  const withoutPadding = projectSceneToScreen(scene, { ...VIEW_2D, viewport: { ...VIEW_2D.viewport, padding: 0 } }).screenPositions;
  const moved = [...withPadding.keys()].filter((id) => {
    const a = withPadding.get(id);
    const b = withoutPadding.get(id);
    return Math.abs(a[0] - b[0]) > 1e-9 || Math.abs(a[1] - b[1]) > 1e-9;
  });
  assert.ok(moved.length > 0, "the viewport padding moved no node, so it is not the input the fit reads");
});

test("a pair the rounds cannot settle is forced to the shorter text, not left printing two strings", () => {
  // The reconciliation's loop is bounded, and the corner the bound exists for is real: one frame with room
  // for the start it is given and one frame a single character short of it shortens the shared start by
  // exactly one character per round, so four rounds is not enough and the loop exits with the two frames
  // still printing different strings for one node -- the one thing the whole reconciliation exists to end.
  // The frames here are stubs rather than renderers, because the corner is a property of the rule and not
  // of any document: a stub that prints the start it is given, and one that prints the start cut by one
  // character (the same cut the placement pass's own `elideTo` makes), is exactly the worst case.
  const full = "abcdefghijkl";
  const prints = (start, cut) => {
    const length = Math.max(4, start.length - cut);
    return length >= start.length ? start : `${start.slice(0, length - 1)}…`;
  };
  const frame = (cut) => (textFor) => ({
    labelRuns: [{ nodeId: "n1", text: prints(textFor ? textFor("node", "n1") : full, cut) }],
    clusterRuns: [],
  });

  // The two natural drawings disagree, so there is a reconciliation to run at all.
  assert.notEqual(prints(full, 0), prints(full, 1));

  const outcome = reconcileLabelTexts(frame(0), frame(1));
  assert.equal(outcome.agrees, true, "the reconciliation left the two frames printing different strings for one node");
  assert.ok(outcome.rounds > 4, `the reconciliation settled in ${outcome.rounds} rounds: the bounded loop's own exit was never reached`);
  const [twoD] = outcome.presentation2D.labelRuns;
  const [threeD] = outcome.presentation3D.labelRuns;
  assert.equal(twoD.text, threeD.text, "the two frames still print two strings for the one node");
  // The string they settled on is the document's own name, cut the way the pass cuts -- never invented, and
  // never the full name one frame could not print.
  assert.ok(isElisionOf(twoD.text, full), `${twoD.text} is not an elision of the name it stands for`);
  assert.ok(twoD.text.length < full.length, "the frames agreed on a name one of them had no room for");
  // And the `textFor` the mount hands its painting pass is the same string, so the frames a reader sees are
  // the frames this rule settled on rather than a fresh pair of drawings nothing reconciled.
  assert.equal(outcome.textFor("node", "n1"), twoD.text);
});
