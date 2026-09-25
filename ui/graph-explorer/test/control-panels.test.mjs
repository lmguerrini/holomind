/** The controls on the shipped page.
 *
 *  `mount` builds a scaffold whose three panels were, until this work, empty boxes: the document's lens
 *  states, its paths and its precomputed neighbourhoods were reachable through the returned handle and
 *  nowhere a reader could press. What this file pins is the second surface, and the one a page actually
 *  shows: one real `<button>` per thing the document itself carries, wired to the controller's own
 *  methods, operable by pointer and by keyboard, and measured -- every activation below is a dispatch on
 *  the element, and what it did is read back off the canvas, the panel's own sentence and the dataset
 *  limit notice.
 *
 *  The subjects are the two the rest of this suite uses: the element tree `mount` builds inside a
 *  hand-built container (so a press is a real dispatch through a real listener), and the document's own
 *  scene, which supplies the ids and the ids only -- no expectation below invents a lens, a path, a seed
 *  or a neighbourhood the document does not record. A control that has nothing to offer is checked in
 *  words, in the panel, in the very words the module exports.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile, rm } from "node:fs/promises";
import path from "node:path";

import {
  NO_LENS_STATE_SENTENCE,
  NO_PATH_SENTENCE,
  NO_REPLAY_SENTENCE,
  NO_SELECTED_NODE_SENTENCE,
  TWO_LENSES_CHOSEN_SENTENCE,
  mount,
} from "graph-explorer/src/mount.mjs";
import { NO_RECORDED_NEIGHBOURHOOD_NOTICE, createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { CLUSTER_OUTLINE_HUE, LABEL_LEADER_HUE, RELATION_EMPHASIS_HUE, markForNode } from "graph-explorer/src/marks.mjs";
import { buildIntoScratch } from "./support/built-page.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The seed the rest of this suite already measures its expansions on: a node of the golden document's own
 *  scene that the document records two precomputed neighbourhood layers for. */
const SEED_ID = "hm.primitive.yijing.trigrams.qian";

/** The two hues the 2D pass paints annotation in rather than relations -- a cluster's enclosure and a
 *  label's leader -- left out of every relation count below, exactly as the feedback suite leaves them
 *  out. */
const ANNOTATION_HUES = new Set([CLUSTER_OUTLINE_HUE, LABEL_LEADER_HUE]);

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

function findIn(panel, className) {
  return walk(panel).find((element) => element.className === className) ?? null;
}

/** Every button inside `panel`, in document order -- which is also the order Tab reaches them in, since
 *  every one of them is a native `<button>` and nothing here sets a `tabindex` of its own. */
function buttonsIn(panel) {
  return walk(panel).filter((element) => element.tagName === "button");
}

/** The relation strokes a draw painted: everything on the context that is not annotation. */
function relationStrokes(context) {
  return context.strokes.filter((stroke) => !ANNOTATION_HUES.has(stroke.strokeStyle));
}

/** The frame as a reader can count it: the marks on the 2D canvas and the relation strokes under them. */
function frame(context) {
  return { arcs: context.arcs.length, strokes: relationStrokes(context).length };
}

/** The radii of the arcs drawn since `marker`: one per node the last draw placed, in the scene's own order,
 *  which is the order the 2D pass places them in. */
function radiiSince(context, marker) {
  return context.arcs.slice(marker).map((arc) => arc.radius);
}

/** The radii of the mark arcs drawn since `marker`, with the rings left out. A ring is a second arc at the
 *  same centre one pixel wider (`RING_WIDTH_PX` is 2), so the arc that has a sibling one pixel inside it is
 *  the ring and the mark is the one that does not -- which is what makes the lens channel readable off a
 *  frame that an emphasis is also drawing rings into. */
function discRadiiSince(context, marker) {
  const arcs = context.arcs.slice(marker);
  return arcs
    .filter(
      (arc) =>
        !arcs.some((other) => other.x === arc.x && other.y === arc.y && Math.abs(other.radius - (arc.radius - 1)) < 1e-9),
    )
    .map((arc) => arc.radius);
}

/** The disc radii the mark table gives every node under `activeLensId` -- the very rule the renderer draws
 *  from, so a comparison pressed on the panel is checked against the drawing and not against a second
 *  opinion about what a lens means. */
function discRadii(scene, activeLensId) {
  return scene.nodes.map((node) => markForNode(node, { activeLensId }).radius);
}

/** The disc radii the mark table gives every node under a whole set of lenses at once: the combined reading
 *  a two-lens comparison draws. Held to the same rule as `discRadii` above -- read off the mark table, so
 *  the panel's own drawing is what is asserted and never a second opinion about what a pair means. */
function combinedDiscRadii(scene, activeLensIds) {
  return scene.nodes.map((node) => markForNode(node, { activeLensIds }).radius);
}

/** Which lenses the panel shows as chosen, read off the controls' own `aria-pressed` rather than off a
 *  variable this file keeps: what a reader is told is what is asserted. */
function pressedLensIds(panels) {
  return buttonsIn(panels.lens)
    .filter((button) => button.getAttribute("aria-pressed") === "true")
    .map((button) => button.textContent);
}

/** What the panel says its own controls did, in the words a reader reads -- the half of a control's answer
 *  that is drawn on the page. The controller's answers themselves are pinned where they are returned
 *  (`test/controller-undo.test.mjs` and the controller's own suite); what is pinned here is that a press on
 *  the shipped page performs the very act those answers describe, and draws it. */
function sentenceOf(panel) {
  return findIn(panel, "graph-explorer-control-status").textContent;
}

/** The controller's own answer to the last activation this panel drove, read back off the panel rather than
 *  off a variable this file kept: the panel carries the result the controller returned, verbatim, and this
 *  reads exactly that. A panel no control of which has been activated carries the empty string, which is
 *  why this is only ever called after an activation below. */
function resultOf(panel) {
  return JSON.parse(findIn(panel, "graph-explorer-control-result").textContent);
}

function panelsOf(container) {
  return {
    lens: findByClass(container, "graph-explorer-lens-controls"),
    replay: findByClass(container, "graph-explorer-path-controls"),
    expansion: findByClass(container, "graph-explorer-expansion-controls"),
    notice: findByClass(container, "graph-explorer-dataset-limit-notice"),
  };
}

/** A mount over `document_` in a container with no layout -- the renderers' own 640x480 default, so every
 *  placement below is the one a document-only host sees and the 2D canvas is the only drawing surface. */
function mounted(document_) {
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: document_, reducedMotion: true });
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  return {
    container,
    explorer,
    panels: panelsOf(container),
    canvas2D,
    context: canvas2D.getContext("2d"),
    root: container.children[0],
  };
}

async function mountedGolden() {
  const document_ = await loadGoldenDocument();
  return { document_, scene: createExplorerController(document_).scene, ...mounted(document_) };
}

/** The golden document with its one recorded emphasis split across two of its own lens states. Every number
 *  stays the document's own -- the entries are dealt out between two lenses, none is invented, summed or
 *  scaled. The golden document records emphasis for a single lens, so a pair drawn from it would combine to
 *  exactly what that one lens draws alone, and a comparison test run on it would pass just as well against
 *  the old one-lens-per-view drawing. Split, the pair is a pair: each lens contributes nodes the other does
 *  not, and the combination is neither of them. */
function withSplitLensEmphasis(document_) {
  const split = structuredClone(document_);
  const lensWithEmphasis = split.lens_states.find((lens) => Object.keys(lens.emphasis).length > 0);
  const otherLens = split.lens_states.find((lens) => lens !== lensWithEmphasis);
  const entries = Object.entries(lensWithEmphasis.emphasis);
  otherLens.emphasis = Object.fromEntries(entries.filter((_, index) => index % 2 === 0));
  lensWithEmphasis.emphasis = Object.fromEntries(entries.filter((_, index) => index % 2 === 1));
  return { split, firstLensId: lensWithEmphasis.lens_id, secondLensId: otherLens.lens_id };
}

// ---------------------------------------------------------------------------------------------
// The panels are populated, and every panel has something to say
// ---------------------------------------------------------------------------------------------

test("each panel carries one labelled control per thing the document records, and a sentence", async () => {
  const { scene, panels, explorer } = await mountedGolden();
  try {
    // The lens panel: one button per lens state, named with that lens's own id, and nothing else.
    const lensButtons = buttonsIn(panels.lens);
    assert.equal(lensButtons.length, scene.lensStates.length, "the lens panel does not carry one control per lens state");
    assert.deepEqual(lensButtons.map((button) => button.textContent), scene.lensStates.map((lens) => lens.lensId));
    assert.ok(lensButtons.every((button) => button.getAttribute("type") === "button"));
    assert.ok(lensButtons.every((button) => button.getAttribute("aria-pressed") === "false"), "a lens is shown as pressed before anything was chosen");

    // The replay panel: one button per path, labelled with the path's own provenance and title, plus the
    // one control that stops a replay.
    const replayButtons = buttonsIn(panels.replay);
    assert.equal(replayButtons.length, scene.paths.length + 1, "the replay panel is missing a path control or the stop control");
    const pathButtons = replayButtons.slice(0, scene.paths.length);
    for (const [index, path] of scene.paths.entries()) {
      assert.ok(["CURATED", "DERIVED"].includes(path.provenance), `path ${path.id} carries no provenance to label a control with`);
      assert.ok(
        pathButtons[index].textContent.startsWith(path.provenance),
        `the control for ${path.id} does not lead with its provenance: ${JSON.stringify(pathButtons[index].textContent)}`,
      );
      assert.ok(pathButtons[index].textContent.includes(path.title), `the control for ${path.id} does not carry its own title`);
    }
    assert.equal(replayButtons.at(-1).textContent, "stop replay");

    // The expansion panel: the two controls that name the node they will act on.
    assert.equal(buttonsIn(panels.expansion).length, 2, "the expansion panel does not carry its two controls");

    // No panel is an empty box: each carries its caption and the sentence its own controls speak through,
    // and the sentence is in the panel as text rather than only in an attribute.
    for (const name of ["lens", "replay", "expansion"]) {
      const panel = panels[name];
      assert.ok(panel.textContent.trim().length > 0, `the ${name} panel is an empty box`);
      assert.ok(findIn(panel, "graph-explorer-control-label"), `the ${name} panel carries no label`);
      const status = findIn(panel, "graph-explorer-control-status");
      assert.ok(status, `the ${name} panel carries no sentence element`);
      assert.equal(status.getAttribute("role"), "status", `the ${name} panel's sentence is not announced when it changes`);
      assert.ok(status.textContent.trim().length > 0, `the ${name} panel's sentence is empty`);
    }
    assert.ok(panels.lens.textContent.includes("compare lenses"), "the lens panel does not say what it is for");
    assert.ok(panels.replay.textContent.includes("replay a path"), "the replay panel does not say what it is for");
    assert.ok(panels.expansion.textContent.includes("neighbourhood"), "the expansion panel does not say what it is for");

    // The row of controls is a named group, so a reader who reaches the buttons hears what the row is for
    // before the first of them.
    for (const panel of [panels.lens, panels.replay, panels.expansion]) {
      const group = findIn(panel, "graph-explorer-control-group");
      assert.ok(group, "a panel's controls are not gathered into a group");
      assert.equal(group.getAttribute("role"), "group");
      assert.ok((group.getAttribute("aria-label") ?? "").length > 0, "a panel's control group has no accessible name");
    }
  } finally {
    explorer.unmount();
  }
});

test("a document that records no lens state and no path says so in the panel, in the module's own words", async () => {
  const document_ = structuredClone(await loadGoldenDocument());
  document_.lens_states = [];
  document_.paths = [];
  const { panels, explorer } = mounted(document_);
  try {
    assert.equal(buttonsIn(panels.lens).length, 0, "a lens control was invented for a document with no lens state");
    assert.equal(buttonsIn(panels.replay).length, 0, "a path control was invented for a document with no path");
    assert.equal(findIn(panels.lens, "graph-explorer-control-label").textContent, NO_LENS_STATE_SENTENCE);
    assert.equal(findIn(panels.replay, "graph-explorer-control-label").textContent, NO_PATH_SENTENCE);
    assert.ok(panels.lens.textContent.includes(NO_LENS_STATE_SENTENCE));
    assert.ok(panels.replay.textContent.includes(NO_PATH_SENTENCE));
    // The panel with nothing to offer is still not an empty box, and neither is the one control that is
    // always there: the expansion panel says what it needs.
    assert.equal(sentenceOf(panels.expansion), NO_SELECTED_NODE_SENTENCE);
    assert.ok(panels.expansion.textContent.includes("no node is selected"));
  } finally {
    explorer.unmount();
  }
});

// ---------------------------------------------------------------------------------------------
// Compare
// ---------------------------------------------------------------------------------------------

test("pressing a lens draws both views under it; pressing a second draws both views under the two together; a third is refused in words", async () => {
  const { split, firstLensId, secondLensId } = withSplitLensEmphasis(await loadGoldenDocument());
  const { explorer, context, panels } = mounted(split);
  const scene = createExplorerController(split).scene;
  try {
    // The lens the panel's first press uses: one this fixture actually carries emphasis for, so the frame
    // has something to change. A lens that emphasises nothing would draw the same frame and prove nothing,
    // so the fixture is asserted rather than assumed.
    const unemphasisedRadii = discRadii(scene, null);
    assert.ok(
      discRadii(scene, firstLensId).some((radius, index) => radius !== unemphasisedRadii[index]),
      "the lens this test presses first does not change a single drawn disc",
    );

    const lensButtons = buttonsIn(panels.lens);
    const buttonFor = (lensId) => lensButtons.find((button) => button.textContent === lensId);
    // The two the panel will be made to choose, by their own ids: the pair the fixture split its emphasis
    // across. Named rather than searched for, because the test below is about what a named pair draws.
    const firstButton = buttonFor(firstLensId);
    const secondButton = buttonFor(secondLensId);
    assert.ok(firstButton && secondButton, "the fixture does not carry the two distinct lens states this test compares");

    // One lens: both views are drawn under it, against none -- the 2D pass's own radii say so.
    let marker = context.arcs.length;
    firstButton.dispatch("click", {});
    assert.deepEqual(pressedLensIds(panels), [firstButton.textContent]);
    assert.deepEqual(
      radiiSince(context, marker),
      discRadii(scene, firstButton.textContent).slice(0, context.arcs.length - marker),
      "the lens the panel pressed is not the lens the 2D view was drawn under",
    );
    assert.equal(sentenceOf(panels.lens), `toggled: ${firstButton.textContent} — both views are drawn under it, against none`);

    // Two lenses: the pair drawn together -- both views under the emphasis the two of them carry, which is
    // what the 2D pass's own radii are checked against. The test that this is a combination and not one of
    // the two alone is made first, on the fixture: a pair whose combined radii happened to equal the
    // primary lens's own would leave the assertion below true of the old single-lens drawing too.
    const pairRadii = combinedDiscRadii(scene, [firstButton.textContent, secondButton.textContent]);
    assert.notDeepEqual(
      pairRadii,
      discRadii(scene, firstButton.textContent),
      "the fixture's pair draws the same discs together as its first lens draws alone, so the combined drawing below would prove nothing",
    );
    assert.notDeepEqual(
      pairRadii,
      discRadii(scene, secondButton.textContent),
      "the fixture's pair draws the same discs together as its second lens draws alone, so the combined drawing below would prove nothing",
    );
    marker = context.arcs.length;
    secondButton.dispatch("click", {});
    assert.deepEqual(
      [...pressedLensIds(panels)].sort(),
      [firstButton.textContent, secondButton.textContent].sort(),
      "the two lenses the panel pressed are not the two it shows as chosen",
    );
    // What the pair draws is what the panel says it draws: the sentence names the view that carries the
    // comparison (the 2D one) and what each of the three memberships is drawn in, and the 2D view's own
    // radii are checked against the mark table's combined rule for the very pair the panel names -- the
    // panel's words and the drawing are one claim, twice.
    assert.equal(
      sentenceOf(panels.lens),
      `the pair ${firstButton.textContent} and ${secondButton.textContent}: the 2D view carries the comparison, drawing each node it records in that lens's own hue and each node both record in the third; the 3D view draws the two lenses' emphasis together in its own kind hues`,
    );
    assert.deepEqual(
      radiiSince(context, marker),
      pairRadii.slice(0, context.arcs.length - marker),
      "the compared pair did not draw the 2D view under the two lenses together",
    );

    // The pair stands against a draw the lens panel did not ask for. The replay press below draws the frame
    // for its own reason, and the two lenses are still drawn together rather than the drawing falling back to
    // the first of them: what a reader is looking at stays the reading the panel says is chosen, until the
    // pair is taken back the way it was made. The stop is the same claim from the other side -- the pair is
    // still the pair once the replay's own emphasis is out of the frame again.
    marker = context.arcs.length;
    buttonsIn(panels.replay)[0].dispatch("click", {});
    let discs = discRadiiSince(context, marker);
    assert.deepEqual(discs, pairRadii.slice(0, discs.length), "a replay dropped the compared pair back to a single lens");
    marker = context.arcs.length;
    buttonsIn(panels.replay).at(-1).dispatch("click", {});
    discs = discRadiiSince(context, marker);
    assert.deepEqual(discs, pairRadii.slice(0, discs.length), "stopping a replay dropped the compared pair back to a single lens");

    // A third: the comparison is a pair, so the press changes nothing at all and the panel says why.
    const thirdButton = lensButtons.find((button) => !pressedLensIds(panels).includes(button.textContent));
    assert.ok(thirdButton, "the golden document carries no unpicked lens state, so the refusal below is untested");
    const frameBefore = frame(context);
    thirdButton.dispatch("click", {});
    assert.deepEqual(frame(context), frameBefore, "a refused third lens redrew the frame");
    assert.equal(thirdButton.getAttribute("aria-pressed"), "false");
    assert.equal(sentenceOf(panels.lens), TWO_LENSES_CHOSEN_SENTENCE);
    assert.deepEqual(
      [...pressedLensIds(panels)].sort(),
      [firstButton.textContent, secondButton.textContent].sort(),
      "a refused press replaced one of the two chosen lenses",
    );

    // Unpicking the primary draws the remaining lens again, and the pair is a pair no longer.
    marker = context.arcs.length;
    firstButton.dispatch("click", {});
    assert.deepEqual(pressedLensIds(panels), [secondButton.textContent]);
    assert.equal(sentenceOf(panels.lens), `toggled: ${secondButton.textContent} — both views are drawn under it, against none`);
    assert.deepEqual(
      radiiSince(context, marker),
      discRadii(scene, secondButton.textContent).slice(0, context.arcs.length - marker),
      "unpicking a lens did not redraw the 2D view under the one that is left",
    );
  } finally {
    explorer.unmount();
  }
});

test("the same lens legend applies to a document whose lens states emphasise nothing: the frame is drawn, and is simply unchanged", async () => {
  // The other half of the comparison, and the one a reader of the golden document never sees: a lens that
  // records no emphasis is a lens under which every disc keeps its base radius. The panel still presses,
  // still reports, and the frame it draws is the one the document's own table gives it -- no radius is
  // invented to make the comparison look like something.
  const document_ = structuredClone(await loadGoldenDocument());
  for (const lens of document_.lens_states) delete lens.emphasis;
  const scene = createExplorerController(document_).scene;
  const { explorer, context, panels } = mounted(document_);
  try {
    const lensId = scene.lensStates[0].lensId;
    const marker = context.arcs.length;
    buttonsIn(panels.lens)[0].dispatch("click", {});
    assert.deepEqual(radiiSince(context, marker), discRadii(scene, null).slice(0, context.arcs.length - marker));
    // A lens that records no emphasis is said to be that, in words, rather than reported as a reading it
    // did not make -- the sentence is the one thing that distinguishes this press from a press of a lens
    // that does emphasise, because the drawing itself is the same either way.
    assert.equal(
      sentenceOf(panels.lens),
      `toggled: ${lensId} records no emphasis in this document: it marks no node, so both views are drawn exactly as they are with no lens chosen`,
    );
    assert.deepEqual(pressedLensIds(panels), [lensId]);
  } finally {
    explorer.unmount();
  }
});

// ---------------------------------------------------------------------------------------------
// Replay
// ---------------------------------------------------------------------------------------------

test("pressing a path replays it into the frame, and the stop control takes it back out again", async () => {
  const { scene, explorer, context, panels } = await mountedGolden();
  try {
    const path_ = scene.paths[0];
    assert.ok(path_.orderedNodeIds.length > 0, "the golden document's first path walks no node");
    assert.ok(path_.relations.length > 0, "the golden document's first path walks no relation");
    const drawnNodes = scene.nodes.length;
    const drawnEdges = scene.edges.length;

    // Nothing is being replayed at mount, and the panel says exactly that.
    assert.equal(sentenceOf(panels.replay), NO_REPLAY_SENTENCE);

    // The path's own button: replay rings its nodes and emphasises its relations.
    let marker = frame(context);
    buttonsIn(panels.replay)[0].dispatch("click", {});
    assert.equal(context.arcs.length - marker.arcs, drawnNodes + path_.orderedNodeIds.length, "the replay did not ring the path's own nodes");
    const replayedStrokes = relationStrokes(context).slice(marker.strokes);
    assert.equal(replayedStrokes.length, drawnEdges + path_.orderedNodeIds.length);
    assert.equal(
      replayedStrokes.filter((stroke) => stroke.strokeStyle === RELATION_EMPHASIS_HUE).length,
      path_.relations.length,
      "the replay did not emphasise every relation the path walks",
    );
    const status = sentenceOf(panels.replay);
    assert.ok(status.startsWith(`replaying ${path_.provenance} — ${path_.title}`), `the panel does not name the path it replayed: ${status}`);
    assert.ok(status.includes(String(path_.orderedNodeIds.length)), "the panel does not say how many nodes the replay singled out");
    assert.equal(explorer.state.lastReplay.pathId, path_.id, "the path the panel's control replayed is not the path the panel names");

    // Stopping: the emphasis goes out of the frame, and the frame is the one the replay started from.
    const stopButton = buttonsIn(panels.replay).at(-1);
    marker = frame(context);
    stopButton.dispatch("click", {});
    assert.equal(context.arcs.length - marker.arcs, drawnNodes, "stopping the replay left a node ringed");
    assert.equal(relationStrokes(context).length - marker.strokes, drawnEdges, "stopping the replay left a relation emphasised");
    assert.deepEqual(resultOf(panels.replay), { stopped: true, pathId: path_.id });
    assert.equal(sentenceOf(panels.replay), NO_REPLAY_SENTENCE);

    // A stop with nothing being replayed is not an error and invents no path: it says so and names none.
    stopButton.dispatch("click", {});
    assert.deepEqual(resultOf(panels.replay), { stopped: false, pathId: null });
    assert.equal(sentenceOf(panels.replay), NO_REPLAY_SENTENCE);
  } finally {
    explorer.unmount();
  }
});

test("a path is still replayable after it was stopped: stopping clears the replay, never the path", async () => {
  const { scene, explorer, context, panels } = await mountedGolden();
  try {
    const path_ = scene.paths[0];
    const button = buttonsIn(panels.replay)[0];
    button.dispatch("click", {});
    buttonsIn(panels.replay).at(-1).dispatch("click", {});
    const marker = context.arcs.length;
    button.dispatch("click", {});
    assert.equal(context.arcs.length - marker, scene.nodes.length + path_.orderedNodeIds.length, "the stopped path could not be replayed again");
    assert.ok(sentenceOf(panels.replay).startsWith("replaying "));
  } finally {
    explorer.unmount();
  }
});

test("every path the document records is replayable from its own control, and the control names it", async () => {
  const { scene, explorer, context, panels } = await mountedGolden();
  try {
    const buttons = buttonsIn(panels.replay).slice(0, scene.paths.length);
    for (const [index, path_] of scene.paths.entries()) {
      const marker = context.arcs.length;
      buttons[index].dispatch("click", {});
      assert.equal(
        context.arcs.length - marker,
        scene.nodes.length + path_.orderedNodeIds.length,
        `the control for path ${path_.id} replayed no path`,
      );
      assert.equal(resultOf(panels.replay).pathId, path_.id);
    }
  } finally {
    explorer.unmount();
  }
});

// ---------------------------------------------------------------------------------------------
// Expand and collapse
// ---------------------------------------------------------------------------------------------

test("the expansion controls open one recorded layer of the selected node's neighbourhood at a time, and close them again", async () => {
  const { scene, explorer, context, panels } = await mountedGolden();
  try {
    const layers = scene.clusters.expansions.get(SEED_ID) ?? [];
    assert.ok(layers.length >= 2, "the seed of this suite no longer carries the two layers the steps below count");
    const drawnNodes = scene.nodes.length;

    // Nothing is selected yet, so the panel says what it needs, and both controls are named for the node
    // they would act on rather than for a node this module picked.
    assert.equal(sentenceOf(panels.expansion), NO_SELECTED_NODE_SENTENCE);
    const [expandButton, collapseButton] = buttonsIn(panels.expansion);
    assert.notEqual(expandButton.textContent, collapseButton.textContent, "the two expansion controls carry the same label");

    // What a draw paints is one disc per node plus one ring per node the emphasis singles out -- and the
    // selected node is one of those whether or not the layer it opens happens to contain it, so the ring
    // count is the union rather than the sum.
    const ringsFor = (layerNodeIds) => new Set([SEED_ID, ...layerNodeIds]).size;
    const selectedFrame = context.arcs.length;
    explorer.select(SEED_ID);
    const selectedFrameArcs = context.arcs.length - selectedFrame;
    assert.equal(selectedFrameArcs, drawnNodes + 1, "the selected node's own ring is the frame the expansion steps start from");
    assert.equal(expandButton.textContent, `expand ${SEED_ID}`);
    assert.equal(collapseButton.textContent, `collapse ${SEED_ID}`);
    assert.equal(sentenceOf(panels.expansion), `${SEED_ID}: 0 of ${layers.length} recorded layers open`);

    // One press, one layer: that layer's own nodes are ringed and the panel says how far in it is.
    let marker = context.arcs.length;
    expandButton.dispatch("click", {});
    assert.equal(context.arcs.length - marker, drawnNodes + ringsFor(layers[0].nodeIds), "the first press did not ring the first layer's nodes");
    const first = resultOf(panels.expansion);
    assert.equal(first.layer, layers[0].layer);
    assert.deepEqual(first.nodeIds, [...layers[0].nodeIds]);
    assert.equal(sentenceOf(panels.expansion), `${SEED_ID}: 1 of ${layers.length} recorded layers open`);

    // A second press opens the next recorded layer, and the panel's step goes with it: the layer the
    // drawing emphasises is the layer the step just opened, never a merge of everything opened so far.
    marker = context.arcs.length;
    expandButton.dispatch("click", {});
    assert.equal(context.arcs.length - marker, drawnNodes + ringsFor(layers[1].nodeIds), "the second press did not ring the second layer's nodes");
    assert.equal(sentenceOf(panels.expansion), `${SEED_ID}: 2 of ${layers.length} recorded layers open`);
    const lastOpenedDraw = radiiSince(context, marker);

    // Past the last recorded layer there is nothing to open, no neighbour is invented to fill it, and what
    // the reader already opened is not taken away either: the press redraws the frame it was already
    // looking at, and says in the panel that the steps are exhausted.
    marker = context.arcs.length;
    expandButton.dispatch("click", {});
    assert.deepEqual(radiiSince(context, marker), lastOpenedDraw, "a press past the last recorded layer changed the frame");
    assert.deepEqual(resultOf(panels.expansion).nodeIds, [], "a neighbour was invented past the last recorded layer");
    assert.equal(resultOf(panels.expansion).exhausted, true);

    // Collapsing closes every layer this session opened, and the frame is the one the first press started
    // from: a collapse is visible in the drawing, not only in the panel.
    marker = context.arcs.length;
    collapseButton.dispatch("click", {});
    assert.equal(context.arcs.length - marker, selectedFrameArcs, "collapsing did not draw the frame the expansion started from");
    assert.deepEqual(resultOf(panels.expansion), { found: true, id: SEED_ID, layersClosed: layers.length });
    assert.equal(sentenceOf(panels.expansion), `${SEED_ID}: 0 of ${layers.length} recorded layers open`);

    // Collapsing what is not open is not an error: nothing was open, nothing is closed, and it says so.
    collapseButton.dispatch("click", {});
    assert.deepEqual(resultOf(panels.expansion), { found: true, id: SEED_ID, layersClosed: 0 });
    assert.equal(sentenceOf(panels.expansion), `${SEED_ID}: 0 of ${layers.length} recorded layers open`);
  } finally {
    explorer.unmount();
  }
});

test("the expand control on a node this document records no neighbourhood for states the dataset limit, in the notice and in the panel", async () => {
  const { scene, explorer, panels } = await mountedGolden();
  try {
    // A real node of this document's own scene that the document records no precomputed neighbourhood for.
    // The control offers only ids the document carries, so this is the one way its own expand button can
    // reach the limit -- and it is a limit, stated in the same notice the controller's refusals use.
    const bareId = scene.nodes.map((node) => node.id).find((id) => (scene.clusters.expansions.get(id) ?? []).length === 0);
    assert.ok(bareId, "every node of the golden document carries a recorded neighbourhood, so this limit is unreachable from the page");

    explorer.select(bareId);
    const [expandButton] = buttonsIn(panels.expansion);
    assert.ok(sentenceOf(panels.expansion).includes("records no neighbourhood"));

    expandButton.dispatch("click", {});
    assert.equal(panels.notice.textContent, `${NO_RECORDED_NEIGHBOURHOOD_NOTICE} ${bareId}`);
    assert.ok(panels.notice.textContent.includes(bareId), "the notice does not name the node it was asked about");
    const result = resultOf(panels.expansion);
    assert.equal(result.found, true);
    assert.equal(result.layer, null);
    assert.deepEqual(result.nodeIds, [], "a neighbourhood was invented for a node that has none");
  } finally {
    explorer.unmount();
  }
});

test("with nothing selected the expansion controls say what they need and ask the controller nothing", async () => {
  const { explorer, panels } = await mountedGolden();
  try {
    const [expandButton, collapseButton] = buttonsIn(panels.expansion);
    expandButton.dispatch("click", {});
    assert.equal(sentenceOf(panels.expansion), NO_SELECTED_NODE_SENTENCE);
    collapseButton.dispatch("click", {});
    assert.equal(sentenceOf(panels.expansion), NO_SELECTED_NODE_SENTENCE);
    // Neither a notice nor a result was written: no id was invented for the pressed control to act on.
    assert.equal(panels.notice.textContent, "");
    assert.equal(findIn(panels.expansion, "graph-explorer-control-result").textContent, "");
  } finally {
    explorer.unmount();
  }
});

test("a selected relation is not a seed: the expansion panel says a node is what it needs, and asks about no id", async () => {
  const document_ = await loadGoldenDocument();
  const relationId = document_.semantic.relations[0].id;
  const { explorer, panels } = mounted(document_);
  try {
    explorer.selectRelation(relationId);
    assert.equal(sentenceOf(panels.expansion), NO_SELECTED_NODE_SENTENCE);
    buttonsIn(panels.expansion)[0].dispatch("click", {});
    assert.equal(sentenceOf(panels.expansion), NO_SELECTED_NODE_SENTENCE);
    assert.equal(panels.notice.textContent, "", "the expansion control asked the controller about a relation id");
  } finally {
    explorer.unmount();
  }
});

// ---------------------------------------------------------------------------------------------
// Keyboard
// ---------------------------------------------------------------------------------------------

test("every control is a real button in document order, and a key aimed at one is the control's alone", async () => {
  const { scene, explorer, context, panels, root } = await mountedGolden();
  try {
    const controls = [...buttonsIn(panels.lens), ...buttonsIn(panels.replay), ...buttonsIn(panels.expansion)];
    assert.ok(controls.length > 3, "the panels carry no controls to reach by keyboard");
    for (const control of controls) {
      assert.equal(control.tagName, "button", "a control is not a native button, so Tab and Enter do not reach it");
      assert.equal(control.getAttribute("type"), "button");
      assert.ok(control.textContent.trim().length > 0, "a control carries no visible label");
      assert.equal(control.getAttribute("tabindex"), null, "a control sets a tabindex of its own, so it is not in document order");
    }
    // Document order is the order the panels put them in, which is the order Tab reaches them in.
    assert.deepEqual(walk(root).filter((element) => element.tagName === "button"), controls);

    // An Enter or a Space a control has focus for is the control's: the frame's own Enter-to-expand, which
    // would otherwise run off the same bubbled event, must not fire a second thing on the same keystroke.
    explorer.select(SEED_ID);
    const marker = frame(context);
    for (const key of ["Enter", " "]) {
      root.dispatch("keydown", { key, target: buttonsIn(panels.lens)[0] });
    }
    assert.deepEqual(frame(context), marker, "a key aimed at a control also ran the frame's own handler");

    // The frame's keys are the frame's when the event came from the frame: the arrow walk still works, and
    // it walks from the node that is selected to the next one in the frame's own sorted order.
    const sorted = [...scene.nodes.map((node) => node.id)].sort();
    const next = sorted[(sorted.indexOf(SEED_ID) + 1) % sorted.length];
    root.dispatch("keydown", { key: "ArrowRight", target: root });
    assert.ok(
      findByClass(root, "graph-explorer-provenance-drawer").textContent.includes(next),
      `the frame's arrow walk stopped working: ${next} was not selected`,
    );

    // And the frame's Enter still expands the selected node.
    const beforeEnter = frame(context);
    root.dispatch("keydown", { key: "Enter", target: root });
    assert.ok(context.arcs.length > beforeEnter.arcs, "the frame's own Enter no longer expands the selected node");
  } finally {
    explorer.unmount();
  }
});

// A control's keyboard activation is checked where it can actually fail, in `keyboard-controls.test.mjs`:
// the browser's own Enter and Space, at a focused control, against a host wired for the pointer alone. The
// check that stood here dispatched `click` twice with payloads no handler reads, and would have passed just
// as well against the pointer-only regression it was meant to exclude.

test("the controls are still wired after a re-measure, and unmount takes the whole panel away with the scaffold", async () => {
  const viewBox = { width: 620, height: 420 };
  const document_ = await loadGoldenDocument();
  const { container, document: fakeDocument } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? viewBox : null,
  });
  container.clientWidth = 1264;
  const explorer = mount(container, { document: document_, reducedMotion: true });
  const panels = panelsOf(container);
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  try {
    const context = canvas2D.getContext("2d");
    const marker = context.arcs.length;
    fakeDocument.defaultView.dispatch("resize", {});
    buttonsIn(panels.lens)[0].dispatch("click", {});
    assert.ok(context.arcs.length > marker, "the control was wired to nothing after a re-measure");
    assert.equal(buttonsIn(panels.lens).length, createExplorerController(document_).scene.lensStates.length);
  } finally {
    explorer.unmount();
  }
  assert.equal(container.children.length, 0, "unmount left a panel behind");
  assert.equal(findByClass(container, "graph-explorer-lens-controls"), null);
});

// ---------------------------------------------------------------------------------------------
// The shipped page
// ---------------------------------------------------------------------------------------------

test("the built page keeps the handle mount returns instead of discarding it", async () => {
  const { distRoot, scratchRoot } = await buildIntoScratch({ record: false });
  try {
    const indexHtml = await readFile(path.join(distRoot, "index.html"), "utf8");
    assert.ok(
      indexHtml.includes("explorer = mount(container, { document: await dataSource.load() });"),
      "the page discards the handle mount returns",
    );
    assert.ok(/let explorer = null;/.test(indexHtml), "the handle is not declared before the handler that assigns it");
    assert.ok(indexHtml.includes("if (explorer) {"), "the page keeps no handle to undo a half-finished start-up with");
    assert.ok(indexHtml.includes("explorer.unmount();"), "the page never unmounts the explorer it kept");
  } finally {
    await rm(scratchRoot, { recursive: true, force: true });
  }
});
