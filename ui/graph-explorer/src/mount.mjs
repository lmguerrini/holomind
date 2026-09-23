/** `mount(container, options)`: the one host-agnostic entry point that turns an already-loaded
 *  GraphSnapshotV1 document into a working explorer inside `container`. It never assumes `container`
 *  already has layout -- it only ever calls `container.ownerDocument.createElement` and
 *  `container.appendChild`, the same minimal contract a real `<div>` and a hand-built test double both
 *  satisfy. Every capability the representative dataset promises (a provenance drawer, lens comparison,
 *  path replay labelled CURATED/DERIVED, neighbourhood expansion from the file alone, the explicit
 *  dataset-limit notice, keyboard navigation, a reduced-motion path) is decided by the renderer-agnostic
 *  `explorer-state.mjs` controller this module wraps; `mount` itself only ever turns that controller's
 *  decisions into drawing calls and DOM content.
 *
 *  On every draw it derives one `emphasis` object from the controller's own state -- what is selected,
 *  what the last replay walked, what the last expansion step opened -- and hands it to both renderers, so
 *  a selection, a replay and an expansion are all visible in the frame, not merely recorded in a text
 *  panel. Since a host that reports no width has no layout to lay a label layer over, the layers that
 *  need one are built only where `container.clientWidth` is a positive number; a host without layout gets
 *  the same minimal scaffold this module has always built, drawn at the renderers' own 640x480 default.
 *  That minimal scaffold is a host's for as long as it reports nothing and not a moment longer: the
 *  frames are built the first time a box is reported, so a container hidden, zero-sized or not yet laid
 *  out at `mount` is measured by its own boxes once it has them rather than keeping the canvases' own
 *  latchable size forever. A host that does report a width gets one frame per view -- the 2D canvas in a
 *  frame of its own, the WebGL canvas and its label layer in the frame they share -- and every canvas is
 *  sized by the box its own frame reports. A frame is the one kind of element this module measures, and it never writes an
 *  inline size to one: an inline style wins over the stylesheet that sizes the frame, so a canvas
 *  measured through its own element would read back the size an earlier draw wrote onto it and never
 *  re-fit -- the frame keeps the measurement on the host's side of that precedence, where a resize
 *  actually changes something. The container itself is never the measure, either: it spans both columns
 *  of the explorer's grid, and a canvas sized from it would overflow the half-width column the canvas is
 *  laid out in.
 *
 *  A document that carries no nodes at all is the one case this module answers in words rather than in
 *  marks: the explorer root carries `.graph-explorer-empty-state` with the fixed sentence
 *  `this document carries no nodes`, every renderer draws the bare field, and `unmount` takes the element
 *  away with the rest of the scaffold. A document with nodes and no relations is not that case.
 *
 *  A document that records no camera preset is the second such case, and the one this module answers with
 *  a notice rather than with a camera it derived. `presentation.camera_presets: []` is legal -- the
 *  contract's own schema requires the array and does not require it to be non-empty -- and the shared
 *  projection refuses to invent one (`scene-projection.mjs`, "a 3D render requires at least one camera
 *  preset; none is recorded"). This module does not invent one either: a camera is a viewpoint, and a
 *  viewpoint fitted to where the nodes happen to sit is a layout derived from the document rather than a
 *  field the document recorded, which is exactly what this capability's invariants forbid. So the 3D view
 *  is not drawn, `.graph-explorer-view-3d-notice` inside the 3D panel says so in one fixed sentence, and
 *  the 2D view is drawn as it is for any other document: the top-down projection reads no camera at all.
 *
 *  A mount that fails leaves nothing behind. The root is built, appended and drawn inside one `try`, and
 *  any failure along the way -- a controller that will not build, a renderer that will not construct, a
 *  draw that throws -- runs the same `unmount` a host would have called and rethrows, so a container is
 *  never left holding half an explorer whose panels are wired to nothing. */

import { createRenderer2D } from "./renderer2d.mjs";
import { createRenderer3D } from "./renderer3d.mjs";
import { createExplorerController } from "./explorer-state.mjs";
import { LABEL_FONT_SIZE_PX, LABEL_FONT_STACK, LABEL_HUE, emphasisFromState } from "./marks.mjs";

/** The size a host without layout still gets, unchanged: the renderers' own default viewport. */
const FALLBACK_VIEWPORT = Object.freeze({ width: 640, height: 480 });
const DEFAULT_PIXEL_RATIO = 1;
/** The viewport padding the shared projection folds around a fitted scene, as CSS pixels. The number is
 *  the shared default `scene-projection.mjs` records; `mount` states it here only so it can scale it with
 *  the same ratio the backing store is scaled by -- without this, a 2x display would keep a 48-device-pixel
 *  margin, half the CSS margin every other viewport unit here still means. */
const VIEWPORT_PADDING_CSS_PX = 48;
const VIEW_FRAME_2D_CLASS = "graph-explorer-view-2d-frame";
const VIEW_FRAME_CLASS = "graph-explorer-view-3d-frame";
const LABEL_LAYER_CLASS = "graph-explorer-label-layer";
const EMPTY_STATE_CLASS = "graph-explorer-empty-state";
const VIEW_3D_NOTICE_CLASS = "graph-explorer-view-3d-notice";
const VIEW_2D_NOTICE_CLASS = "graph-explorer-view-2d-notice";
const VIEW_3D_EMPTY_NOTICE_CLASS = "graph-explorer-view-3d-empty-notice";

/** The `human_anchor` fields the pinned schema closes the object to, in the schema's own order. The
 *  drawer renders the anchor by these names, so an anchor is shown as the fields it records rather than
 *  as whatever a runtime makes of an object it was handed. */
const HUMAN_ANCHOR_FIELDS = Object.freeze(["page", "folio", "section", "line"]);

/** The one fixed sentence an explorer shows for a document that carries no nodes at all. A scene with no
 *  node has nothing to draw, nothing to select and nothing to expand, and this module invents no stand-in
 *  node to fill the space -- it says so instead, in exactly these words, however the emptiness arose. A
 *  document that carries nodes but no relations is not this case: it is a scene with marks and no strokes,
 *  and it draws as one. */
export const EMPTY_STATE_SENTENCE = "this document carries no nodes";

/** The one fixed sentence an explorer shows for a document that records no camera preset. It names the
 *  field, says which view is not drawn, and says which one still is, so a reader looking at a 3D panel
 *  with nothing in it is told that the document recorded no viewpoint rather than left to guess at a
 *  render that failed. Like `EMPTY_STATE_SENTENCE`, it is exactly these words however the emptiness
 *  arose, and the module invents no stand-in camera to fill the space. */
export const NO_CAMERA_PRESET_SENTENCE =
  "this document records no camera preset, so the 3D view is not drawn; the 2D view is drawn top-down and needs no camera";

/** The one fixed sentence a view shows when the projection could place none of this document's recorded
 *  positions at a finite screen coordinate. The positions are the document's own (the data source has
 *  already refused anything that is not three finite numbers), and the arithmetic that folds them into a
 *  viewport is the shared projection's; a span the double range cannot represent leaves every coordinate
 *  a division by zero, which draws nothing and says nothing unless this module says it. Like
 *  `EMPTY_STATE_SENTENCE` it is exactly these words however the emptiness arose, and nothing is invented
 *  to fill the view -- no position, no fitted layout, no stand-in node. */
export const EMPTY_VIEW_POSITIONS_SENTENCE =
  "this view is empty: this document's recorded positions leave the projection no finite screen coordinate, so no node could be drawn";

/** The one fixed sentence a 3D view shows when the camera preset the document records looks from the very
 *  point it looks at: the difference of the two points is the zero vector, so the view direction is
 *  undefined and every node falls behind the camera. The preset is the document's own -- this module
 *  derives no camera and moves no node -- and the sentence says which field decided it. */
export const EMPTY_VIEW_CAMERA_DEGENERATE_SENTENCE =
  "this view is empty: this document's camera preset looks from the point it looks at, so it has no view direction and every node falls behind it";

/** The one fixed sentence a 3D view shows when every node falls behind a camera that is otherwise well
 *  defined: a fact about the document's own camera and the document's own positions, and nothing this
 *  module changed about either. */
export const EMPTY_VIEW_BEHIND_CAMERA_SENTENCE =
  "this view is empty: every node of this document falls behind the camera preset this document records, so nothing is drawn through it";

/** How many of the projection's own screen positions are finite -- the count of nodes a renderer could
 *  actually put a mark at. A projection that placed a node at `NaN` has drawn nothing there, whatever
 *  the drawing call went on to do with it. */
function finiteScreenPositions(screenPositions) {
  let placed = 0;
  for (const [x, y] of screenPositions.values()) {
    if (Number.isFinite(x) && Number.isFinite(y)) placed += 1;
  }
  return placed;
}

/** Whether a camera preset records no view direction at all: its `target` is the very point its
 *  `position` is, so the vector between them -- and with it the whole camera basis -- is the zero vector.
 *  This reads the document's own two recorded points; it derives no camera and moves neither. */
function cameraRecordsNoViewDirection(preset) {
  return preset.position.every((value, axis) => value === preset.target[axis]);
}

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

function pixelRatio() {
  const ratio = globalThis.devicePixelRatio;
  return typeof ratio === "number" && Number.isFinite(ratio) && ratio > 0 ? ratio : DEFAULT_PIXEL_RATIO;
}

/** Whether `container` reports a usable width at all -- the one question this module asks of the
 *  container, answered to decide whether the host has layout worth building the view frames and the 3D
 *  frame's label layer inside. It is asked again on every re-measure, never only at mount, so the answer
 *  a host gives later is the one that counts. The container's own width is never used to size anything: the container
 *  spans both columns of the explorer's grid, so a canvas sized from it would overflow the half-width
 *  column it actually occupies. */
function hostReportsLayout(container) {
  const cssWidth = container?.clientWidth;
  return typeof cssWidth === "number" && Number.isFinite(cssWidth) && cssWidth > 0;
}

/** The box `element` itself reports -- one of the two view frames, the one kind of element `drawScenes`
 *  measures and the one kind it never writes an inline size to, so the box always comes from the host's
 *  own stylesheet rather than from a size an earlier draw latched onto the element -- or `null` when it
 *  reports no usable width or height, in which case the renderers keep their own recorded default and
 *  every caller that expects 640x480 geometry still gets it. The backing store is the CSS size scaled by
 *  the device pixel ratio, so a canvas is as sharp as the host can show while the CSS size stays exactly
 *  the box the frame reported. */
function resolveFrameLayout(element) {
  const box = reportedBox(element);
  if (!box) return null;
  return { cssWidth: box.width, cssHeight: box.height, pixelRatio: pixelRatio() };
}

/** The box `element` occupies, at the precision the host reports it. `getBoundingClientRect` is asked
 *  first because it is the only reading that carries a sub-pixel box: above the stylesheet's own
 *  breakpoint the two view columns are equal halves of the container, so at an odd viewport width a
 *  frame's box is a whole number of pixels plus a half, and `clientWidth` -- which a browser rounds to an
 *  integer -- reports that half *up*. A canvas written from the rounded reading is then half a CSS pixel
 *  wider than the frame it sits in; a canvas written from the box itself is exactly its frame's width,
 *  never more. A host that reports no rect (a hand-built double, an element with no layout) falls back to
 *  the rounded `clientWidth`/`clientHeight`, which is the reading this module has always used. */
function reportedBox(element) {
  if (!element) return null;
  if (typeof element.getBoundingClientRect === "function") {
    const rect = element.getBoundingClientRect();
    if (
      rect &&
      Number.isFinite(rect.width) &&
      Number.isFinite(rect.height) &&
      rect.width > 0 &&
      rect.height > 0
    ) {
      return { width: rect.width, height: rect.height };
    }
  }
  const cssWidth = element.clientWidth;
  const cssHeight = element.clientHeight;
  if (typeof cssWidth !== "number" || !Number.isFinite(cssWidth) || cssWidth <= 0) return null;
  if (typeof cssHeight !== "number" || !Number.isFinite(cssHeight) || cssHeight <= 0) return null;
  return { width: cssWidth, height: cssHeight };
}

/** The view a renderer is handed for `mode` under `layout`: the layout's own backing-store size as the
 *  viewport, or the mode alone when the host reported no layout at all. The pixel ratio travels with the
 *  view so the renderer can scale the mark table's CSS-pixel constants into the device pixels it draws,
 *  and the viewport's own padding is scaled with it so the margin keeps its CSS size on a scaled display. */
function viewFor(layout, mode) {
  const base = mode === "2d" ? { mode: "2d" } : { mode: "3d", projection: "perspective" };
  if (!layout) return base;
  return {
    ...base,
    viewport: {
      width: Math.round(layout.cssWidth * layout.pixelRatio),
      height: Math.round(layout.cssHeight * layout.pixelRatio),
      padding: Math.round(VIEWPORT_PADDING_CSS_PX * layout.pixelRatio),
    },
    pixelRatio: layout.pixelRatio,
  };
}

function applyCssSize(element, layout) {
  if (!layout || !element || !element.style) return;
  element.style.width = `${layout.cssWidth}px`;
  element.style.height = `${layout.cssHeight}px`;
}

/** The backing store a canvas is born with, written from the same box its CSS size was written from. A
 *  `draw` normally writes this itself, but a canvas this module deliberately does *not* draw through --
 *  the 3D canvas and its label layer of a document that records no camera preset -- would otherwise keep
 *  the 300x150 bitmap every canvas element starts life with inside a 620x420 box, a canvas that lies
 *  about its own size at every device pixel ratio. Sizing it here makes the promise unconditional: every
 *  canvas this module builds is drawn at the size of the box it occupies, whether or not anything was
 *  painted into it. */
function applyBackingStore(element, layout) {
  if (!layout || !element) return;
  const width = Math.round(layout.cssWidth * layout.pixelRatio);
  const height = Math.round(layout.cssHeight * layout.pixelRatio);
  element.width = width > 0 ? width : 1;
  element.height = height > 0 ? height : 1;
}

/** The resize observer the host offers, if it offers one: a browser's own `ResizeObserver`, reached
 *  through the document's window where there is one and through the global where the host keeps it there.
 *  A host that offers none gets `null`, and the `resize` listener stays the only signal -- which is what
 *  this module has always used, and is still enough to re-measure on a host that reports its layout at
 *  mount. The observer is what reaches the two states a resize event cannot describe: a box that comes
 *  back after the container was hidden, and a container that had no box at all when `mount` ran. */
function resizeObserverFor(doc) {
  const candidate = doc?.defaultView?.ResizeObserver ?? globalThis.ResizeObserver;
  return typeof candidate === "function" ? candidate : null;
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
  // A document that records no camera preset is a document whose 3D view has no viewpoint to draw from.
  // The notice takes the 3D panel's own place in the scaffold -- and, for a host that reports a box,
  // `ensureFrames` moves it inside the 3D frame -- so the panel says why it is empty rather than being
  // blank. Nothing is built for a document that does record a preset: such a document's scaffold is
  // exactly the one it has always been.
  const cameraNotice =
    scene.cameraPresets.length === 0 ? createElement(doc, "div", { className: VIEW_3D_NOTICE_CLASS }) : null;
  if (cameraNotice) cameraNotice.textContent = NO_CAMERA_PRESET_SENTENCE;

  // A host that reports a width gets a frame around each view: the 2D canvas in a frame of its own, and
  // around the WebGL canvas a second frame holding the transparent Canvas2D label layer that sits over
  // it. The frames are the elements `drawScenes` measures, and no frame ever receives an inline size --
  // an inline style would win over the stylesheet that sizes it, and a later draw would measure the size
  // an earlier one wrote. A host that reports no width at mount gets the bare canvases for now and the
  // frames the first moment it reports a box -- `ensureFrames` below, called both as the scaffold goes up
  // and from every later re-measure -- so a container that was hidden, zero-sized or not yet laid out
  // when `mount` ran is measured by its own boxes rather than by the canvases' latchable ones.
  let labelLayer = null;
  let viewFrame2D = null;
  let viewFrame = null;
  let resizeObserver = null;
  // The sentences the two views say about themselves when a draw placed nothing. Each element is built
  // the first time its own view has something to say and taken away again the moment it does not, so a
  // document the views can draw carries neither element and the scaffold is exactly the one it has
  // always had.
  let notice2D = null;
  let notice3DEmpty = null;
  // Everything `unmount` has to undo, hoisted above the mount body so that the same `unmount` a host calls
  // is also the one the failure path at the end of this function runs -- at any point, including one where
  // no listener was ever attached and the root never reached the container. Each is assigned only once the
  // thing it names exists, and `rootIsMounted` is what keeps the removal honest rather than assumed.
  let resizeTarget = null;
  let onKeyDown = null;
  let onPointerDown = null;
  let onResize = null;
  let rootIsMounted = false;

  function observe(target) {
    if (resizeObserver && target) resizeObserver.observe(target);
  }

  /** Takes `element` out of whichever of this module's own scaffolding elements is currently holding it.
   *  `appendChild` moves a node in a browser but only appends in a hand-built double, so a notice that
   *  is being moved into a frame is detached from wherever it was first put first. */
  function detach(element) {
    for (const parent of [root, viewFrame2D, viewFrame]) {
      if (!parent || typeof parent.removeChild !== "function") continue;
      if (Array.from(parent.children ?? []).includes(element)) parent.removeChild(element);
    }
  }

  /** Puts one view's sentence in that view's own panel -- inside its frame when the host has one, and
   *  beside its canvas in the root's own cell when it does not -- or takes the sentence away when the
   *  view has something to draw. Called on every draw, so a view that becomes drawable (a resize, a
   *  different document through a re-mount) stops saying it is empty as soon as it is not. */
  function setViewNotice(kind, sentence) {
    const held = kind === "2d" ? notice2D : notice3DEmpty;
    if (sentence === null) {
      if (!held) return;
      detach(held);
      if (kind === "2d") notice2D = null;
      else notice3DEmpty = null;
      return;
    }
    const element = held ?? createElement(doc, "div", { className: kind === "2d" ? VIEW_2D_NOTICE_CLASS : VIEW_3D_EMPTY_NOTICE_CLASS });
    element.textContent = sentence;
    if (kind === "2d") notice2D = element;
    else notice3DEmpty = element;
    detach(element);
    const frame = kind === "2d" ? viewFrame2D : viewFrame;
    (frame ?? root).appendChild(element);
  }

  /** Takes this explorer out of `container` and stops every signal it listens to -- the same work whether a
   *  host is finished with the explorer or the mount that built it failed part-way. Callable twice, and
   *  callable from a mount that failed before it attached anything at all. */
  function unmount() {
    if (onKeyDown && typeof root.removeEventListener === "function") root.removeEventListener("keydown", onKeyDown);
    if (onPointerDown && typeof canvas2D.removeEventListener === "function") canvas2D.removeEventListener("pointerdown", onPointerDown);
    if (resizeTarget && onResize) resizeTarget.removeEventListener("resize", onResize);
    if (resizeObserver && typeof resizeObserver.disconnect === "function") resizeObserver.disconnect();
    resizeObserver = null;
    if (rootIsMounted && typeof container.removeChild === "function") {
      container.removeChild(root);
      rootIsMounted = false;
    }
  }

  /** Builds the two view frames and the label layer, once, around the canvases that already stand in the
   *  root's own cells -- and only for a host that reports a box now. The frames take the canvases' places
   *  in the root, so the scaffold's order is the one it has always had: the two views first, then the
   *  panels. Every frame is observed as it is built, so the box it is given from here on is reported back
   *  to this module the moment it changes. */
  function ensureFrames() {
    if (viewFrame2D || !hostReportsLayout(container)) return;
    viewFrame2D = createElement(doc, "div", { className: VIEW_FRAME_2D_CLASS });
    viewFrame = createElement(doc, "div", { className: VIEW_FRAME_CLASS });
    labelLayer = createElement(doc, "canvas", { className: LABEL_LAYER_CLASS });
    root.replaceChild(viewFrame2D, canvas2D);
    viewFrame2D.appendChild(canvas2D);
    root.replaceChild(viewFrame, canvas3D);
    viewFrame.appendChild(canvas3D);
    if (cameraNotice) viewFrame.appendChild(cameraNotice);
    viewFrame.appendChild(labelLayer);
    // A view that was already saying why it is empty -- a host that had no box when it was first drawn --
    // has its sentence moved into the frame that has just been built for it, so a notice is always in the
    // panel whose emptiness it explains.
    if (notice2D) {
      detach(notice2D);
      viewFrame2D.appendChild(notice2D);
    }
    if (notice3DEmpty) {
      detach(notice3DEmpty);
      viewFrame.appendChild(notice3DEmpty);
    }
    observe(viewFrame2D);
    observe(viewFrame);
  }

  // The whole scaffold, from the empty-state element down to the first draw, runs inside one `try`:
  // a failure anywhere in it -- a controller that will not build, a renderer that will not construct, a
  // draw that throws -- runs `unmount` and rethrows, so the container is never left holding an explorer
  // whose panels are wired to nothing. A host that does get an explorer back holds one that mounted.
  try {
    // A scene with no node at all gets the fixed sentence, first, and every renderer below it draws the
    // bare field with no mark on it: there is no node to draw, no relation whose endpoints both exist, and
    // no label, and none is invented to fill the space.
    const emptyState = scene.nodes.length === 0 ? createElement(doc, "div", { className: EMPTY_STATE_CLASS }) : null;
    if (emptyState) {
      emptyState.textContent = EMPTY_STATE_SENTENCE;
      root.appendChild(emptyState);
    }

    root.appendChild(canvas2D);
    root.appendChild(canvas3D);
    if (cameraNotice) root.appendChild(cameraNotice);
    root.appendChild(drawer);
    root.appendChild(notice);
    root.appendChild(lensControls);
    root.appendChild(pathControls);
    root.appendChild(expansionControls);
    container.appendChild(root);
    rootIsMounted = true;

    // The observer is built before the frames are, not after: `ensureFrames` observes each frame as it
    // builds it (and only ever observes a frame once, since a later call returns early), so an observer
    // created after the first `ensureFrames` would leave the two frames it built watched by nothing --
    // the container's own signal would be the only one covering them. Built here, the first mount
    // observes exactly what a re-mount observes: the container and both frames.
    const ResizeObserverClass = resizeObserverFor(doc);
    if (ResizeObserverClass) {
      // The handler itself, never the hoisted binding: a host with an observer and no window `resize`
      // target leaves that binding null, and the observer is not the thing that should inherit the gap.
      resizeObserver = new ResizeObserverClass(handleResize);
      observe(container);
    }

    ensureFrames(); // a host that reports a box already gets its frames now; `ensureFrames` is called again on every re-measure.

    const renderer2D = createRenderer2D(canvas2D);
    const renderer3D = createRenderer3D(canvas3D);

    /** What every draw should single out, read fresh from the controller's own state: the selected node
     *  and relation, the nodes and relations the last replay walked, and the nodes the last expansion step
     *  opened. Nothing here is invented -- an absent replay or expansion contributes nothing. */
    function deriveEmphasis() {
      return emphasisFromState(controller.state);
    }

    /** The 3D labels, drawn on the transparent layer above the WebGL canvas by the very projection the
     *  WebGL pass just used, so a label sits exactly where its own mark was drawn. The label size is the
     *  mark table's own CSS-pixel size scaled by the ratio the 3D pass reported drawing at, so on a scaled
     *  display a label keeps its physical size instead of shrinking with the backing store. */
    function drawLabelLayer(result3D) {
      if (!labelLayer) return;
      const context = labelLayer.getContext("2d");
      if (!context) return;
      const pixelRatio = result3D.pixelRatio ?? DEFAULT_PIXEL_RATIO;
      labelLayer.width = result3D.viewport.width;
      labelLayer.height = result3D.viewport.height;
      context.clearRect(0, 0, result3D.viewport.width, result3D.viewport.height);
      context.font = `${LABEL_FONT_SIZE_PX * pixelRatio}px ${LABEL_FONT_STACK}`;
      context.fillStyle = LABEL_HUE;
      for (const run of result3D.textRuns) context.fillText(run.text, run.x, run.y);
    }

    /** Why the 3D view holds no mark, in the one sentence that names the cause that actually holds. The
     *  camera is asked first -- a preset that looks from the point it looks at has no direction to draw
     *  through, whatever the positions are -- then the positions, in the reading the top-down projection
     *  above just gave, and only then the remaining case: a camera that is well defined and a document
     *  every node of which sits behind it. */
    function emptyView3DSentence(positionsArePlaced) {
      const preset = scene.cameraPresets[0];
      if (preset && cameraRecordsNoViewDirection(preset)) return EMPTY_VIEW_CAMERA_DEGENERATE_SENTENCE;
      if (!positionsArePlaced) return EMPTY_VIEW_POSITIONS_SENTENCE;
      return EMPTY_VIEW_BEHIND_CAMERA_SENTENCE;
    }

    /** Draws both views of the one scene under the current emphasis. `lens2D`/`lens3D` override which
     *  lens's emphasis drives each view's own radii -- the side-by-side comparison draws each canvas under
     *  a different lens; every other draw leaves both at the controller's own active lens. Each view is
     *  sized by the box its own frame reports -- the frame this module never inline-sizes, so a resize
     *  re-measures the host's box rather than a value an earlier draw wrote -- never by the container's
     *  width, which spans both columns. */
    function drawScenes({ lens2D, lens3D } = {}) {
      const emphasis = deriveEmphasis();
      const activeLensId = controller.state.activeLensId ?? undefined;
      // A host with frames is a host that has reported a box, so a frame reporting none means the box is
      // gone rather than absent -- a hidden container, a collapsed tab. That view keeps the last frame it
      // drew instead of being handed a size nothing reported: the renderers' own 640x480 is the fallback
      // for a host that has never reported a box (no frames, as in Node), never a stand-in for a box that
      // was there a moment ago. The observer re-measures the instant the box is back.
      const layout2D = resolveFrameLayout(viewFrame2D ?? canvas2D);
      // Whether the projection could place the document's own positions at all, read off the top-down
      // projection -- the one view that reads no camera, so an answer of "no" is a fact about the
      // positions and about nothing else. It is what lets the 3D view below tell a camera that cannot see
      // from a set of positions that cannot be seen.
      let positionsArePlaced = true;
      if (layout2D || !viewFrame2D) {
        applyCssSize(canvas2D, layout2D);
        const result2D = renderer2D.draw(scene, viewFor(layout2D, "2d"), { activeLensId: lens2D ?? activeLensId, emphasis });
        const placed2D = finiteScreenPositions(result2D.screenPositions);
        positionsArePlaced = placed2D > 0;
        // A view with nothing in it says why, in the panel itself. A document with no node at all is the
        // empty-state case above and says its own sentence once for the whole explorer.
        setViewNotice("2d", scene.nodes.length > 0 && placed2D === 0 ? EMPTY_VIEW_POSITIONS_SENTENCE : null);
      }
      const layout3D = resolveFrameLayout(viewFrame ?? canvas3D);
      if (layout3D || !viewFrame) {
        // Both of the 3D panel's canvases are sized to the box they occupy even where nothing is drawn
        // through them: a canvas is the size of its box whether or not there is a camera to paint it.
        applyCssSize(canvas3D, layout3D);
        applyCssSize(labelLayer, layout3D);
        applyBackingStore(canvas3D, layout3D);
        applyBackingStore(labelLayer, layout3D);
        // A document that records no camera preset has no viewpoint to draw the scene through, and this
        // module derives none -- the 3D panel keeps `cameraNotice` instead, and no mark is drawn rather
        // than handing the canvas a camera fitted to where the nodes happen to sit. The 2D view above is
        // drawn exactly as it is for any other document: the top-down projection reads no camera at all.
        if (cameraNotice === null) {
          const result3D = renderer3D.draw(scene, viewFor(layout3D, "3d"), { activeLensId: lens3D ?? activeLensId, emphasis });
          drawLabelLayer(result3D);
          const placed3D = finiteScreenPositions(result3D.screenPositions);
          setViewNotice("3d", scene.nodes.length > 0 && placed3D === 0 ? emptyView3DSentence(positionsArePlaced) : null);
        } else {
          setViewNotice("3d", null);
        }
      }
    }

    function renderNotice() {
      notice.textContent = controller.state.datasetLimitNotice ?? "";
    }

    function appendTerm(list, term, value, valueClassName) {
      if (value === undefined || value === null || value === "") return; // a field the result does not carry is left out, never filled in.
      const dt = createElement(doc, "dt", { className: "graph-explorer-provenance-term" });
      dt.textContent = term;
      const dd = createElement(doc, "dd", { className: valueClassName ?? "graph-explorer-provenance-value" });
      dd.textContent = String(value);
      list.appendChild(dt);
      list.appendChild(dd);
    }

    /** A `human_anchor` locator as the pinned schema shapes it: an object of four optional string fields,
     *  each of which the drawer names and shows on its own. The object is never handed to `String()`, so a
     *  contract-legal anchor reads as the page, folio, section or line it records rather than as
     *  `[object Object]` -- the one rendering of a legal document a reader could not act on. */
    function appendHumanAnchor(list, anchor) {
      if (!anchor) return;
      for (const field of HUMAN_ANCHOR_FIELDS) appendTerm(list, `human_anchor ${field}`, anchor[field]);
    }

    /** The drawer's own content: a definition list built element by element, never an HTML string, carrying
     *  exactly what the controller's result carries and nothing else. */
    function renderDrawer(result) {
      drawer.textContent = "";
      if (!result || !result.found) return;
      const list = createElement(doc, "dl", { className: "graph-explorer-provenance" });
      appendTerm(list, "selected", result.id);
      for (const source of result.sources ?? []) {
        const locator = source.locator ?? {};
        appendTerm(list, "source", source.id);
        appendTerm(list, "work", source.work);
        appendTerm(list, "edition", source.edition);
        appendTerm(list, "manifestation", source.manifestationId);
        appendTerm(list, "content_digest", locator.content_digest);
        if (Number.isInteger(locator.start_byte) && Number.isInteger(locator.end_byte)) {
          appendTerm(list, "start_byte–end_byte", `${locator.start_byte}–${locator.end_byte}`);
        }
        appendHumanAnchor(list, locator.human_anchor ?? source.human_anchor);
        appendTerm(list, "quoted span", locator.quoted_span, "graph-explorer-provenance-quoted");
      }
      drawer.appendChild(list);
    }

    drawScenes();
    renderNotice();

    function select(id) {
      const result = controller.select(id);
      renderNotice();
      renderDrawer(result);
      drawScenes();
      return result;
    }

    function selectRelation(id) {
      const result = controller.selectRelation(id);
      renderNotice();
      renderDrawer(result);
      drawScenes();
      return result;
    }

    function expand(seedId) {
      const result = controller.expand(seedId);
      renderNotice();
      if (result.found && result.layer !== null) {
        expansionControls.textContent = JSON.stringify({ seed: seedId, layer: result.layer, nodeIds: result.nodeIds, truncated: result.truncated });
      }
      drawScenes();
      return result;
    }

    function replay(pathId) {
      const result = controller.replay(pathId, { reducedMotion });
      pathControls.textContent = JSON.stringify(result);
      drawScenes();
      return result;
    }

    function compare(ids) {
      const result = controller.compare(ids);
      lensControls.textContent = JSON.stringify(result);
      if (result.mode === "toggled") {
        drawScenes();
      } else {
        drawScenes({ lens2D: result.primaryLensId, lens3D: result.secondaryLensId });
      }
      return result;
    }

    function handleKeyDown(event) {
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

    /** A pointer event's own client coordinates as the 2D canvas's backing-store coordinates: the canvas's
     *  own CSS box and backing store decide the scale, so the device pixel ratio is accounted for without
     *  this module ever naming it. */
    function canvasPoint(event) {
      const rect = typeof canvas2D.getBoundingClientRect === "function" ? canvas2D.getBoundingClientRect() : null;
      const left = rect && Number.isFinite(rect.left) ? rect.left : 0;
      const top = rect && Number.isFinite(rect.top) ? rect.top : 0;
      const scaleX = rect && rect.width > 0 ? canvas2D.width / rect.width : 1;
      const scaleY = rect && rect.height > 0 ? canvas2D.height / rect.height : 1;
      return [(event.clientX - left) * scaleX, (event.clientY - top) * scaleY];
    }

    function handlePointerDown(event) {
      if (!event || typeof event.clientX !== "number" || typeof event.clientY !== "number") return;
      const [x, y] = canvasPoint(event);
      const hit = renderer2D.pick(x, y);
      if (hit !== null) select(hit); // a miss does nothing at all: no notice, no invented node.
    }

    /** Every re-measure, whether it arrived as a window `resize` or from the observer: a host that had no
     *  box when `mount` ran gets its frames here, and every view is then drawn from the boxes reported now. */
    function handleResize() {
      ensureFrames();
      drawScenes();
    }

    // Registered through the hoisted bindings `unmount` reads, so the teardown is the same one whether it
    // runs from a host's own call or from the failure path below -- and it names only signals that were
    // actually attached.
    if (typeof root.addEventListener === "function") {
      if (typeof root.setAttribute === "function") root.setAttribute("tabindex", "0");
      onKeyDown = handleKeyDown;
      root.addEventListener("keydown", onKeyDown);
    }
    if (typeof canvas2D.addEventListener === "function") {
      onPointerDown = handlePointerDown;
      canvas2D.addEventListener("pointerdown", onPointerDown);
    }

    resizeTarget =
      doc.defaultView && typeof doc.defaultView.addEventListener === "function"
        ? doc.defaultView
        : typeof globalThis.addEventListener === "function"
          ? globalThis
          : null;
    if (resizeTarget) {
      onResize = handleResize;
      resizeTarget.addEventListener("resize", onResize);
    }

    return { unmount, select, selectRelation, expand, replay, compare };
  } catch (error) {
    unmount();
    throw error;
  }
}
