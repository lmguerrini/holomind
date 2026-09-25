import { test } from "node:test";
import assert from "node:assert/strict";

import { mount, reconcileLabelTexts, VIEWPORT_PADDING_CSS_PX } from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { render as referenceRaster } from "graph-explorer/src/raster.mjs";
import { createRenderer2D } from "graph-explorer/src/renderer2d.mjs";
import { createRenderer3D } from "graph-explorer/src/renderer3d.mjs";
import { pickNode } from "graph-explorer/src/hit-testing.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import {
  CLUSTER_OUTLINE_HUE,
  EMPTY_EMPHASIS,
  LABEL_FONT_STACK,
  LABEL_LEADER_HUE,
  RELATION_EMPHASIS_HUE,
  RELATION_EMPHASIS_WIDTH_PX,
  emphasisFromState,
  hueForRelationFamily,
  labelTextFor,
  markForNode,
  nodeIsEmphasised,
} from "graph-explorer/src/marks.mjs";
import { nodeSourceReferences } from "graph-explorer/src/provenance.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const VIEW_2D = Object.freeze({ mode: "2d" });
const SEED_ID = "hm.primitive.yijing.trigrams.qian";

function projected(scene, view) {
  return projectSceneToScreen(scene, view);
}

/** The box a node's own mark can touch: its disc plus, when it carries one, the ring drawn outside it. */
function nodeBox(scene, screenPositions, nodeId, emphasis, activeLensId) {
  const node = scene.nodes.find((candidate) => candidate.id === nodeId);
  const position = screenPositions.get(nodeId);
  const mark = markForNode(node, {
    activeLensId,
    selected: emphasis.selectedId === nodeId,
    emphasised: nodeIsEmphasised(emphasis, nodeId),
  });
  const outer = mark.radius + (mark.ring ? mark.ring.width : 0);
  const half = Math.ceil(outer) + 1;
  return { minX: position[0] - half, maxX: position[0] + half, minY: position[1] - half, maxY: position[1] + half };
}

/** The box a relation's own stroke can touch: its two endpoints, plus the width the stroke is drawn at. */
function relationBox(scene, screenPositions, relationId) {
  const relation = scene.edges.find((candidate) => candidate.id === relationId);
  const from = screenPositions.get(relation.source);
  const to = screenPositions.get(relation.target);
  const margin = RELATION_EMPHASIS_WIDTH_PX + 1;
  return {
    minX: Math.min(from[0], to[0]) - margin,
    maxX: Math.max(from[0], to[0]) + margin,
    minY: Math.min(from[1], to[1]) - margin,
    maxY: Math.max(from[1], to[1]) + margin,
  };
}

function changedPixels(before, after) {
  const changed = [];
  const { width, height } = before.viewport;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const offset = (y * width + x) * 4;
      if (
        before.pixels[offset] !== after.pixels[offset] ||
        before.pixels[offset + 1] !== after.pixels[offset + 1] ||
        before.pixels[offset + 2] !== after.pixels[offset + 2]
      ) {
        changed.push([x, y]);
      }
    }
  }
  return changed;
}

function inside(box, [x, y]) {
  return x >= box.minX && x <= box.maxX && y >= box.minY && y <= box.maxY;
}

/** Every pixel an emphasis changed lies inside the emphasised marks' own boxes, and at least one changed
 *  pixel lies inside an emphasised node's box -- the frame really drew the feedback, and drew it nowhere
 *  else. */
function assertFeedbackIsConfined(before, after, allowedBoxes, emphasisedNodeBoxes) {
  const changed = changedPixels(before, after);
  assert.ok(changed.length > 0, "the emphasis changed no pixel at all: the frame carries no feedback");
  const escaped = changed.filter((pixel) => !allowedBoxes.some((box) => inside(box, pixel)));
  assert.equal(
    escaped.length,
    0,
    `${escaped.length} changed pixel(s) fell outside the emphasised marks, e.g. ${JSON.stringify(escaped.slice(0, 5))}`,
  );
  const insideMarks = changed.filter((pixel) => emphasisedNodeBoxes.some((box) => inside(box, pixel)));
  assert.ok(insideMarks.length > 0, "no emphasised node's own mark changed a pixel");
  return changed.length;
}

/** What one draw of the frame left on the context, counted by channel: the marks, and the relation
 *  strokes -- the annotation the same pass paints is counted by its own checks and never mixed in here. */
function snapshot(context) {
  return { arcs: context.arcs.length, strokes: relationStrokes(context).length };
}

/** The two hues the 2D pass paints annotation in rather than relations: a cluster's enclosure and a
 *  label's leader. Both are drawn by the same context, so a check about *relation* strokes has to leave
 *  them out -- and the precondition below says the exclusion is unambiguous rather than assuming it: no
 *  relation of the golden document is drawn in either hue. */
const ANNOTATION_HUES = new Set([CLUSTER_OUTLINE_HUE, LABEL_LEADER_HUE]);

function assertAnnotationHuesAreUnambiguous(scene) {
  for (const edge of scene.edges) {
    assert.ok(
      !ANNOTATION_HUES.has(hueForRelationFamily(edge.family)),
      `relation ${edge.id} is drawn in a hue the annotation channels use, so a count of relation strokes could not tell them apart`,
    );
  }
}

/** Every stroke this frame drew for a relation: what is left once the clusters' enclosures and the labels'
 *  leaders are taken out. */
function relationStrokes(context) {
  return context.strokes.filter((stroke) => !ANNOTATION_HUES.has(stroke.strokeStyle));
}

/** Every element in the subtree under `element`, `element` itself included. */
function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function partsOf(container) {
  const root = container.children[0];
  // The 2D canvas lives inside its own frame on a host with layout and directly under the root on one
  // without, and the panels inside the deck, so both are found by class wherever the scaffold put them.
  return {
    root,
    canvas2D: walk(root).find((element) => element.className === "graph-explorer-view-2d"),
    drawer: walk(root).find((element) => element.className === "graph-explorer-provenance-drawer"),
    frame: root.children.find((child) => child.className === "graph-explorer-view-3d-frame"),
  };
}

test("selecting a node changes the reference rasteriser's pixels only inside the selected node's own mark", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const controller = createExplorerController(snapshotDocument);
  const scene = controller.scene;
  const { screenPositions } = projected(scene, VIEW_2D);
  const before = referenceRaster(scene, VIEW_2D, { emphasis: EMPTY_EMPHASIS });
  controller.select(SEED_ID);
  const emphasis = emphasisFromState(controller.state);
  const after = referenceRaster(scene, VIEW_2D, { emphasis });
  assertFeedbackIsConfined(
    before,
    after,
    [nodeBox(scene, screenPositions, SEED_ID, emphasis)],
    [nodeBox(scene, screenPositions, SEED_ID, emphasis)],
  );
});

test("replaying a path changes the reference rasteriser's pixels only inside the path's own nodes and relations", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const controller = createExplorerController(snapshotDocument);
  const scene = controller.scene;
  const { screenPositions } = projected(scene, VIEW_2D);
  const path = snapshotDocument.paths[0];
  assert.ok(path.relations.length > 0, "the golden path carries no relation to emphasise");
  const before = referenceRaster(scene, VIEW_2D, { emphasis: EMPTY_EMPHASIS });
  controller.replay(path.id, { reducedMotion: true });
  const emphasis = emphasisFromState(controller.state);
  assert.deepEqual(emphasis.pathNodeIds, [...path.ordered_node_ids]);
  assert.deepEqual(emphasis.pathRelationIds, [...path.relations]);
  const after = referenceRaster(scene, VIEW_2D, { emphasis });
  const nodeBoxes = emphasis.pathNodeIds.map((id) => nodeBox(scene, screenPositions, id, emphasis));
  const relationBoxes = emphasis.pathRelationIds.map((id) => relationBox(scene, screenPositions, id));
  assertFeedbackIsConfined(before, after, [...nodeBoxes, ...relationBoxes], nodeBoxes);
});

test("expanding a neighbourhood changes the reference rasteriser's pixels only inside the layer's own nodes", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const controller = createExplorerController(snapshotDocument);
  const scene = controller.scene;
  const { screenPositions } = projected(scene, VIEW_2D);
  const before = referenceRaster(scene, VIEW_2D, { emphasis: EMPTY_EMPHASIS });
  const layer = controller.expand(SEED_ID);
  assert.equal(layer.found, true);
  assert.ok(layer.nodeIds.length > 0, "the golden seed's first layer opened no node");
  const emphasis = emphasisFromState(controller.state);
  const after = referenceRaster(scene, VIEW_2D, { emphasis });
  const nodeBoxes = layer.nodeIds.map((id) => nodeBox(scene, screenPositions, id, emphasis));
  assertFeedbackIsConfined(before, after, nodeBoxes, nodeBoxes);
});

test("an unemphasised frame is byte-identical to the frame an empty emphasis draws", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const scene = createExplorerController(snapshotDocument).scene;
  const withDefault = referenceRaster(scene, VIEW_2D);
  const withEmpty = referenceRaster(scene, VIEW_2D, { emphasis: EMPTY_EMPHASIS });
  assert.deepEqual([...withDefault.pixels], [...withEmpty.pixels]);
});

/** A fresh mount over the golden document, with the counts one draw of the untouched scene produces. Every
 *  count is of the relation channel: the annotation the same pass paints -- a cluster's enclosure, a
 *  label's leader -- is drawn by the same context and is left out by `relationStrokes`, which the
 *  precondition in `assertAnnotationHuesAreUnambiguous` makes unambiguous for this document. */
async function freshMount() {
  const snapshotDocument = await loadGoldenDocument();
  const scene = createExplorerController(snapshotDocument).scene;
  const { screenPositions } = projected(scene, VIEW_2D);
  assertAnnotationHuesAreUnambiguous(scene);
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: snapshotDocument, reducedMotion: true });
  const { canvas2D } = partsOf(container);
  const context = canvas2D.getContext("2d");
  return {
    snapshotDocument,
    scene,
    explorer,
    context,
    before: snapshot(context),
    drawnNodes: scene.nodes.filter((node) => screenPositions.has(node.id)).length,
    drawnEdges: scene.edges.filter((edge) => screenPositions.has(edge.source) && screenPositions.has(edge.target)).length,
  };
}

test("mount's first draw paints every node once, every relation once, and every cluster as one enclosure", async () => {
  const { scene, context, drawnNodes, drawnEdges } = await freshMount();
  assert.equal(context.arcs.length, drawnNodes);
  assert.equal(relationStrokes(context).length, drawnEdges, "a relation was drawn a different number of times from the edges the scene carries");
  assert.ok(relationStrokes(context).every((stroke) => stroke.lineWidth === 1), "an untouched frame draws no emphasised stroke");
  // The clusters the document records are drawn, one outline each, around their members -- and nothing else
  // in the frame is stroked in the enclosure's own hue.
  assert.equal(
    context.strokes.filter((stroke) => stroke.strokeStyle === CLUSTER_OUTLINE_HUE).length,
    scene.clusters.all.length,
    "the frame drew a different number of cluster enclosures from the clusters the scene carries",
  );
});

test("select redraws the frame with exactly the selected node ringed", async () => {
  const { explorer, context, before, drawnNodes, drawnEdges } = await freshMount();
  explorer.select(SEED_ID);
  assert.equal(context.arcs.length - before.arcs, drawnNodes + 1, "select redrew the frame with one ring");
  assert.equal(relationStrokes(context).length - before.strokes, drawnEdges + 1);
});

test("selectRelation redraws the frame with the emphasised stroke and no ring", async () => {
  const { snapshotDocument, explorer, context, before, drawnNodes, drawnEdges } = await freshMount();
  const relationId = snapshotDocument.semantic.relations.find((relation) => relation.family !== "encodes").id;
  explorer.selectRelation(relationId);
  assert.equal(context.arcs.length - before.arcs, drawnNodes, "a selected relation rings no node");
  assert.equal(relationStrokes(context).length - before.strokes, drawnEdges, "selectRelation redrew the frame");
  const strokes = relationStrokes(context).slice(before.strokes);
  assert.equal(
    strokes.filter((stroke) => stroke.lineWidth === RELATION_EMPHASIS_WIDTH_PX && stroke.strokeStyle === RELATION_EMPHASIS_HUE).length,
    1,
    "the selected relation is the one drawn with the emphasised stroke",
  );
});

test("expand redraws the frame with the step's own layer ringed", async () => {
  const { explorer, context, before, drawnEdges } = await freshMount();
  const layer = explorer.expand(SEED_ID);
  assert.equal(layer.layer, 1);
  assert.equal(
    relationStrokes(context).length - before.strokes,
    drawnEdges + layer.nodeIds.length,
    "expand redrew the frame with the step's own layer ringed",
  );
});

test("replay redraws the frame with the path's nodes ringed and its relations emphasised", async () => {
  const { snapshotDocument, explorer, context, before, drawnEdges } = await freshMount();
  const path = snapshotDocument.paths[0];
  explorer.replay(path.id);
  assert.equal(
    relationStrokes(context).length - before.strokes,
    drawnEdges + path.ordered_node_ids.length,
    "replay redrew the frame with the path ringed",
  );
  const pathStrokes = relationStrokes(context).slice(before.strokes).filter((stroke) => stroke.strokeStyle === RELATION_EMPHASIS_HUE);
  assert.equal(pathStrokes.length, path.relations.length, "every relation on the replayed path drew the emphasised stroke");
  assert.ok(pathStrokes.every((stroke) => stroke.lineWidth === RELATION_EMPHASIS_WIDTH_PX));
});

test("a synthetic pointerdown at a node's projected position selects it; a pointerdown on empty space selects nothing", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const scene = createExplorerController(snapshotDocument).scene;
  const { screenPositions } = projected(scene, VIEW_2D);
  const radiusById = new Map(scene.nodes.map((node) => [node.id, markForNode(node).radius]));

  const { container } = createFakeContainer();
  mount(container, { document: snapshotDocument, reducedMotion: true });
  const { canvas2D, drawer } = partsOf(container);
  const context = canvas2D.getContext("2d");
  const drawnNodes = screenPositions.size;

  // A node whose own centre resolves to itself under the shared hit-testing rule.
  const target = scene.nodes.map((node) => node.id).find((id) => {
    const [x, y] = screenPositions.get(id);
    return pickNode(scene.nodes.map((candidate) => candidate.id), screenPositions, radiusById, x, y) === id;
  });
  assert.ok(target, "no node's own centre resolved to itself: the golden frame cannot be tested for a hit");

  const [tx, ty] = screenPositions.get(target);
  const beforeHit = snapshot(context);
  canvas2D.dispatch("pointerdown", { clientX: tx, clientY: ty });
  assert.equal(relationStrokes(context).length - beforeHit.strokes, scene.edges.length + 1, "the hit redrew the frame with a ring");
  assert.ok(drawer.textContent.includes(target), "the pointer hit did not select the node it landed on");

  // A point no drawn disc contains.
  let empty = null;
  for (let y = 1; y < 480 && empty === null; y += 3) {
    for (let x = 1; x < 640; x += 3) {
      if (pickNode(scene.nodes.map((node) => node.id), screenPositions, radiusById, x, y) === null) {
        empty = [x, y];
        break;
      }
    }
  }
  assert.ok(empty, "every sampled point of the golden frame hit a node");

  const { container: missContainer } = createFakeContainer();
  mount(missContainer, { document: snapshotDocument, reducedMotion: true });
  const miss = partsOf(missContainer);
  const missBefore = snapshot(miss.canvas2D.getContext("2d"));
  miss.canvas2D.dispatch("pointerdown", { clientX: empty[0], clientY: empty[1] });
  const missAfter = snapshot(miss.canvas2D.getContext("2d"));
  assert.deepEqual(missAfter, missBefore, "a miss redrew the frame");
  assert.equal(miss.drawer.textContent, "", "a miss selected something");
  assert.equal(miss.canvas2D.getContext("2d").arcs.length, drawnNodes);
});

test("the drawer carries the source fields the result carries, as text, and invents nothing", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: snapshotDocument, reducedMotion: true });
  const { drawer } = partsOf(container);
  const sources = nodeSourceReferences(snapshotDocument, SEED_ID);
  assert.ok(sources.length > 0, "the golden node carries no citation to render");
  explorer.select(SEED_ID);

  // The drawer's two children are its own scroll container and the marker that says it continues: the
  // definition list is inside the container, so the panel's own cap and the panel's own marker are the two
  // things a reader scrolling it uses, and neither of them is the list.
  assert.equal(drawer.children.length, 2);
  const scroller = drawer.children[0];
  assert.equal(scroller.className, "graph-explorer-provenance-drawer-scroll");
  assert.equal(drawer.children[1].className, "graph-explorer-scroll-marker");
  assert.equal(scroller.children.length, 1);
  const list = scroller.children[0];
  assert.equal(list.tagName, "dl", "the drawer is a definition list, not a string of markup");
  assert.ok(list.children.length >= sources.length * 6);
  for (const child of list.children) assert.ok(child.tagName === "dt" || child.tagName === "dd");

  const text = drawer.textContent;
  for (const source of sources) {
    assert.ok(text.includes(source.work), "the drawer lost the source's work");
    assert.ok(text.includes(source.edition), "the drawer lost the source's edition");
    assert.ok(text.includes(source.manifestation_id), "the drawer lost the source's manifestation");
    assert.ok(text.includes(source.locator.content_digest), "the drawer lost the locator's digest");
    assert.ok(text.includes(String(source.locator.start_byte)), "the drawer lost the locator's start byte");
    assert.ok(text.includes(String(source.locator.end_byte)), "the drawer lost the locator's end byte");
  }
  const quoted = list.children.find((child) => child.className === "graph-explorer-provenance-quoted");
  assert.ok(quoted, "the quoted span carries no wrapper of its own");
  assert.equal(quoted.textContent, sources[0].locator.quoted_span);
  assert.ok(!text.includes("<"), "the drawer put markup in the text instead of building elements");
  assert.ok(!text.includes("human_anchor"), "the drawer named a field the result does not carry");
  assert.ok(!text.includes("rights_class") && !text.includes("public_export_allowed"), "the drawer named a field outside the result");
});

test("a host whose stylesheet boxes the views gets the label layer sized to the frame it lies over, carrying every label the 3D view drew", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const scene = createExplorerController(snapshotDocument).scene;
  // The boxes a real host's stylesheet gives the views inside an 800px-wide container: two columns, each
  // 380x280 -- never the container's full 800px, which spans both columns and would overflow either one.
  const viewBox = { width: 380, height: 280 };
  const { container } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? viewBox : null,
  });
  container.clientWidth = 800;
  mount(container, { document: snapshotDocument, reducedMotion: true });
  const { canvas2D, frame } = partsOf(container);
  assert.ok(frame, "a container with layout got no 3D frame");
  const [canvas3D, labelLayer] = frame.children;
  assert.equal(canvas3D.className, "graph-explorer-view-3d");
  assert.equal(labelLayer.className, "graph-explorer-label-layer");

  assert.equal(canvas2D.style.width, "380px");
  assert.equal(canvas2D.style.height, "280px");
  assert.equal(canvas3D.style.width, "380px");
  assert.equal(labelLayer.style.width, "380px");
  assert.equal(canvas2D.width, 380);
  assert.equal(labelLayer.width, 380);
  assert.equal(labelLayer.height, 280, "the label layer's backing store follows the frame's own box");

  // What the 3D pass placed, read back from the very renderer the mount built over this canvas and drove
  // with this view -- the layer's own runs, in the layer's own order, rather than a second placement
  // computed here that could differ from the one the pass actually made. The mount reconciles the two
  // views' printed names before either is painted (a name the two frames would print at different lengths
  // is printed, in both, at the shorter one), so the presentation to compare against is the 3D pass run
  // under that same reconciliation -- the mount's own exported rule, iterated to its fixed point, with the
  // presentation its last round printed on the 3D side.
  const view3D = { mode: "3d", projection: "perspective", viewport: { width: 380, height: 280 } };
  const view2D = { mode: "2d", viewport: { width: 380, height: 280, padding: VIEWPORT_PADDING_CSS_PX } };
  const scratchCanvas = canvas2D.ownerDocument.createElement("canvas");
  const presentation = reconcileLabelTexts(
    (textFor) => createRenderer2D(scratchCanvas).draw(scene, view2D, { textFor }).presentation,
    (textFor) => createRenderer3D(canvas3D).draw(scene, view3D, { textFor }).presentation,
  ).presentation3D;
  const drawnTexts = labelLayer.getContext("2d").textRuns.map((run) => run.text);
  assert.deepEqual(
    drawnTexts,
    [...presentation.labelRuns, ...presentation.clusterRuns].map((run) => run.text),
    "the label layer did not paint the runs the 3D pass placed",
  );

  // One label per node the 3D view placed a mark for, and none for a node it did not draw or that carries no
  // label of its own: the run's text is that node's own label, elided only where the frame made it, and
  // never an invented name.
  const placed = scene.nodes.filter((node) => labelTextFor(node).length > 0);
  const isElisionOf = (drawn, label) => drawn === label || (drawn.endsWith("…") && label.startsWith(drawn.slice(0, -1)));
  assert.equal(presentation.labelRuns.length, placed.length, "the 3D pass drew a different set of labels from the marks it placed");
  for (const node of placed) {
    const run = presentation.labelRuns.find((candidate) => candidate.nodeId === node.id);
    assert.ok(run, `${node.id}'s mark was drawn with no label over it`);
    assert.ok(isElisionOf(run.text, labelTextFor(node)), `${node.id}'s label is not its own text`);
  }
  // And the clusters the document records are enclosed and named on this layer, where the WebGL pass cannot
  // draw them: one named enclosure per cluster whose members the 3D projection placed.
  const clusterRuns = presentation.clusterRuns;
  assert.ok(clusterRuns.length > 0, "the 3D label layer drew no cluster enclosure at all");
  assert.ok(clusterRuns.length <= scene.clusters.all.length);
  for (const run of clusterRuns) {
    const cluster = scene.clusters.all.find((candidate) => candidate.id === run.clusterId);
    assert.ok(cluster, "an enclosure names a cluster the scene does not carry");
    assert.ok(isElisionOf(run.text, String(cluster.label ?? "")), `${run.clusterId}'s enclosure was named with a text that is not its own`);
  }
  const outlined = new Set(presentation.enclosures.map((enclosure) => enclosure.clusterId));
  for (const run of clusterRuns) assert.ok(outlined.has(run.clusterId), "a name was placed for a cluster nothing encloses");
});

test("a resize re-sizes both views from the boxes they themselves occupy and redraws; unmount removes every listener", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const view = { width: 600, height: 450 };
  const { container, document: fakeDocument } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? view : null,
  });
  container.clientWidth = 800;
  const explorer = mount(container, { document: snapshotDocument, reducedMotion: true });
  const { root, canvas2D, frame } = partsOf(container);
  const context = canvas2D.getContext("2d");
  const [canvas3D] = frame.children;
  assert.equal(canvas2D.style.height, "450px");

  const before = snapshot(context);
  view.width = 300;
  view.height = 225;
  fakeDocument.defaultView.dispatch("resize", {});
  assert.equal(canvas2D.style.width, "300px");
  assert.equal(canvas2D.style.height, "225px");
  assert.equal(canvas3D.style.width, "300px");
  assert.equal(frame.children[1].style.width, "300px");
  assert.equal(canvas2D.width, 300);
  assert.equal(context.arcs.length - before.arcs, 25, "the resize redrew the frame");
  assert.equal(fakeDocument.defaultView.listenerCount("resize"), 1);

  explorer.unmount();
  assert.equal(container.children.length, 0);
  assert.equal(fakeDocument.defaultView.listenerCount("resize"), 0, "unmount left a resize listener behind");
  assert.equal(root.listenerCount("keydown"), 0);
  assert.equal(canvas2D.listenerCount("pointerdown"), 0);
});

test("the backing store is the view's own CSS box scaled by the device pixel ratio", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const viewBox = { width: 320, height: 240 };
  const { container } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? viewBox : null,
  });
  container.clientWidth = 800;
  globalThis.devicePixelRatio = 2;
  try {
    mount(container, { document: snapshotDocument, reducedMotion: true });
    const { canvas2D, frame } = partsOf(container);
    assert.equal(canvas2D.style.width, "320px", "the CSS size stays the box the canvas itself occupies");
    assert.equal(canvas2D.width, 640, "the backing store is scaled by the device pixel ratio");
    assert.equal(canvas2D.height, 480);
    assert.equal(frame.children[1].width, 640, "the label layer matches the canvas it lies over");
    assert.equal(frame.children[1].style.width, "320px");
  } finally {
    delete globalThis.devicePixelRatio;
  }
});

test("on a 2x display every drawn constant keeps its CSS size: radii, strokes, labels and the viewport's own padding scale with the ratio", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const scene = createExplorerController(snapshotDocument).scene;
  const viewBox = { width: 320, height: 240 };
  const { container } = createFakeContainer({
    hostBox: (element) =>
      element.className === "graph-explorer-view-2d-frame" || element.className === "graph-explorer-view-3d-frame" ? viewBox : null,
  });
  container.clientWidth = 800;
  globalThis.devicePixelRatio = 2;
  try {
    mount(container, { document: snapshotDocument, reducedMotion: true });
    const { canvas2D, frame } = partsOf(container);
    const context = canvas2D.getContext("2d");
    const labelContext = frame.children[1].getContext("2d");

    // The backing store is the CSS box doubled, and the frame the CSS box keeps.
    assert.equal(canvas2D.width, 640);
    assert.equal(canvas2D.style.width, "320px");

    // Every mark the 2D pass drew: the disc radius is the mark table's own CSS radius doubled -- not the
    // table's value left in device pixels, which is what a 2x display would show at half its CSS size.
    const expectedRadii = scene.nodes.map((node) => markForNode(node).radius * 2);
    assert.deepEqual(context.arcs.map((arc) => arc.radius), expectedRadii, "a mark was not drawn at its CSS size on a 2x display");
    assert.ok(context.strokes.every((stroke) => stroke.lineWidth === 2), "a plain stroke was not drawn at its CSS width on a 2x display");

    // The labels: one placement pass over the doubled viewport with the viewport's own CSS padding kept (96
    // device pixels, not the 48 a doubled store would otherwise leave as half a CSS margin), so every
    // measurement the pass makes -- the plate, the gap, the elision threshold -- is in the device pixels the
    // backing store is drawn in, and a plate that fits here fits the pixels a reader sees. The check is on
    // the properties that must hold whatever the pass decided: one run per placed node, in the scene's own
    // order, every plate inside the doubled frame, the font at its CSS size.
    const expectedView = { mode: "2d", viewport: { width: 640, height: 480, padding: 96 } };
    const { screenPositions } = projectSceneToScreen(scene, expectedView);
    const placed = scene.nodes.filter((node) => screenPositions.has(node.id) && labelTextFor(node).length > 0);
    // The fake context records what was painted, not which run asked for it, so the matching is by text:
    // every drawn label is a node's own label, elided or whole, or one of the document's own cluster names.
    const drawnTexts = context.textRuns.map((run) => run.text);
    const isElisionOf = (drawn, label) => drawn === label || (drawn.endsWith("…") && label.startsWith(drawn.slice(0, -1)));
    assert.equal(
      drawnTexts.length,
      placed.length + scene.clusters.all.length,
      "the doubled frame did not draw one label per placed node plus one per enclosure",
    );
    for (const node of placed) {
      assert.ok(
        drawnTexts.some((drawn) => isElisionOf(drawn, labelTextFor(node))),
        `${node.id}'s label was not drawn at the doubled viewport`,
      );
    }
    for (const cluster of scene.clusters.all) {
      assert.ok(
        drawnTexts.some((drawn) => isElisionOf(drawn, cluster.label)),
        `the enclosure of ${cluster.id} was drawn without its own name`,
      );
    }
    assert.equal(context.font, `18px ${LABEL_FONT_STACK}`, "the label font did not keep its CSS size on a 2x display");
    assert.equal(labelContext.font, `18px ${LABEL_FONT_STACK}`, "the 3D label layer's font did not keep its CSS size on a 2x display");
    for (const run of context.textRuns) {
      assert.ok(run.x >= 0 && run.y >= 0 && run.x <= 640 && run.y <= 480, `a label was drawn outside the doubled frame at ${run.x},${run.y}`);
    }
  } finally {
    delete globalThis.devicePixelRatio;
  }
});

test("a container with no layout keeps the renderers' own 640x480 default and no label layer", async () => {
  const snapshotDocument = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: snapshotDocument, reducedMotion: true });
  const { root, canvas2D, frame } = partsOf(container);
  assert.equal(frame, undefined);
  assert.equal(canvas2D.width, 640);
  assert.equal(canvas2D.height, 480);
  assert.equal(canvas2D.style.width, "");
  // A host with no layout still gets the whole scaffold: no frame is built, so the two canvases stand in
  // the root's own grid with the one deck below them and the deck's own scroll marker after it, and the
  // deck's seven panels and sentences are the ones every document gets.
  assert.equal(root.children.length, 4);
  assert.equal(root.children[2].className, "graph-explorer-panels");
  assert.equal(root.children[3].className, "graph-explorer-scroll-marker");
  assert.equal(root.children[2].children.length, 7);
  explorer.unmount();
});
