/** `mount(container, options)`: the one host-agnostic entry point that turns an already-loaded
 *  GraphSnapshotV1 document into a working explorer inside `container`. It never assumes `container`
 *  already has layout -- it only ever calls `container.ownerDocument.createElement` and
 *  `container.appendChild`, the same minimal contract a real `<div>` and a hand-built test double both
 *  satisfy. Every capability the representative dataset promises (a provenance drawer, lens comparison,
 *  path replay labelled CURATED/DERIVED, neighbourhood expansion from the file alone, the explicit
 *  dataset-limit notice, keyboard navigation, a reduced-motion path) is decided by the renderer-agnostic
 *  `explorer-state.mjs` controller this module wraps; `mount` itself only ever turns that controller's
 *  decisions into drawing calls and DOM content. */

import { createRenderer2D } from "./renderer2d.mjs";
import { createRenderer3D } from "./renderer3d.mjs";
import { createExplorerController } from "./explorer-state.mjs";

function createElement(doc, tag, { className } = {}) {
  const element = doc.createElement(tag);
  if (className) element.className = className;
  return element;
}

function prefersReducedMotion() {
  if (typeof globalThis.matchMedia !== "function") return false;
  try {
    return globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches === true;
  } catch {
    return false;
  }
}

/** Mounts a graph explorer for `options.document` (a validated GraphSnapshotV1 document -- typically the
 *  result of `StaticGraphDataSource#load()`) inside `container`. `options.reducedMotion` overrides the
 *  host's own `prefers-reduced-motion` media query when supplied; when neither is available, motion is
 *  assumed acceptable. */
export function mount(container, options = {}) {
  if (!container || typeof container.appendChild !== "function" || !container.ownerDocument) {
    throw new Error("mount requires a container exposing appendChild and ownerDocument");
  }
  const { document: snapshotDocument } = options;
  if (!snapshotDocument) throw new Error("mount requires options.document: an already-loaded GraphSnapshotV1 document");

  const doc = container.ownerDocument;
  const controller = createExplorerController(snapshotDocument);
  const { scene } = controller;
  const reducedMotion = options.reducedMotion ?? prefersReducedMotion();

  const root = createElement(doc, "div", { className: "graph-explorer" });
  const canvas2D = createElement(doc, "canvas", { className: "graph-explorer-view-2d" });
  const canvas3D = createElement(doc, "canvas", { className: "graph-explorer-view-3d" });
  const drawer = createElement(doc, "div", { className: "graph-explorer-provenance-drawer" });
  const notice = createElement(doc, "div", { className: "graph-explorer-dataset-limit-notice" });
  const lensControls = createElement(doc, "div", { className: "graph-explorer-lens-controls" });
  const pathControls = createElement(doc, "div", { className: "graph-explorer-path-controls" });
  const expansionControls = createElement(doc, "div", { className: "graph-explorer-expansion-controls" });

  root.appendChild(canvas2D);
  root.appendChild(canvas3D);
  root.appendChild(drawer);
  root.appendChild(notice);
  root.appendChild(lensControls);
  root.appendChild(pathControls);
  root.appendChild(expansionControls);
  container.appendChild(root);

  const renderer2D = createRenderer2D(canvas2D);
  const renderer3D = createRenderer3D(canvas3D);

  function drawScenes() {
    const activeLensId = controller.state.activeLensId ?? undefined;
    renderer2D.draw(scene, { mode: "2d" }, { activeLensId });
    renderer3D.draw(scene, { mode: "3d", projection: "perspective" }, { activeLensId });
  }

  function renderNotice() {
    notice.textContent = controller.state.datasetLimitNotice ?? "";
  }

  function renderDrawer(result) {
    drawer.textContent = result.found ? JSON.stringify({ selected: result.id, sources: result.sources }) : "";
  }

  drawScenes();
  renderNotice();

  function select(id) {
    const result = controller.select(id);
    renderNotice();
    renderDrawer(result);
    return result;
  }

  function selectRelation(id) {
    const result = controller.selectRelation(id);
    renderNotice();
    renderDrawer(result);
    return result;
  }

  function expand(seedId) {
    const result = controller.expand(seedId);
    renderNotice();
    if (result.found && result.layer !== null) {
      expansionControls.textContent = JSON.stringify({ seed: seedId, layer: result.layer, nodeIds: result.nodeIds, truncated: result.truncated });
    }
    return result;
  }

  function replay(pathId) {
    const result = controller.replay(pathId, { reducedMotion });
    pathControls.textContent = JSON.stringify(result);
    return result;
  }

  function compare(ids) {
    const result = controller.compare(ids);
    lensControls.textContent = JSON.stringify(result);
    if (result.mode === "toggled") {
      drawScenes();
    } else {
      renderer2D.draw(scene, { mode: "2d" }, { activeLensId: result.primaryLensId });
      renderer3D.draw(scene, { mode: "3d", projection: "perspective" }, { activeLensId: result.secondaryLensId });
    }
    return result;
  }

  function onKeyDown(event) {
    const sortedIds = [...scene.nodes.map((node) => node.id)].sort();
    if (sortedIds.length === 0) return;
    const currentIndex = controller.state.selectedId === null ? -1 : sortedIds.indexOf(controller.state.selectedId);
    if (event.key === "ArrowRight") {
      select(sortedIds[(currentIndex + 1 + sortedIds.length) % sortedIds.length]);
    } else if (event.key === "ArrowLeft") {
      select(sortedIds[(currentIndex - 1 + sortedIds.length) % sortedIds.length]);
    } else if (event.key === "Enter" && controller.state.selectedId !== null) {
      expand(controller.state.selectedId);
    }
  }

  if (typeof root.addEventListener === "function") {
    if (typeof root.setAttribute === "function") root.setAttribute("tabindex", "0");
    root.addEventListener("keydown", onKeyDown);
  }

  function unmount() {
    if (typeof root.removeEventListener === "function") root.removeEventListener("keydown", onKeyDown);
    container.removeChild(root);
  }

  return { unmount, select, selectRelation, expand, replay, compare };
}
