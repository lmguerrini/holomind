import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { render as referenceRaster } from "graph-explorer/src/raster.mjs";
import { pickNode } from "graph-explorer/src/hit-testing.mjs";
import { projectSceneToScreen } from "graph-explorer/src/scene-projection.mjs";
import {
  EMPTY_EMPHASIS,
  LABEL_FONT_STACK,
  RELATION_EMPHASIS_HUE,
  RELATION_EMPHASIS_WIDTH_PX,
  emphasisFromState,
  labelAnchorFor,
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

function snapshot(context) {
  return { arcs: context.arcs.length, strokes: context.strokes.length };
}

/** Every element in the subtree under `element`, `element` itself included. */
function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function partsOf(container) {
  const root = container.children[0];
  // The 2D canvas lives inside its own frame on a host with layout and directly under the root on one
  // without, so it is found by class wherever the scaffold put it.
  return {
    root,
    canvas2D: walk(root).find((element) => element.className === "graph-explorer-view-2d"),
    drawer: root.children.find((child) => child.className === "graph-explorer-provenance-drawer"),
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

/** A fresh mount over the golden document, with the counts one draw of the untouched scene produces. */
async function freshMount() {
  const snapshotDocument = await loadGoldenDocument();
  const scene = createExplorerController(snapshotDocument).scene;
  const { screenPositions } = projected(scene, VIEW_2D);
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: snapshotDocument, reducedMotion: true });
  const { canvas2D } = partsOf(container);
  const context = canvas2D.getContext("2d");
  return {
    snapshotDocument,
    explorer,
    context,
    before: snapshot(context),
    drawnNodes: scene.nodes.filter((node) => screenPositions.has(node.id)).length,
    drawnEdges: scene.edges.filter((edge) => screenPositions.has(edge.source) && screenPositions.has(edge.target)).length,
  };
}

test("mount's first draw paints every node and every relation once, with nothing singled out", async () => {
  const { context, drawnNodes, drawnEdges } = await freshMount();
  assert.equal(context.arcs.length, drawnNodes);
  assert.equal(context.strokes.length, drawnEdges);
  assert.ok(context.strokes.every((stroke) => stroke.lineWidth === 1), "an untouched frame draws no emphasised stroke");
});

test("select redraws the frame with exactly the selected node ringed", async () => {
  const { explorer, context, before, drawnNodes, drawnEdges } = await freshMount();
  explorer.select(SEED_ID);
  assert.equal(context.arcs.length - before.arcs, drawnNodes + 1, "select redrew the frame with one ring");
  assert.equal(context.strokes.length - before.strokes, drawnEdges + 1);
});

test("selectRelation redraws the frame with the emphasised stroke and no ring", async () => {
  const { snapshotDocument, explorer, context, before, drawnNodes, drawnEdges } = await freshMount();
  const relationId = snapshotDocument.semantic.relations.find((relation) => relation.family !== "encodes").id;
  explorer.selectRelation(relationId);
  assert.equal(context.arcs.length - before.arcs, drawnNodes, "a selected relation rings no node");
  assert.equal(context.strokes.length - before.strokes, drawnEdges, "selectRelation redrew the frame");
  const relationStrokes = context.strokes.slice(before.strokes);
  assert.equal(
    relationStrokes.filter((stroke) => stroke.lineWidth === RELATION_EMPHASIS_WIDTH_PX && stroke.strokeStyle === RELATION_EMPHASIS_HUE).length,
    1,
    "the selected relation is the one drawn with the emphasised stroke",
  );
});

test("expand redraws the frame with the step's own layer ringed", async () => {
  const { explorer, context, before, drawnEdges } = await freshMount();
  const layer = explorer.expand(SEED_ID);
  assert.equal(layer.layer, 1);
  assert.equal(
    context.strokes.length - before.strokes,
    drawnEdges + layer.nodeIds.length,
    "expand redrew the frame with the step's own layer ringed",
  );
});

test("replay redraws the frame with the path's nodes ringed and its relations emphasised", async () => {
  const { snapshotDocument, explorer, context, before, drawnEdges } = await freshMount();
  const path = snapshotDocument.paths[0];
  explorer.replay(path.id);
  assert.equal(
    context.strokes.length - before.strokes,
    drawnEdges + path.ordered_node_ids.length,
    "replay redrew the frame with the path ringed",
  );
  const pathStrokes = context.strokes.slice(before.strokes).filter((stroke) => stroke.strokeStyle === RELATION_EMPHASIS_HUE);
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
  assert.equal(context.strokes.length - beforeHit.strokes, scene.edges.length + 1, "the hit redrew the frame with a ring");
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

  assert.equal(drawer.children.length, 1);
  const list = drawer.children[0];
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

  const view3D = { mode: "3d", projection: "perspective", viewport: { width: 380, height: 280 } };
  const { screenPositions } = projectSceneToScreen(scene, view3D);
  const expected = scene.nodes.filter((node) => screenPositions.has(node.id)).map((node) => labelTextFor(node));
  const runs = labelLayer.getContext("2d").textRuns;
  assert.deepEqual(
    runs.map((run) => run.text),
    expected,
    "the label layer drew a different set of labels from the marks the 3D view drew",
  );
  assert.equal(runs.length, scene.nodes.length, "one label per node the scene carries, and none derived");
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

    // The labels: the anchor and the font both scale, against the projection at the doubled viewport with
    // the viewport's own CSS padding kept (96 device pixels, not the 48 a doubled store would otherwise
    // leave as half a CSS margin) -- the same expected positions the shared projection itself computes.
    const expectedView = { mode: "2d", viewport: { width: 640, height: 480, padding: 96 } };
    const { screenPositions } = projectSceneToScreen(scene, expectedView);
    const expectedRuns = [];
    for (const node of scene.nodes) {
      if (!screenPositions.has(node.id) || labelTextFor(node).length === 0) continue;
      const mark = markForNode(node);
      const [x, y] = labelAnchorFor(mark, screenPositions.get(node.id), 2);
      expectedRuns.push({ text: labelTextFor(node), x, y });
    }
    assert.deepEqual(context.textRuns.map((run) => ({ text: run.text, x: run.x, y: run.y })), expectedRuns, "a label anchor did not keep its CSS offsets on a 2x display");
    assert.equal(context.font, `18px ${LABEL_FONT_STACK}`, "the label font did not keep its CSS size on a 2x display");
    assert.equal(labelContext.font, `18px ${LABEL_FONT_STACK}`, "the 3D label layer's font did not keep its CSS size on a 2x display");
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
  assert.equal(root.children.length, 7);
  explorer.unmount();
});
