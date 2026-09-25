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
import { CLUSTER_NAME_KIND, NODE_LABEL_KIND, NODE_MARK_KIND } from "./labels.mjs";
import { LABEL_FONT_SIZE_PX, LABEL_FONT_STACK, LABEL_HUE, LABEL_LEADER_HUE, LABEL_LEADER_WIDTH_PX, LABEL_PLATE_HUE, LENS_PAIR_HUES, emphasisFromState, hueForKind, hueForRelationFamily, innerMarkForKind, legendMembersOf } from "./marks.mjs";

/** The size a host without layout still gets, unchanged: the renderers' own default viewport. */
const FALLBACK_VIEWPORT = Object.freeze({ width: 640, height: 480 });
const DEFAULT_PIXEL_RATIO = 1;
/** The viewport padding the shared projection folds around a fitted 2D scene, as CSS pixels. The shared
 *  default `scene-projection.mjs` records is 48, and every other caller of the projection -- the stills,
 *  the acceptance checks, the tests -- keeps it. `mount` states its own smaller number here because the
 *  frames the stylesheet now gives the 2D view are measured against the 85%-of-the-frame reading a live
 *  page owes a reader: at the shipped geometries a 48px padding leaves the drawn content at 81.7% of a
 *  437px-tall frame's height, and 32px puts the same drawing at 88.3% with every plate still inside the
 *  frame (the placement pass keeps labels clear of the edge whatever the padding is; this only moves the
 *  scene it places them around). Padding is a presentation input to a frozen fit, not a change to it. */
/** The viewport padding `mount` hands the 2D view's frozen per-axis fit, exported because the label
 *  reconciliation is a promise about the *page* -- the same name prints the same string in both views --
 *  and a check of that promise has to place the 2D view's labels with the very padding the page placed
 *  them with. */
export const VIEWPORT_PADDING_CSS_PX = 32;
/** How many rounds the label reconciliation runs before it stops trying to settle by iteration and forces
 *  the shorter of the two texts the pair printed instead (`reconcileLabelTexts`). Four is enough for every
 *  document this page has ever been given, and the forced round after it is what makes the promise hold for
 *  the ones it has not. */
const RECONCILE_ROUNDS = 4;
const VIEW_FRAME_2D_CLASS = "graph-explorer-view-2d-frame";
const VIEW_FRAME_CLASS = "graph-explorer-view-3d-frame";
const LABEL_LAYER_CLASS = "graph-explorer-label-layer";
const PANEL_DECK_CLASS = "graph-explorer-panels";
const LEGEND_CLASS = "graph-explorer-legend";
const LEGEND_GROUP_CLASS = "graph-explorer-legend-group";
const LEGEND_TITLE_CLASS = "graph-explorer-legend-title";
const LEGEND_ENTRY_CLASS = "graph-explorer-legend-entry";
const LEGEND_SWATCH_CLASS = "graph-explorer-legend-swatch";
const LEGEND_INNER_CLASS = "graph-explorer-legend-inner";
const LEGEND_NAME_CLASS = "graph-explorer-legend-name";
const EMPTY_STATE_CLASS = "graph-explorer-empty-state";
const VIEW_3D_NOTICE_CLASS = "graph-explorer-view-3d-notice";
const VIEW_2D_NOTICE_CLASS = "graph-explorer-view-2d-notice";
const VIEW_3D_EMPTY_NOTICE_CLASS = "graph-explorer-view-3d-empty-notice";
const OMITTED_EVIDENCE_CLASS = "graph-explorer-omitted-evidence";
const DRAWER_SCROLL_CLASS = "graph-explorer-provenance-drawer-scroll";
const SCROLL_MARKER_CLASS = "graph-explorer-scroll-marker";
const SCROLL_MARKER_THUMB_CLASS = "graph-explorer-scroll-marker-thumb";
/** The shortest a marker's thumb is ever drawn, whatever its arithmetic works out to: a thumb is read as
 *  "how much of this box is showing", and a thumb too short to see answers that question with nothing. */
const MIN_SCROLL_THUMB_PX = 16;
/** How much taller than its box a box's content must be before the page calls it overflowing. A fraction of
 *  a pixel is the layout engine's own rounding, not something a reader could scroll to, and a marker drawn
 *  for it would be the page claiming an overflow that is not there. */
const SCROLL_OVERFLOW_SLACK_PX = 0.5;
/** The custom property the stylesheet sizes the deck's own grid row by. `mount` writes it on the root as a
 *  pixel length: the deck's resting content is a measurement only a laid-out page can make, and the row it
 *  sizes is the one row no panel's content may move. The stylesheet's own default for it is `max-content`,
 *  which is what a browser gives that row before this module has measured anything -- the state of a
 *  document whose deck is empty, and of every host that lays no text out at all. */
const DECK_ROW_VARIABLE = "--graph-explorer-deck-row";
/** And the custom property the stylesheet hands the views' row's own height down through, written beside it:
 *  the 3D frame derives its width from that height and the projected cloud's proportion, so the box the fit
 *  is handed is the cloud's own shape rather than whatever the column happens to be. `100%` is the
 *  stylesheet's own default -- a frame as wide as its column, held inside the row by its ceiling. */
const VIEW_ROW_VARIABLE = "--graph-explorer-view-row";
/** The row the deck's own panels are measured for is bounded below by what the views' row keeps: a host can
 *  be shorter than the deck's content, and a row that took everything would leave the frames nothing to
 *  draw into. The deck's own floor is the second bound, so a host shorter than both still divides what it
 *  has between two boxes rather than giving one of them a row of no height. */
const MIN_VIEW_ROW_PX = 160;
const MIN_DECK_ROW_PX = 120;
/** The root's own chrome -- the grid's gap and padding -- for a host that reports no computed style to read
 *  it from. It is the stylesheet's own arithmetic (`8px` gap, `8px` padding top and bottom) stated once, and
 *  it is only ever the figure a *room* is computed from: the rows stand on the stylesheet either way. */
const ROOT_CHROME_FALLBACK_PX = 24;
const LABEL_OVERLAP_CLASS = "graph-explorer-label-overlap";
const CONTROL_LABEL_CLASS = "graph-explorer-control-label";
const CONTROL_GROUP_CLASS = "graph-explorer-control-group";
const CONTROL_BUTTON_CLASS = "graph-explorer-control-button";
const CONTROL_STATUS_CLASS = "graph-explorer-control-status";
const CONTROL_RESULT_CLASS = "graph-explorer-control-result";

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

/** The four sentences the three control panels say instead of offering a control they would have nothing
 *  to do with. Each is a fact about this document -- no lens state, no path, no selected node -- and each
 *  is said in the panel itself, so no panel is ever a blank box: a reader looking at a panel with no
 *  button in it is told why rather than left to guess at a control that failed to build. Like the view
 *  sentences above they are exactly these words however the emptiness arose, and nothing is invented to
 *  fill the panel -- no lens, no path, no seed. */
export const NO_LENS_STATE_SENTENCE = "this document records no lens states, so there is no lens to compare";
export const NO_PATH_SENTENCE = "this document records no paths, so there is no path to replay";
export const NO_SELECTED_NODE_SENTENCE =
  "no node is selected: pick one in the 2D view with the pointer, or step through them with the arrow keys, and its neighbourhood can be opened here";
export const NO_REPLAY_SENTENCE = "no path is being replayed, so there is nothing to stop";

/** The one sentence a third lens press is answered with. The comparison is a pair -- both views draw the
 *  emphasis the two lenses carry together, or one lens draws both -- so the third press has nothing to
 *  offer until one of the two chosen is unpicked, and it says so rather than silently replacing one. */
export const TWO_LENSES_CHOSEN_SENTENCE = "two lenses are already chosen: unpick one before choosing another";

/** What each panel says it is for, in the panel's own label. The label is the group's accessible name as
 *  well, so a reader who reaches the buttons with a screen reader hears what the group is for before the
 *  first button. */
const COMPARE_CAPTION = "compare lenses: press one lens to draw both views under it against none, or two to draw both views under the pair together";
const REPLAY_CAPTION = "replay a path: press one of this document's own paths, or stop the one being replayed";
const EXPANSION_CAPTION = "the selected node's neighbourhood: open one recorded layer at a time, or close what is open";
const EXPAND_LABEL = "expand the selected node's neighbourhood";
const COLLAPSE_LABEL = "collapse the selected node's neighbourhood";
const STOP_REPLAY_LABEL = "stop replay";

/** The element names a keypress belongs to rather than to the explorer: a control that has focus handles
 *  its own keys, and a keystroke must do one thing, not two. The explorer's own arrow-key walk and its
 *  Enter-to-expand are the frame's, and the frame is what is left when the target is anything else. */
const CONTROL_TAGS = new Set(["button", "select", "option", "optgroup", "input", "textarea", "a", "summary"]);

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

/** How one end of an overlapping pair is named in the page's own sentence: the document's own id, and
 *  which drawn thing that id belongs to -- a node's label, the mark that label belongs to, a cluster's
 *  name, or a plate the plan was handed with no identity at all. The sentence prints the id rather than
 *  describing a position, because the id is the one thing a reader can look up; an end with no id is named
 *  as what it is rather than given an invented one. */
function labelOverlapEndName(end) {
  const id = typeof end?.id === "string" && end.id.length > 0 ? end.id : null;
  if (end?.kind === CLUSTER_NAME_KIND) return id === null ? "an unnamed cluster name" : `the name of cluster ${id}`;
  if (end?.kind === NODE_MARK_KIND) return id === null ? "an unnamed mark" : `the mark of node ${id}`;
  if (end?.kind === NODE_LABEL_KIND) return id === null ? "an unnamed node label" : `the label of node ${id}`;
  return "an unnamed label plate";
}

/** The one sentence the page says about the pairs a frame could not separate, in the document's own ids.
 *  A label the pass could not seat clear of another is drawn where it collides least -- that is the
 *  fallback's whole rule -- and this sentence is the account of it: without one, a plate sitting on a mark
 *  is a plate the page draws silently. The pairs are named one by one, with the view each belongs to,
 *  because a pair the 2D top-down projection separated can still be unavoidable in the 3D one. */
function labelOverlapSentence(pairs) {
  const items = pairs.map(
    (pair) => `in the ${pair.view === "3d" ? "3D" : "2D"} view, ${labelOverlapEndName(pair.from)} over ${labelOverlapEndName(pair.to)}`,
  );
  const subject = pairs.length === 1 ? "one pair of labels" : `${pairs.length} pairs of labels`;
  return `this frame could not separate ${subject}: ${items.join("; ")}.`;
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

/** One painted scroll marker: the bar the page shows beside a box whose content exceeds it, and the thumb
 *  inside the bar that says how much of the box is showing and where in it the reader is. What the two
 *  elements look like, and where the stylesheet puts them, is `explorer.css`'s; what this builds is the
 *  pair, so a measure has a bar to show or hide and a thumb to size. The bar is never a child of the box
 *  it marks -- a box that scrolls carries its own absolutely positioned children with it -- so the caller
 *  places it beside that box rather than inside it. */
function createScrollMarker(doc) {
  const element = createElement(doc, "div", { className: SCROLL_MARKER_CLASS });
  const thumb = createElement(doc, "div", { className: SCROLL_MARKER_THUMB_CLASS });
  element.appendChild(thumb);
  return { element, thumb };
}

/** Paints one marker from one box's own numbers, and answers whether it is now showing.
 *
 *  The three numbers are the box's and are read, never derived from anything this module holds: how tall
 *  the box is (`clientHeight`), how tall its content is (`scrollHeight`), and where in that content it is
 *  scrolled to (`scrollTop`). The box overflows when its content is taller by more than a fraction of a
 *  pixel, which is the engine's own rounding rather than a scroll a reader could make. The thumb is drawn
 *  at the box's own share of its content -- a quarter of the content showing is a thumb a quarter as tall
 *  as the bar -- held to at least `MIN_SCROLL_THUMB_PX` so a very long list still shows a reader
 *  something, and clamped to the bar so it can never be drawn longer than the box it belongs to. Its place
 *  is that share of the distance the box has left to scroll, so the thumb sits at the top only at the top
 *  and at the bottom only at the bottom.
 *
 *  A box that does not overflow is marked as not overflowing and gets no thumb geometry written at all:
 *  the marker's own rule hides it, and a hidden marker with a stale thumb inside it would be a reading
 *  left over from a state the box is no longer in. */
function paintScrollMarker(marker, box) {
  if (!marker || !marker.element) return false;
  const client = box ? Number(box.clientHeight) : NaN;
  const content = box ? Number(box.scrollHeight) : NaN;
  const overflowing =
    Number.isFinite(client) && Number.isFinite(content) && client > 0 && content - client > SCROLL_OVERFLOW_SLACK_PX;
  if (typeof marker.element.setAttribute === "function") {
    marker.element.setAttribute("data-overflow", overflowing ? "true" : "false");
  }
  if (!overflowing) return false;
  const span = Math.max(Math.min(MIN_SCROLL_THUMB_PX, client), (client * client) / content);
  const scrolled = Math.max(0, Math.min(Number(box.scrollTop) || 0, content - client));
  const top = (scrolled / (content - client)) * (client - span);
  if (marker.thumb.style) {
    marker.thumb.style.height = `${span}px`;
    marker.thumb.style.top = `${top}px`;
  }
  return true;
}

/** The computed style of `element`, or `null` for a host that reports none -- a hand-built double, an
 *  element with no layout. Every reader of it treats `null` as "this host cannot answer", never as a zero:
 *  a measurement this module cannot make leaves the stylesheet's own default in place rather than writing a
 *  figure no box stands behind. */
function computedStyleOf(doc, element) {
  if (!element) return null;
  const view = doc?.defaultView ?? (typeof globalThis.getComputedStyle === "function" ? globalThis : null);
  if (!view || typeof view.getComputedStyle !== "function") return null;
  try {
    return view.getComputedStyle(element) ?? null;
  } catch {
    return null;
  }
}

/** One computed length in CSS pixels, or `null` where the style does not carry one -- an absent style, a
 *  `normal` keyword, a value this host reports as something other than a length. */
function computedPx(style, property) {
  const value = Number.parseFloat(style?.[property] ?? "");
  return Number.isFinite(value) ? value : null;
}

/** The gap the deck's own column puts between its panels, as the stylesheet resolved it for this host, or
 *  `null` where that cannot be read. It is needed only to take one panel's own contribution back out of the
 *  deck's content -- a panel's box plus the one gap it stands in -- so a host that cannot answer leaves the
 *  drawer in the measurement rather than taking an assumed gap out of it. */
function paneGapPx(style) {
  return computedPx(style, "rowGap") ?? computedPx(style, "gap");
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

/** One view's printed names, keyed the way the placement pass's own override expects: `node:<id>` for
 *  every node label it placed, `cluster:<id>` for every cluster name it seated. A name the frame could
 *  not place at all is absent -- a dropped name is the plan's own account, not a string to reconcile. */
function printedTextMapOf(presentation) {
  const printed = new Map();
  for (const run of presentation?.labelRuns ?? []) printed.set(`node:${run.nodeId}`, run.text);
  for (const run of presentation?.clusterRuns ?? []) printed.set(`cluster:${run.clusterId}`, run.text);
  return printed;
}

/** The two views' printed names, reconciled: for every node label and cluster name at least one view
 *  printed, the shorter of the two printed strings. Both views start every label from the same
 *  recorded text and shorten it only by cutting characters off its end, so the shorter of two printed
 *  runs is a prefix of the longer one -- and a string the longer view already placed, a fortiori the
 *  shorter one places too. Handed back to each view as its labels' starting text (`planLabels`'s
 *  `textFor`), that makes the two agree character for character: a name one view had room to print in
 *  full and the other had to elide is printed, in both, at the elided length, ending in the same
 *  ellipsis.
 *
 *  `agrees` says the two already printed the same string for every name both of them placed -- the
 *  case in which there is nothing to reconcile and no second pass to run.
 *
 *  Exported because the reconciliation is the page's own promise -- the same name, the same string, in
 *  both views -- and a check of it reconciles with the very rule the page reconciles with. */
export function sharedPrintedTexts(presentation2D, presentation3D) {
  const printed2D = printedTextMapOf(presentation2D);
  const printed3D = printedTextMapOf(presentation3D);
  let agrees = true;
  const texts = new Map();
  for (const [key, text2D] of printed2D) {
    const text3D = printed3D.get(key);
    if (text3D === undefined) {
      texts.set(key, text2D);
      continue;
    }
    if (text3D !== text2D) agrees = false;
    texts.set(key, text2D.length <= text3D.length ? text2D : text3D);
  }
  for (const [key, text3D] of printed3D) {
    if (!printed2D.has(key)) texts.set(key, text3D);
  }
  return { texts, agrees };
}

/** `sharedPrintedTexts` run to its fixed point: the two draws are taken as thunks so the rule can be
 *  re-run over what the frames print *once their neighbours have been shortened*, which one round cannot
 *  see. Forcing a name shorter moves the plates around it, and a frame that held a name at the shared
 *  length can, after its neighbours shrank, be the one frame that now elides below it -- so the printed
 *  maps are reconciled, both frames redrawn from the reconciled starts, and the maps reconciled again,
 *  until the two agree for every name both placed. The rounds settle: each round's starting texts only
 *  ever shrink or hold (both ladders cut characters off the start they are given, never add any), and a
 *  shorter plate seats no worse than a longer one, so a start that failed a round cannot grow back. The
 *  bound is a backstop for the one non-monotone corner -- a name that vanishes from both frames for a
 *  round and returns -- and the rounds that ran are reported so a check can tell a reconciliation from a
 *  pair of frames that already agreed.
 *
 *  The `textFor` handed back is `undefined` exactly when no round ran: the two natural drawings already
 *  agreed, and the painting pass reproduces them by drawing from the recorded texts. After any round it
 *  is the final texts, which the same draws deterministically reproduce -- the presentations they came
 *  from are returned with it, as the very maps the frames will print. */
export function reconcileLabelTexts(draw2D, draw3D) {
  let presentation2D = draw2D(undefined);
  let presentation3D = draw3D(undefined);
  let reconciled = sharedPrintedTexts(presentation2D, presentation3D);
  let rounds = 0;
  const redraw = () => {
    rounds += 1;
    const forced = (kind, id) => reconciled.texts.get(`${kind}:${id}`);
    presentation2D = draw2D(forced);
    presentation3D = draw3D(forced);
    reconciled = sharedPrintedTexts(presentation2D, presentation3D);
  };
  while (!reconciled.agrees && rounds < RECONCILE_ROUNDS) redraw();

  // The backstop used to be the end of the story, and it is not: the corner it bounds -- a name that
  // vanishes from a frame for a round and comes back, or a pair whose names shorten one character at a
  // time -- can leave the loop with the two frames still printing different strings for one node, which is
  // the exact property the whole reconciliation exists for. So the exit is a step of its own: the shorter
  // of the two texts the final pair printed, forced on both frames, and both drawn with it once more.
  //
  // That one draw settles every case the bound was reached by shortening -- the corner the comment above
  // names -- but a pair that has been cutting one character per round can need more, so the same step
  // repeats while the two still disagree, bounded by the longest name the final maps carry: every repeat
  // that still disagrees shortens a name by at least one character, and a name is at least `LABEL_MIN_CHARS`
  // long, so the loop cannot run past the names it is shortening. `rounds` counts every draw that ran, the
  // backstop's own included, so a caller can tell a reconciliation from a pair that already agreed.
  const shrinkLimit = [...reconciled.texts.values()].reduce((longest, text) => Math.max(longest, text.length), 0);
  for (let extra = 0; !reconciled.agrees && extra < shrinkLimit; extra += 1) redraw();

  const textFor = rounds === 0 ? undefined : (kind, id) => reconciled.texts.get(`${kind}:${id}`);
  return { ...reconciled, rounds, textFor, presentation2D, presentation3D };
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
  // The panel deck: the one box every panel below the views lives in. The scaffold this module builds has
  // four root children -- the two views, the deck, and the deck's own scroll marker -- and the deck is what
  // the stylesheet gives the page's second grid row, whose height this module *measures* and writes back
  // (`applyDeckRow`, the `--graph-explorer-deck-row` property). The measurement is of the panels standing
  // with nothing selected, which is the whole of what keeps the views' row still: whatever a panel later
  // says, however tall the drawer a selection opens, the root's own children are the same elements in the
  // same two rows (the marker takes no row of its own -- the stylesheet puts it in the deck's cell) and the
  // drawer is measured out of the row rather than into it, so the deck scrolls its own content rather than
  // asking the rows above it for room.
  const panels = createElement(doc, "div", { className: PANEL_DECK_CLASS });
  // The deck's own scroll marker, built once and kept for the life of the mount: the stylesheet places it
  // in the deck's own grid cell and hides it until a measure finds the deck's content taller than its box.
  const deckMarker = createScrollMarker(doc);
  const drawer = createElement(doc, "div", { className: "graph-explorer-provenance-drawer" });
  const notice = createElement(doc, "div", { className: "graph-explorer-dataset-limit-notice" });
  // The document's own count of what it kept back, said on the page. It is the scene's own
  // `omittedEvidenceCount`, which `engine.mjs` copies from the document's
  // `provenance.omitted_private_evidence_count` and nothing re-derives: the page states the document's
  // number, it does not produce one of its own.
  const omittedEvidence = createElement(doc, "div", { className: OMITTED_EVIDENCE_CLASS });
  const lensControls = createElement(doc, "div", { className: "graph-explorer-lens-controls" });
  const pathControls = createElement(doc, "div", { className: "graph-explorer-path-controls" });
  const expansionControls = createElement(doc, "div", { className: "graph-explorer-expansion-controls" });
  const legend = createElement(doc, "div", { className: LEGEND_CLASS });
  // A document that records no camera preset is a document whose 3D view has no viewpoint to draw from.
  // The notice travels in the deck until the host reports a box, and `ensureFrames` then moves it inside
  // the 3D frame it is the explanation for -- so the panel says why it is empty rather than being blank,
  // and it never occupies a root row of its own. Nothing is built for a document that does record a
  // preset: such a document's scaffold is exactly the one it has always been.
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
  // The pairs the current frame could not separate, and the element stating them. Both are empty for every
  // document whose labels the pass seats clear -- which is every document this page has been given -- and
  // the element is built only when there is something to say, so such a document's scaffold is exactly the
  // one it has always had.
  let labelOverlapNotice = null;
  let labelOverlapPairs = [];
  // The provenance drawer's own scroller and its marker, rebuilt with the drawer's content and both null
  // while the drawer has nothing to show -- a drawer with an empty box is a drawer `:empty` takes out of
  // the layout, and a marker left inside one would be an affordance beside a panel that is not there.
  let drawerScroll = null;
  let drawerMarker = null;
  // Everything `unmount` has to undo, hoisted above the mount body so that the same `unmount` a host calls
  // is also the one the failure path at the end of this function runs -- at any point, including one where
  // no listener was ever attached and the root never reached the container. Each is assigned only once the
  // thing it names exists, and `rootIsMounted` is what keeps the removal honest rather than assumed.
  let resizeTarget = null;
  let onKeyDown = null;
  let onPointerDown = null;
  let onResize = null;
  let onDeckScroll = null;
  let rootIsMounted = false;

  function observe(target) {
    if (resizeObserver && target) resizeObserver.observe(target);
  }

  /** Takes `element` out of whichever of this module's own scaffolding elements is currently holding it.
   *  `appendChild` moves a node in a browser but only appends in a hand-built double, so a notice that
   *  is being moved into a frame is detached from wherever it was first put first. */
  function detach(element) {
    for (const parent of [root, panels, viewFrame2D, viewFrame]) {
      if (!parent || typeof parent.removeChild !== "function") continue;
      if (Array.from(parent.children ?? []).includes(element)) parent.removeChild(element);
    }
  }

  /** Puts one view's sentence in that view's own panel -- inside its frame when the host has one, and at
   *  the head of the panel deck when it does not, which is the first place a reader looks and never a row
   *  of the root's own -- or takes the sentence away when the view has something to draw. Called on every
   *  draw, so a view that becomes drawable (a resize, a different document through a re-mount) stops
   *  saying it is empty as soon as it is not. */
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
    (frame ?? panels).appendChild(element);
  }

  /** States, in the deck, the pairs of labels this frame could not separate -- and only when there is at
   *  least one. A frame whose labels are all seated clear gets no element at all, so the scaffold of a
   *  document without an overlap is exactly the one it has always been, and a frame that only becomes
   *  crowded (a different document, a narrower box) says so on the draw that finds it. The count and the
   *  identities are the plan's own (`planPresentation`'s `overlaps`), copied here so the handle's answer
   *  cannot be mutated by whoever reads it. */
  function setLabelOverlaps(pairs) {
    labelOverlapPairs = Object.freeze(
      pairs.map((pair) =>
        Object.freeze({ view: pair.view, from: Object.freeze({ ...pair.from }), to: Object.freeze({ ...pair.to }) }),
      ),
    );
    if (labelOverlapPairs.length === 0) {
      if (!labelOverlapNotice) return;
      detach(labelOverlapNotice);
      labelOverlapNotice = null;
      return;
    }
    const element = labelOverlapNotice ?? createElement(doc, "div", { className: LABEL_OVERLAP_CLASS });
    element.textContent = labelOverlapSentence(labelOverlapPairs);
    labelOverlapNotice = element;
    detach(element);
    panels.appendChild(element);
  }

  /** Paints both of the page's scroll markers from the boxes as they stand now: the deck's, and -- when a
   *  selection has put one there -- the drawer's. Called at the end of every draw, which is the moment the
   *  panels have just been rewritten and the boxes they were measured in may be stale, and from each box's
   *  own `scroll` event, which is the moment a thumb's place in its bar is stale and nothing else is. Both
   *  answers are the boxes' own (`paintScrollMarker` reads `clientHeight`, `scrollHeight` and `scrollTop`),
   *  so a host that lays the page out differently from what this module expects still gets a marker that
   *  reports what its own stylesheet did. */
  function updateScrollMarkers() {
    paintScrollMarker(deckMarker, panels);
    paintScrollMarker(drawerMarker, drawerScroll);
  }

  /** What the deck carries at rest: the height of every panel it shows with nothing selected, plus the gaps
   *  between them. The box's own `scrollHeight` is the reading, because that is the one figure that says
   *  what the deck's panels actually need rather than what the row happens to give them -- it is the same
   *  number the marker is painted from, so a deck whose content the row holds exactly is a deck with nothing
   *  to mark.
   *
   *  The provenance drawer is the one panel taken back out of it. A selection opens a 438.6px drawer, and a
   *  row measured *with* it would be a row that grew on every selection -- taking its height from the views
   *  above it and re-fitting both frames. Measured without it, the row is what a page with no selection
   *  carries, the drawer is capped by the stylesheet instead, and the deck scrolls and marks the rest. The
   *  drawer's own box and the one gap it stands in are what come out -- a panel is its height plus its gap
   *  in a column, and `display: none` panels (an empty drawer, an empty notice) take no gap at all.
   *
   *  `null` where this host cannot measure: no `scrollHeight`, or a shown drawer whose box the host will not
   *  report. A measurement this module cannot make leaves the row at the stylesheet's own default. */
  function restingDeckHeight() {
    const content = Number(panels.scrollHeight);
    if (!Number.isFinite(content) || content <= 0) return null;
    const drawerBox = drawerScroll === null ? null : reportedBox(drawer);
    if (drawerScroll !== null && !drawerBox) return null;
    if (!drawerBox) return content;
    const gap = paneGapPx(computedStyleOf(doc, panels));
    if (gap === null) return null;
    return Math.max(0, content - drawerBox.height - gap);
  }

  /** The root's own inner height, its chrome -- the grid's gap and both paddings -- and so the room its two
   *  rows are divided out of; `null` where the host reports no height, in which case nothing that follows
   *  from one can be written. The chrome falls back to the stylesheet's own figures only where the host
   *  reports a computed style that answers neither `gap` nor the two paddings. */
  function rootRowsPx() {
    const inner = Number(root.clientHeight);
    if (!Number.isFinite(inner) || inner <= 0) return null;
    const style = computedStyleOf(doc, root);
    const gap = paneGapPx(style);
    const paddingTop = computedPx(style, "paddingTop");
    const paddingBottom = computedPx(style, "paddingBottom");
    const chrome =
      gap === null || paddingTop === null || paddingBottom === null
        ? ROOT_CHROME_FALLBACK_PX
        : gap + paddingTop + paddingBottom;
    return { inner, rows: inner - chrome };
  }

  /** Writes the two figures the stylesheet's grid is sized from: the deck's own row -- the height the deck's
   *  panels carry at rest, bounded by the room the root has left once the views' row keeps its own floor --
   *  and, with it, how tall the views' row came out, which is what the 3D frame derives its width from. The
   *  deck's figure is deliberately not a function of *every* panel: see `restingDeckHeight` for why the
   *  drawer is measured out of it.
   *
   *  Both are written together and only when the box they were measured in changes -- the first draw, and a
   *  draw after the root's own box has changed, which is when the panels re-wrap and the text is a different
   *  height. A *panel* changing height is not that: a selection opens the drawer and takes one control
   *  panel's own hint line with it, and re-reading the deck then would move the row by what the selection
   *  said and re-fit both frames above it, which is the one thing this row exists to prevent. A write that
   *  does not change a figure changes no layout, so the observer this module registers sees nothing and the
   *  page settles. */
  let measuredIn = null;
  function applyDeckRow() {
    if (!root.style || typeof root.style.setProperty !== "function") return;
    const basis = `${Number(root.clientWidth)}x${Number(root.clientHeight)}`;
    if (basis === measuredIn) return;
    const resting = restingDeckHeight();
    if (resting === null) return;
    const room = rootRowsPx();
    const deckRow = room === null ? resting : Math.min(resting, Math.max(MIN_DECK_ROW_PX, room.rows - MIN_VIEW_ROW_PX));
    // Rounded up rather than to the nearest pixel: a row a fraction of a pixel short of the content it was
    // measured from is a deck that overflows by that fraction, which is a scroll marker painted for a
    // rounding error. The extra fraction is the deck's own painted surface and never a panel's room.
    const written = Math.ceil(deckRow);
    root.style.setProperty(DECK_ROW_VARIABLE, `${written}px`);
    if (room !== null) {
      // The views' row is what the root's own rows had left, and the 3D frame derives its width from it --
      // clamped at zero, because a host that gave the deck everything a floor allows has no views' row left
      // to derive anything from and the frame's own ceiling is what bounds it there.
      root.style.setProperty(VIEW_ROW_VARIABLE, `${Math.max(0, Math.ceil(room.rows - written))}px`);
    }
    measuredIn = basis;
  }

  /** Takes this explorer out of `container` and stops every signal it listens to -- the same work whether a
   *  host is finished with the explorer or the mount that built it failed part-way. Callable twice, and
   *  callable from a mount that failed before it attached anything at all. */
  function unmount() {
    if (onKeyDown && typeof root.removeEventListener === "function") root.removeEventListener("keydown", onKeyDown);
    if (onPointerDown && typeof canvas2D.removeEventListener === "function") canvas2D.removeEventListener("pointerdown", onPointerDown);
    if (onDeckScroll && typeof panels.removeEventListener === "function") panels.removeEventListener("scroll", onDeckScroll);
    if (drawerScroll && typeof drawerScroll.removeEventListener === "function") drawerScroll.removeEventListener("scroll", updateScrollMarkers);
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
    // The no-camera notice has been travelling in the deck; the frame it explains now exists, so it moves
    // into that frame and out of the deck, where it would otherwise stand between a reader and the panels.
    if (cameraNotice) {
      detach(cameraNotice);
      viewFrame.appendChild(cameraNotice);
    }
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
    // A scene with no node at all gets the fixed sentence, first in the deck, and every renderer below it
    // draws the bare field with no mark on it: there is no node to draw, no relation whose endpoints both
    // exist, and no label, and none is invented to fill the space.
    const emptyState = scene.nodes.length === 0 ? createElement(doc, "div", { className: EMPTY_STATE_CLASS }) : null;
    if (emptyState) {
      emptyState.textContent = EMPTY_STATE_SENTENCE;
      panels.appendChild(emptyState);
    }

    // The root carries the two views, the deck, and the deck's own scroll marker, and nothing else,
    // whatever the document says: the two rows the stylesheet resolves the page into are these elements'
    // rows, and the marker is a grid item of the deck's own cell rather than a row of its own -- so no
    // document and no interaction can add a root child and re-cut the views' row out from under a reader
    // looking at it.
    root.appendChild(canvas2D);
    root.appendChild(canvas3D);
    root.appendChild(panels);
    // The marker stands after the deck it marks, which is what paints it over the deck's own panels rather
    // than under them.
    root.appendChild(deckMarker.element);
    // The deck carries the panels in reading order: the legend first, so a reader arriving at the page reads
    // what its hues mean without scrolling anything to find it, then the drawer a selection opens, then the
    // sentences, then the three control panels. A host that reports no box yet keeps the no-camera notice
    // at the head of the deck, where the 3D canvas it explains stands directly above it.
    if (cameraNotice) panels.appendChild(cameraNotice);
    panels.appendChild(legend);
    panels.appendChild(drawer);
    panels.appendChild(notice);
    panels.appendChild(omittedEvidence);
    panels.appendChild(lensControls);
    panels.appendChild(pathControls);
    panels.appendChild(expansionControls);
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

    // The scratch canvases the label-reconciliation pass draws on: one 2D canvas and one WebGL canvas the
    // page never shows, never appends and never sizes, each with a renderer of its own kind over it. What
    // that pass needs is each view's placement decision -- which names survived their own frame's ladder --
    // and a placement is answered only by running the very renderer that makes it, never by restating its
    // ladder here where it could drift. Drawing on a canvas nobody holds costs no reader anything: the
    // pixels are written and dropped, and the real canvases below are each painted exactly once per frame.
    const scratchCanvas2D = createElement(doc, "canvas");
    const scratchCanvas3D = createElement(doc, "canvas");
    let renderer2DScratch = null;
    let renderer3DScratch = null;
    try {
      renderer2DScratch = createRenderer2D(scratchCanvas2D);
      renderer3DScratch = createRenderer3D(scratchCanvas3D);
    } catch {
      // A host that cannot open two more contexts keeps the natural labels: reconciliation is a refinement
      // of the page's text, never a load-bearing part of it, so a host that cannot run it still gets the
      // one drawing the renderers themselves make.
      renderer2DScratch = null;
      renderer3DScratch = null;
    }

    /** What every draw should single out, read fresh from the controller's own state: the selected node
     *  and relation, the nodes and relations the last replay walked, and the nodes the last expansion step
     *  opened. Nothing here is invented -- an absent replay or expansion contributes nothing. */
    function deriveEmphasis() {
      return emphasisFromState(controller.state);
    }

    /** The 3D labels, drawn on the transparent layer above the WebGL canvas by the very projection the
     *  WebGL pass just used, so a label sits exactly where its own mark was drawn. The label size is the
     *  mark table's own CSS-pixel size scaled by the ratio the 3D pass reported drawing at, so on a scaled
     *  display a label keeps its physical size instead of shrinking with the backing store.
     *
     *  The layer paints the 3D pass's own presentation, in the same layering the 2D canvas uses: the
     *  clusters' enclosures first, then each label's leader, then every plate, then every glyph. The
     *  plates are what make a 3D label as readable as a 2D one -- this layer is transparent, so a label
     *  drawn straight onto it would be read against whatever the WebGL pass put underneath it. The
     *  enclosures are drawn here rather than in the WebGL pass because they are annotation, not marks: the
     *  WebGL pass draws the scene under one camera and this layer draws what is said about it. */
    /** The font engine the 3D pass sizes its plates with: the label layer's own context, which is the very
     *  context that will paint the glyphs, at the font size it will paint them at. The WebGL pass itself has
     *  no font engine -- it draws points and lines -- so the plate a 3D label sits on is measured here and
     *  handed to the planner. A host with no label layer, or with one whose context cannot measure, gets
     *  `undefined`, and the mark table's own advance-ratio approximation sizes those plates instead, exactly
     *  as it does for the reference rasteriser and the SVG still. */
    function labelLayerMeasureText() {
      const context = labelLayer && typeof labelLayer.getContext === "function" ? labelLayer.getContext("2d") : null;
      if (!context || typeof context.measureText !== "function") return undefined;
      return (text, fontPx) => {
        context.font = `${fontPx}px ${LABEL_FONT_STACK}`;
        return context.measureText(text).width;
      };
    }

    function drawLabelLayer(result3D) {
      if (!labelLayer) return;
      const context = labelLayer.getContext("2d");
      if (!context) return;
      const pixelRatio = result3D.pixelRatio ?? DEFAULT_PIXEL_RATIO;
      labelLayer.width = result3D.viewport.width;
      labelLayer.height = result3D.viewport.height;
      context.clearRect(0, 0, result3D.viewport.width, result3D.viewport.height);
      const presentation = result3D.presentation ?? { labelRuns: result3D.textRuns ?? [], clusterRuns: [], enclosures: [] };
      // Every cluster the 3D projection placed a member of, enclosed -- including a cluster the document
      // left unnamed, which is drawn as the enclosure it is and simply carries no plate of its own.
      for (const enclosure of presentation.enclosures ?? []) {
        context.strokeStyle = enclosure.hue;
        context.lineWidth = enclosure.widthPx;
        context.beginPath();
        context.moveTo(enclosure.box.x, enclosure.box.y);
        context.lineTo(enclosure.box.x + enclosure.box.width, enclosure.box.y);
        context.lineTo(enclosure.box.x + enclosure.box.width, enclosure.box.y + enclosure.box.height);
        context.lineTo(enclosure.box.x, enclosure.box.y + enclosure.box.height);
        context.lineTo(enclosure.box.x, enclosure.box.y);
        context.stroke();
      }
      context.lineWidth = LABEL_LEADER_WIDTH_PX * pixelRatio;
      context.strokeStyle = LABEL_LEADER_HUE;
      for (const run of presentation.labelRuns) {
        if (!run.leader) continue;
        context.beginPath();
        context.moveTo(run.leader.from[0], run.leader.from[1]);
        context.lineTo(run.leader.to[0], run.leader.to[1]);
        context.stroke();
      }
      context.fillStyle = LABEL_PLATE_HUE;
      for (const run of [...presentation.labelRuns, ...presentation.clusterRuns]) {
        context.fillRect(run.plate.x, run.plate.y, run.plate.width, run.plate.height);
      }
      context.font = `${LABEL_FONT_SIZE_PX * pixelRatio}px ${LABEL_FONT_STACK}`;
      context.fillStyle = LABEL_HUE;
      for (const run of presentation.labelRuns) context.fillText(run.text, run.x, run.y);
      for (const run of presentation.clusterRuns) context.fillText(run.text, run.x, run.y);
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
     *  lens's emphasis drives each view's own radii; `lensIds` drives both views under several lenses at
     *  once, which is what a comparison of two lenses draws -- the two of them under one projection in each
     *  view, so a reader can see what the pair jointly marks out and not only what each marks alone. Every
     *  other draw leaves both views at the controller's own active lens. Each view is
     *  sized by the box its own frame reports -- the frame this module never inline-sizes, so a resize
     *  re-measures the host's box rather than a value an earlier draw wrote -- never by the container's
     *  width, which spans both columns.
     *
     *  A pair is drawn in two channels, and the page says which view carries which: both views draw the
     *  two lenses' emphasis together (the radius rule the mark table has always given a pair), and the 2D
     *  view -- the one projection the comparison is carried in -- additionally draws *which* of the two
     *  lenses records each node, as the mark table's three pair hues. The 3D view keeps its kind hues, so
     *  a reader comparing lens A with lens B compares them under the one projection that carries the
     *  comparison, and the lens panel's sentence and the pair's legend group both say which view that is.
     *
     *  Each draw runs as one placement pass and one painting pass. The placement pass runs the same two
     *  renderers over two canvases this module never shows, reads off what each frame would print for every
     *  name, and reconciles the two (`sharedPrintedTexts`); the painting pass then draws each visible view
     *  exactly once, handed the reconciled text where the two frames would have printed different strings
     *  for one name -- so a node's label and a cluster's name are the same string in both views, character
     *  for character, whatever either frame would have done with the name on its own. */
    function drawScenes({ lens2D, lens3D, lensIds } = {}) {
      // The deck's own row is measured before either frame is: the panels' text is laid out by the host's
      // own stylesheet, so a resize re-wraps it and the row that holds it changes with it -- and a frame
      // drawn into a box the row is about to move would be a frame measured against last geometry's page.
      // Writing the row first means the boxes read below are the boxes this draw's page stands on. Only a
      // draw in a box the row was not measured in writes at all -- a selection's own draw leaves it alone.
      applyDeckRow();
      const emphasis = deriveEmphasis();
      const activeLensId = controller.state.activeLensId ?? undefined;
      // The pair a comparison draws: both views are handed both lens ids, and the mark table draws each
      // node at the strongest emphasis either of them records for it. An empty or single-entry list is no
      // combination at all and falls through to the single-lens reading above.
      //
      // A draw that names no lenses of its own keeps the pair the controller already holds rather than
      // dropping back to the first of them: choosing a second lens is what makes the combined reading
      // stand, and selecting a node, stepping a replay or opening a layer must not quietly take it back --
      // the frame a reader is looking at would then be a different reading from the one the lens panel
      // says is chosen. The pair is taken back the way it was made, by pressing one of its two lenses.
      const chosenLensIds = Array.isArray(lensIds) ? lensIds : controller.state.comparisonLensIds ?? [];
      const combinedLensIds = chosenLensIds.length > 1 ? chosenLensIds : undefined;
      // The 2D view's pair channel: which of the two chosen lenses records each node, as one of three
      // hues. Only the 2D view is handed it -- see the comment above.
      const lensPair =
        combinedLensIds === undefined
          ? undefined
          : { primaryLensId: combinedLensIds[0], secondaryLensId: combinedLensIds[1] };

      // A host with frames is a host that has reported a box, so a frame reporting none means the box is
      // gone rather than absent -- a hidden container, a collapsed tab. That view keeps the last frame it
      // drew instead of being handed a size nothing reported: the renderers' own 640x480 is the fallback
      // for a host that has never reported a box (no frames, as in Node), never a stand-in for a box that
      // was there a moment ago. The observer re-measures the instant the box is back. Both passes below
      // ask the same two questions of the same two boxes, so the placement pass answers for a view exactly
      // what the painting pass then draws.
      const layout2D = resolveFrameLayout(viewFrame2D ?? canvas2D);
      const layout3D = resolveFrameLayout(viewFrame ?? canvas3D);
      const draws2D = layout2D !== null || viewFrame2D === null;
      const draws3D = layout3D !== null || viewFrame === null;

      /** The options each view's draw takes, under the emphasis and the pair reading closed over above and
       *  the starting texts `textFor` names (`undefined` draws every label from its own recorded text). */
      const options2D = (textFor) => ({
        activeLensId: combinedLensIds === undefined ? (lens2D ?? activeLensId) : undefined,
        activeLensIds: combinedLensIds,
        emphasis,
        lensPair,
        textFor,
      });
      const options3D = (textFor) => ({
        activeLensId: combinedLensIds === undefined ? (lens3D ?? activeLensId) : undefined,
        activeLensIds: combinedLensIds,
        emphasis,
        measureText: labelLayerMeasureText(),
        textFor,
      });

      // The placement pass: what each frame would print, read off the scratch renderers. It runs under the
      // same guards the painting pass runs under, with the same view each visible view is about to be drawn
      // with, so the ladder it walks is the ladder that frame will walk. A host that could not open the
      // scratch contexts, or a draw one of them cannot make, leaves that side's presentation null -- the
      // reconciliation then has only one witness and changes nothing, and the painting pass below is the
      // whole drawing, exactly as it always was. The reconciliation itself runs to its fixed point
      // (`reconcileLabelTexts`): one round is not enough, because shortening one name's start moves the
      // plates around it, and the frame that held a name at the shared length can be the one that now
      // elides below it. Every round draws on the scratch canvases only -- each visible canvas below is
      // still painted exactly once.
      const scratch2D = draws2D && renderer2DScratch
        ? (textFor) => {
            try {
              return renderer2DScratch.draw(scene, viewFor(layout2D, "2d"), options2D(textFor)).presentation ?? null;
            } catch {
              return null;
            }
          }
        : () => null;
      const scratch3D = draws3D && cameraNotice === null && renderer3DScratch
        ? (textFor) => {
            try {
              return renderer3DScratch.draw(scene, viewFor(layout3D, "3d"), options3D(textFor)).presentation ?? null;
            } catch {
              return null;
            }
          }
        : () => null;
      // A `textFor` that names no key of its own leaves that label at its recorded text, so a name only one
      // view placed -- or one neither did -- is never invented a string here.
      const { textFor } = reconcileLabelTexts(scratch2D, scratch3D);

      // Whether the projection could place the document's own positions at all, read off the top-down
      // projection -- the one view that reads no camera, so an answer of "no" is a fact about the
      // positions and about nothing else. It is what lets the 3D view below tell a camera that cannot see
      // from a set of positions that cannot be seen.
      let positionsArePlaced = true;
      // What each drawn view could not separate, gathered from the paintings that actually reached the
      // page -- not from the scratch passes, which exist to reconcile texts. A view that is not drawn this
      // round contributes nothing, so a 3D frame that goes away (a hidden host, a document with no camera)
      // does not leave its pairs standing on the page behind it.
      const drawnOverlaps = [];
      if (draws2D) {
        applyCssSize(canvas2D, layout2D);
        const result2D = renderer2D.draw(scene, viewFor(layout2D, "2d"), options2D(textFor));
        for (const pair of result2D.presentation?.overlaps ?? []) drawnOverlaps.push({ view: "2d", ...pair });
        const placed2D = finiteScreenPositions(result2D.screenPositions);
        positionsArePlaced = placed2D > 0;
        // A view with nothing in it says why, in the panel itself. A document with no node at all is the
        // empty-state case above and says its own sentence once for the whole explorer.
        setViewNotice("2d", scene.nodes.length > 0 && placed2D === 0 ? EMPTY_VIEW_POSITIONS_SENTENCE : null);
      }
      if (draws3D) {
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
          const result3D = renderer3D.draw(scene, viewFor(layout3D, "3d"), options3D(textFor));
          drawLabelLayer(result3D);
          for (const pair of result3D.presentation?.overlaps ?? []) drawnOverlaps.push({ view: "3d", ...pair });
          const placed3D = finiteScreenPositions(result3D.screenPositions);
          setViewNotice("3d", scene.nodes.length > 0 && placed3D === 0 ? emptyView3DSentence(positionsArePlaced) : null);
        } else {
          setViewNotice("3d", null);
        }
      }
      // The pairs are stated once, after both views have been painted, so the sentence is about the frame a
      // reader is looking at rather than about one view's half of it.
      setLabelOverlaps(drawnOverlaps);
      // The overlap sentence is a panel of the deck like any other, and it may have just been added or taken
      // away: the row is read here too, so a document whose panels have changed is measured on the draw that
      // changed them -- which is what a resize does, and what the first draw of a page whose measurement was
      // not readable yet does. A draw in the box the row was *already* measured in leaves it alone, so a
      // sentence that appears with a selection, like the drawer that appears with one, is the deck's own
      // scroll rather than a new height for the frames above it. Either way there is no loop to run: a write
      // that does not change the row changes no layout, so the observer this module registers sees nothing.
      applyDeckRow();
      // Last, because the panels this draw's callers rewrote are what the deck's box was measured around:
      // the marker reports the state the page is in now, not the one it was in before the draw.
      updateScrollMarkers();
    }

    function renderNotice() {
      notice.textContent = controller.state.datasetLimitNotice ?? "";
    }

    /** The one sentence the page says about what the document kept back. The count is the document's own
     *  -- `scene.omittedEvidenceCount`, which `engine.mjs` copies from
     *  `provenance.omitted_private_evidence_count` -- and the page states it rather than deriving one of its
     *  own: there is nothing in the scene to count, because the whole of what the count names is what the
     *  document did not hand over. A document that reports none gets an empty element, and the stylesheet
     *  takes an empty panel out of the layout altogether, so a count of zero is a page with no such
     *  sentence rather than a page with a sentence about nothing. */
    function renderOmittedEvidence() {
      const count = scene.omittedEvidenceCount;
      if (!Number.isInteger(count) || count <= 0) {
        omittedEvidence.textContent = "";
        return;
      }
      const items = count === 1 ? `${count} private-evidence item` : `${count} private-evidence items`;
      omittedEvidence.textContent =
        `This document reports ${items} omitted: the viewer draws what it was given and never ` +
        `restores what the document kept back.`;
    }

    /** One legend group -- a title and one entry per member -- with each entry's swatch painted in the hue
     *  the mark table gives that member, and, where the member is a node kind, carrying the second kind
     *  channel too. A member with no entry would be a kind or a family a reader could not look up, so the
     *  group is built from the table's own answer for every member present and never from a colour or a
     *  shape this module chose: the swatch's inner marks are `innerMarkForKind`'s own polygons, clipped
     *  into the swatch in the field's own colour, which is exactly how a mark on the canvas carries them. */
    function appendLegendGroup(title, members, hueFor, innerFor = null) {
      if (members.length === 0) return; // a group with no member in this document is left out, never filled with a stand-in.
      const group = createElement(doc, "div", { className: LEGEND_GROUP_CLASS });
      const heading = createElement(doc, "span", { className: LEGEND_TITLE_CLASS });
      heading.textContent = title;
      group.appendChild(heading);
      for (const member of members) {
        const entry = createElement(doc, "span", { className: LEGEND_ENTRY_CLASS });
        const swatch = createElement(doc, "span", { className: LEGEND_SWATCH_CLASS });
        const hue = hueFor(member);
        swatch.style.background = hue;
        // The hue is also carried as the swatch's own title text, so the one thing a reader who cannot see
        // the colour needs -- which member this swatch is -- is stated rather than implied.
        swatch.setAttribute("title", `${member} ${hue}`);
        // The second kind channel, in the swatch: one clipped span per polygon of the member's own glyph,
        // positioned in the swatch the way the glyph's vertices are positioned in a mark -- the swatch's own
        // half-size standing where a mark's radius stands -- and painted in the same field colour a punch is
        // painted in on the canvas. A member this module has no glyph for leaves the swatch a plain square,
        // never a stand-in shape.
        const inner = innerFor === null ? null : innerFor(member);
        for (const polygon of inner?.polygons ?? []) {
          const points = polygon.map(([x, y]) => `${(50 + 50 * x).toFixed(2)}% ${(50 + 50 * y).toFixed(2)}%`).join(", ");
          const punched = createElement(doc, "span", { className: LEGEND_INNER_CLASS });
          punched.style.background = inner.hue;
          punched.style.clipPath = `polygon(${points})`;
          swatch.appendChild(punched);
        }
        const name = createElement(doc, "span", { className: LEGEND_NAME_CLASS });
        name.textContent = member;
        entry.appendChild(swatch);
        entry.appendChild(name);
        group.appendChild(entry);
      }
      legend.appendChild(group);
    }

    /** The legend: which node kinds and which relation families this document's own scene actually draws,
     *  each with the very hue the renderers draw it in. The members are read from the scene (a kind no node
     *  carries and a family no relation belongs to are not listed -- a legend is a statement about this
     *  frame, not a copy of the vocabulary), in the order the scene first carries them, and the hues come
     *  from the one mark table (`hueForKind`, `hueForRelationFamily`), so a swatch that disagrees with a
     *  mark is a disagreement inside the table rather than between the table and the legend. */
    function renderLegend() {
      legend.textContent = "";
      // The clear above emptied the legend, so the pair group a document's own lenses might have added is
      // no longer in it -- the reference is dropped here with the children, never left pointing at one.
      lensPairLegendGroup = null;
      const { kinds, families } = legendMembersOf(scene);
      // A kind's swatch carries both of its channels; a family's carries the one it has -- a relation has
      // no kind and so no second kind channel to show.
      appendLegendGroup("node kinds", kinds, hueForKind, innerMarkForKind);
      appendLegendGroup("relation families", families, hueForRelationFamily);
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
     *  exactly what the controller's result carries and nothing else.
     *
     *  The list goes inside a scroll container of its own, and the panel keeps a scroll marker outside that
     *  container. The panel is the one thing the deck's band cannot hold whole -- a selected node's
     *  definition list is longer than the band the whole column has -- so the stylesheet caps the panel and
     *  this container is what scrolls inside the cap; the marker is the panel's, positioned against the
     *  panel rather than inside the container, so it stands at the panel's edge while the list moves under
     *  it and says at rest that the list continues. A selection the controller does not find leaves all
     *  three of them out, so the panel is empty and the stylesheet's `:empty` rule takes it out of the deck
     *  exactly as it did before. */
    function renderDrawer(result) {
      drawer.textContent = "";
      drawerScroll = null;
      drawerMarker = null;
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
      drawerScroll = createElement(doc, "div", { className: DRAWER_SCROLL_CLASS });
      drawerScroll.appendChild(list);
      if (typeof drawerScroll.addEventListener === "function") drawerScroll.addEventListener("scroll", updateScrollMarkers);
      drawerMarker = createScrollMarker(doc);
      drawer.appendChild(drawerScroll);
      drawer.appendChild(drawerMarker.element);
    }

    // ---------------------------------------------------------------------------------------------
    // The three control panels
    //
    // Each panel is wired to the controller's own methods and to nothing else. Every button names an id
    // this document itself carries -- a lens state, a path, or the node the reader has selected -- so no
    // control can ask a question the document has no answer to, and no id is ever invented to fill a
    // control. The buttons are built once, at mount, and after that only their pressed state and their
    // panel's sentences are rewritten in place. That is not an optimisation: rebuilding a panel would take
    // the button the reader is standing on out of the page, so a keyboard user would lose their place in
    // the tab order at the very moment their activation took effect. A panel with no control to offer is
    // not left blank either: its own label states the fact -- no lens state, no path, no selected node --
    // in words, which is what puts a sentence in every panel of every document.
    // ---------------------------------------------------------------------------------------------

    const lensButtons = new Map();
    const pathButtons = new Map();
    /** Which lens states are chosen, in the order they were chosen: precisely what `compare` is handed. */
    const chosenLensIds = [];
    let lensStatus = null;
    let pathStatus = null;
    let expansionStatus = null;
    let lensResult = null;
    let pathResult = null;
    let expansionResult = null;
    let expandButton = null;
    let collapseButton = null;
    /** The one sentence a refused third lens press leaves on the lens panel until the next press clears it. */
    let lensRefusalNote = null;
    /** The legend group a chosen lens pair carries, held so it can be taken back out by the same module
     *  that put it in. `null` whenever no pair is chosen. */
    let lensPairLegendGroup = null;

    /** A real `<button>`, carrying its own visible label and explicitly typed, so a button can never be a
     *  form's submit button by accident. */
    function createControlButton(label) {
      const button = createElement(doc, "button", { className: CONTROL_BUTTON_CLASS });
      if (typeof button.setAttribute === "function") button.setAttribute("type", "button");
      button.textContent = label;
      return button;
    }

    /** What a panel is for, said in the panel itself. It is the first item of the panel's own row of
     *  controls, so a reader meets the sentence before any button and a panel whose controls are all refused
     *  still says what it is the panel of -- and a panel with nothing to offer says that instead, in the same
     *  place. It shares the row with the buttons rather than taking a line of its own because the row a
     *  panel is given at 1280x800 holds the controls and one line of the panel's own sentence and nothing
     *  more: a caption on a line of its own would push the panel's sentence -- the "says so in words" half of
     *  the panel -- out of the row, and a sentence a reader has to scroll to is not a sentence the panel
     *  speaks. The row is a wrapping one, so a narrow host that cannot hold the caption and the buttons side
     *  by side wraps the caption onto its own line rather than clipping either. */
    function createPanelLabel(text) {
      const element = createElement(doc, "p", { className: CONTROL_LABEL_CLASS });
      element.textContent = text;
      return element;
    }

    /** One row of controls, named for what the row does: the accessible name a reader hears before the
     *  first button of the row. */
    function createControlGroup(accessibleName) {
      const group = createElement(doc, "div", { className: CONTROL_GROUP_CLASS });
      if (typeof group.setAttribute === "function") {
        group.setAttribute("role", "group");
        group.setAttribute("aria-label", accessibleName);
      }
      return group;
    }

    /** The sentence a panel carries: what the panel's own controls did last, or what they have to offer.
     *  Announced when it changes (`role="status"` is a polite live region), because it is the only thing a
     *  reader who cannot see the frame is told about an activation. */
    function createPanelStatus() {
      const element = createElement(doc, "p", { className: CONTROL_STATUS_CLASS });
      if (typeof element.setAttribute === "function") element.setAttribute("role", "status");
      return element;
    }

    /** The other half of a panel's answer: the controller's own result for the last activation this panel
     *  drove, exactly as the controller returned it and nothing this module made of it. The sentence above
     *  says what happened in words, for a reader; this says it in the controller's own field names, for
     *  anything that has to check the page performed the very act the sentence describes -- a host reading
     *  the page, or a check standing in for one. It is empty until a control of this panel is activated, and
     *  the empty string is the honest answer then: no control of this panel has answered yet. The element
     *  takes no room in the panel (`explorer.css` takes it out of flow), so it changes nothing a reader at
     *  the shipped viewport sees or scrolls. */
    function createPanelResult() {
      const element = createElement(doc, "pre", { className: CONTROL_RESULT_CLASS });
      element.textContent = "";
      return element;
    }

    /** Records `result` as the answer `element` now carries. A result that is `null` -- a control that said
     *  what it needed instead of asking the controller anything -- is not recorded: nothing was asked, so
     *  there is no answer to carry, and writing one would be inventing it. */
    function recordResult(element, result) {
      if (element === null || result === undefined || result === null) return;
      element.textContent = JSON.stringify(result);
    }

    /** The node a neighbourhood action applies to: the selected node, or nothing when what is selected is
     *  a relation -- a relation is not a seed, and the controller's own `expand` refuses an id that is not
     *  one of the scene's nodes. Nothing is invented to stand in for it. */
    function selectedNodeId() {
      if (controller.state.selectedRelationId !== null) return null;
      return controller.state.selectedId;
    }

    /** The lens panel: one button per lens state this document records, each labelled with that lens's own
     *  id and carrying its own chosen-ness as `aria-pressed`. An activation applies the comparison at once
     *  -- one lens against none, or two of them side by side -- so a pointer press and a keyboard
     *  activation are one act with one effect and the frame answers immediately. */
    function buildLensPanel() {
      const caption = createPanelLabel(scene.lensStates.length === 0 ? NO_LENS_STATE_SENTENCE : COMPARE_CAPTION);
      if (scene.lensStates.length === 0) {
        lensControls.appendChild(caption);
      } else {
        const group = createControlGroup(COMPARE_CAPTION);
        group.appendChild(caption);
        for (const lensState of scene.lensStates) {
          const button = createControlButton(lensState.lensId);
          if (typeof button.setAttribute === "function") button.setAttribute("aria-pressed", "false");
          button.addEventListener("click", () => toggleLens(lensState.lensId));
          lensButtons.set(lensState.lensId, button);
          group.appendChild(button);
        }
        lensControls.appendChild(group);
      }
      lensStatus = createPanelStatus();
      lensResult = createPanelResult();
      lensControls.appendChild(lensStatus);
      lensControls.appendChild(lensResult);
    }

    /** The replay panel: one button per path this document records, labelled with the path's own
     *  provenance and title -- `CURATED` or `DERIVED` first, as the narration carries it -- and one button
     *  that stops whatever is being replayed. Every path the document carries is listed; none is summarised
     *  away behind a chooser. */
    function buildPathPanel() {
      const caption = createPanelLabel(scene.paths.length === 0 ? NO_PATH_SENTENCE : REPLAY_CAPTION);
      if (scene.paths.length === 0) {
        pathControls.appendChild(caption);
      } else {
        const group = createControlGroup(REPLAY_CAPTION);
        group.appendChild(caption);
        for (const path of scene.paths) {
          const button = createControlButton(`${path.provenance} — ${path.title}`);
          button.addEventListener("click", () => replay(path.id));
          pathButtons.set(path.id, button);
          group.appendChild(button);
        }
        const stop = createControlButton(STOP_REPLAY_LABEL);
        stop.addEventListener("click", () => stopReplay());
        group.appendChild(stop);
        pathControls.appendChild(group);
      }
      pathStatus = createPanelStatus();
      pathResult = createPanelResult();
      pathControls.appendChild(pathStatus);
      pathControls.appendChild(pathResult);
    }

    /** The neighbourhood panel: one button that opens the next recorded layer of the selected node's own
     *  precomputed neighbourhood, and one that closes every layer this session opened for it. Both name
     *  the node they will act on, and both say in words what they need when nothing is selected. */
    function buildExpansionPanel() {
      const group = createControlGroup(EXPANSION_CAPTION);
      group.appendChild(createPanelLabel(EXPANSION_CAPTION));
      expandButton = createControlButton(EXPAND_LABEL);
      collapseButton = createControlButton(COLLAPSE_LABEL);
      expandButton.addEventListener("click", () => activateExpansion());
      collapseButton.addEventListener("click", () => activateCollapse());
      group.appendChild(expandButton);
      group.appendChild(collapseButton);
      expansionControls.appendChild(group);
      expansionStatus = createPanelStatus();
      expansionResult = createPanelResult();
      expansionControls.appendChild(expansionStatus);
      expansionControls.appendChild(expansionResult);
    }

    /** The one sentence the lens panel's status carries, composed from the controller's own chosen pair
     *  rather than from a mode this module decided. The single-lens sentence names a lens that records no
     *  emphasis for any node as exactly that: a lens with no recorded emphasis marks no node, so the frame
     *  it draws is the frame no lens draws, and the panel -- not the frame -- is where that fact belongs.
     *  The pair's sentence names the view that carries the comparison: the 2D view, whose one top-down
     *  projection the three pair hues are read under, while the 3D view keeps drawing the pair's emphasis
     *  together in its own kind hues, as it always has. */
    function lensSentence(chosen) {
      if (chosen.length === 0) return "no lens is chosen: both views are drawn with no lens state active";
      if (chosen.length === 1) {
        const lensState = scene.lensStates.find((candidate) => candidate.lensId === chosen[0]) ?? null;
        if (lensState !== null && Object.keys(lensState.emphasis ?? {}).length === 0) {
          return `toggled: ${chosen[0]} records no emphasis in this document: it marks no node, so both views are drawn exactly as they are with no lens chosen`;
        }
        return `toggled: ${chosen[0]} — both views are drawn under it, against none`;
      }
      return (
        `the pair ${chosen[0]} and ${chosen[1]}: the 2D view carries the comparison, drawing each node it ` +
        `records in that lens's own hue and each node both record in the third; the 3D view draws the two ` +
        `lenses' emphasis together in its own kind hues`
      );
    }

    /** The pair's own legend group: three entries -- the first-chosen lens alone, the second-chosen lens
     *  alone, and a node both of them record -- each swatched in the very hue the 2D view draws that class
     *  of node in (`LENS_PAIR_HUES`). It exists only while a pair is chosen, and is taken back out the
     *  moment the pair is: a key for a channel nothing is drawing is a legend that lies, and the group is
     *  built and removed here rather than hidden, so an empty group is never laid out at all. */
    function renderLensPairLegend(chosen) {
      if (lensPairLegendGroup !== null) {
        if (typeof legend.removeChild === "function") legend.removeChild(lensPairLegendGroup);
        lensPairLegendGroup = null;
      }
      if (chosen.length !== 2) return;
      const group = createElement(doc, "div", { className: LEGEND_GROUP_CLASS });
      const heading = createElement(doc, "span", { className: LEGEND_TITLE_CLASS });
      heading.textContent = "lens pair (2D view)";
      group.appendChild(heading);
      const entries = [
        [`${chosen[0]} alone`, LENS_PAIR_HUES.primary],
        [`${chosen[1]} alone`, LENS_PAIR_HUES.secondary],
        [`both ${chosen[0]} and ${chosen[1]}`, LENS_PAIR_HUES.both],
      ];
      for (const [name, hue] of entries) {
        const entry = createElement(doc, "span", { className: LEGEND_ENTRY_CLASS });
        const swatch = createElement(doc, "span", { className: LEGEND_SWATCH_CLASS });
        swatch.style.background = hue;
        if (typeof swatch.setAttribute === "function") swatch.setAttribute("title", `${name} ${hue}`);
        const label = createElement(doc, "span", { className: LEGEND_NAME_CLASS });
        label.textContent = name;
        entry.appendChild(swatch);
        entry.appendChild(label);
        group.appendChild(entry);
      }
      legend.appendChild(group);
      lensPairLegendGroup = group;
    }

    function syncLensPanel() {
      if (lensStatus === null) return;
      const chosen = controller.state.comparisonLensIds;
      for (const [lensId, button] of lensButtons) {
        if (typeof button.setAttribute === "function") button.setAttribute("aria-pressed", chosen.includes(lensId) ? "true" : "false");
      }
      lensStatus.textContent = lensRefusalNote ?? lensSentence(chosen);
      renderLensPairLegend(chosen);
    }

    /** Adds a lens to the comparison, or takes it out again. A third lens has nothing to offer -- the
     *  comparison is a pair -- so the press is answered with the sentence that says so, and neither of the
     *  two already chosen is silently replaced. */
    function toggleLens(lensId) {
      const chosenAt = chosenLensIds.indexOf(lensId);
      if (chosenAt === -1 && chosenLensIds.length >= 2) {
        lensRefusalNote = TWO_LENSES_CHOSEN_SENTENCE;
        syncLensPanel();
        return;
      }
      lensRefusalNote = null;
      if (chosenAt === -1) chosenLensIds.push(lensId);
      else chosenLensIds.splice(chosenAt, 1);
      compare([...chosenLensIds]);
    }

    function syncPathPanel() {
      if (pathStatus === null) return;
      const replayed = controller.state.lastReplay;
      const path = replayed === null ? null : scene.paths.find((candidate) => candidate.id === replayed.pathId) ?? null;
      pathStatus.textContent =
        path === null
          ? NO_REPLAY_SENTENCE
          : `replaying ${path.provenance} — ${path.title}: ${replayed.nodeIds.length} node(s) and ${replayed.relationIds.length} relation(s) are singled out in the frame`;
    }

    /** The neighbourhood panel, brought up to date with whatever is selected and however many of that
     *  node's recorded layers this session has opened. The buttons are named for the node they will act on,
     *  so the label itself says what a press would do; a node this document records no neighbourhood for
     *  says exactly that, and pressing the button is what states it in the dataset-limit notice. */
    function syncExpansionPanel() {
      if (expansionStatus === null) return;
      const selectedId = selectedNodeId();
      expandButton.textContent = selectedId === null ? EXPAND_LABEL : `expand ${selectedId}`;
      collapseButton.textContent = selectedId === null ? COLLAPSE_LABEL : `collapse ${selectedId}`;
      if (selectedId === null) {
        expansionStatus.textContent = NO_SELECTED_NODE_SENTENCE;
        return;
      }
      const layers = scene.clusters.expansions.get(selectedId) ?? [];
      const opened = controller.state.expandedLayerBySeed.get(selectedId) ?? 0;
      expansionStatus.textContent =
        layers.length === 0
          ? `this document records no neighbourhood for ${selectedId}`
          : `${selectedId}: ${opened} of ${layers.length} recorded layers open`;
    }

    function buildControls() {
      buildLensPanel();
      buildPathPanel();
      buildExpansionPanel();
    }

    function syncControls() {
      syncLensPanel();
      syncPathPanel();
      syncExpansionPanel();
    }

    /** Expands the selected node's neighbourhood, or says what it needs instead. A press with nothing
     *  selected is not a call into the controller with a null seed: it is the panel saying, in words, that
     *  a node has to be picked first. */
    function activateExpansion() {
      const seedId = selectedNodeId();
      if (seedId === null) {
        expansionStatus.textContent = NO_SELECTED_NODE_SENTENCE;
        return null;
      }
      return expand(seedId);
    }

    /** Closes every layer this session opened for the selected node. Like the expand button, it says what
     *  it needs rather than asking the controller about a node that is not selected. */
    function activateCollapse() {
      const seedId = selectedNodeId();
      if (seedId === null) {
        expansionStatus.textContent = NO_SELECTED_NODE_SENTENCE;
        return null;
      }
      return collapse(seedId);
    }

    buildControls();
    syncControls();
    // Built once, both of them: what a legend names and what the document reports omitting are properties
    // of the document, which no selection, replay or expansion changes. They are built *before* the first
    // draw rather than after it because they are panels of the deck, and the deck's own row -- the row the
    // views are drawn against -- is the height of the panels standing when the draw runs: a legend appended
    // after it would be a legend the first draw measured no room for.
    renderLegend();
    renderOmittedEvidence();
    drawScenes();
    renderNotice();
    // The two panels above are the last of the deck's furniture to be built, and they are what the deck's
    // own box reading was missing: the marker is painted once here so the page a reader arrives at is
    // marked, rather than only the pages a later draw or resize produces.
    updateScrollMarkers();

    function select(id) {
      const result = controller.select(id);
      renderNotice();
      renderDrawer(result);
      syncExpansionPanel();
      drawScenes();
      return result;
    }

    function selectRelation(id) {
      const result = controller.selectRelation(id);
      renderNotice();
      renderDrawer(result);
      // A relation is not a seed: the neighbourhood panel says a node is what it needs rather than asking
      // the controller to expand an id it would refuse.
      syncExpansionPanel();
      drawScenes();
      return result;
    }

    function expand(seedId) {
      const result = controller.expand(seedId);
      recordResult(expansionResult, result);
      renderNotice();
      syncExpansionPanel();
      drawScenes();
      return result;
    }

    /** The other half of `expand`: every layer this session opened for `seedId` is closed again, so the
     *  frame goes back to the one it drew before the first step. Nothing about the document changes -- the
     *  layers are precomputed and stay precomputed, and a closed seed is as expandable as it ever was. */
    function collapse(seedId) {
      const result = controller.collapse(seedId);
      recordResult(expansionResult, result);
      renderNotice();
      syncExpansionPanel();
      drawScenes();
      return result;
    }

    function replay(pathId) {
      const result = controller.replay(pathId, { reducedMotion });
      recordResult(pathResult, result);
      syncPathPanel();
      drawScenes();
      return result;
    }

    /** Stops whatever path is being replayed: the path's own nodes and relations stop being emphasised and
     *  the frame goes back to the one it drew before the replay. The paths themselves are untouched and
     *  every one of them stays replayable. */
    function stopReplay() {
      const result = controller.stopReplay();
      recordResult(pathResult, result);
      syncPathPanel();
      drawScenes();
      return result;
    }

    function compare(ids) {
      const result = controller.compare(ids);
      recordResult(lensResult, result);
      syncLensPanel();
      if (result.mode === "toggled") {
        drawScenes();
      } else {
        // Two lenses compared: both views draw the emphasis of the two of them together, so the reader sees
        // what the pair jointly marks out. Each view still draws it through its own projection -- the
        // comparison is of two lenses, not of two cameras.
        drawScenes({ lensIds: [result.primaryLensId, result.secondaryLensId] });
      }
      return result;
    }

    /** Whether a key event was aimed at a control rather than at the frame. The controls sit inside the
     *  root, and a `keydown` on a focused button bubbles up to the root's own listener: an Enter that has
     *  just activated a button would otherwise also run the frame's Enter-to-expand, so one keystroke would
     *  do two things. A control that has focus handles its own keys; the frame's arrow-key walk and its
     *  Enter-to-expand are what is left when the event came from the frame or from anything that is not a
     *  control. */
    function aimedAtAControl(event) {
      let element = event?.target ?? null;
      while (element && element !== root) {
        const tag = typeof element.tagName === "string" ? element.tagName.toLowerCase() : null;
        if (tag !== null && CONTROL_TAGS.has(tag)) return true;
        element = element.parentNode ?? null;
      }
      return false;
    }

    function handleKeyDown(event) {
      if (aimedAtAControl(event)) return;
      const sortedIds = [...scene.nodes.map((node) => node.id)].sort();
      if (sortedIds.length === 0) return;
      const currentIndex = controller.state.selectedId === null ? -1 : sortedIds.indexOf(controller.state.selectedId);
      if (event.key === "ArrowRight") {
        select(sortedIds[(currentIndex + 1 + sortedIds.length) % sortedIds.length]);
      } else if (event.key === "ArrowLeft") {
        select(sortedIds[(currentIndex - 1 + sortedIds.length) % sortedIds.length]);
      } else if (event.key === "Enter") {
        // Enter opens the selected *node*'s neighbourhood, which is the same seed the expansion panel's own
        // button uses -- `selectedNodeId`, never the raw selection: a selected relation is not a seed, and
        // an Enter that reached `expand` with a relation's id would have the controller refuse a request the
        // frame should never have made, in the notice, about an id no neighbourhood belongs to.
        const seedId = selectedNodeId();
        if (seedId !== null) expand(seedId);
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
    // A box a reader scrolls repaints its own marker: nothing about how tall the box is or how much it
    // holds changes while a reader scrolls it, but where the thumb sits in the bar does, and a thumb that
    // only moved on the next draw would report a scroll the reader finished some time ago. The drawer's
    // container is not wired here because it does not exist yet -- `renderDrawer` attaches the same
    // handler to each one it builds, and `unmount` takes it off the one standing when it is called.
    if (typeof panels.addEventListener === "function") {
      onDeckScroll = updateScrollMarkers;
      panels.addEventListener("scroll", onDeckScroll);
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

    // The panels above are wired to exactly these capabilities, and a host gets the same set: every action
    // the page can take, and the one that undoes it where an action can be undone (`collapse` for `expand`,
    // `stopReplay` for `replay`), so a host driving the explorer programmatically can take back what it did
    // rather than only add to it. The controller's own state travels with them, so a host can read what the
    // explorer currently shows -- what is selected, what is being replayed, which lenses are compared --
    // rather than having to remember the answers to the calls it made.
    //
    // `labelOverlaps` travels with them for the same reason, and it is the one answer that is the *plan's*
    // rather than the controller's: every pair of labels the current frame could not separate, as
    // `{view, from: {kind, id}, to: {kind, id}}` in the document's own ids, in the order the plan placed
    // them. A frame with room for every name it carries answers with an empty list. A host can then check
    // the one clause a drawn overlap cannot be read off a canvas for, and the page states the same list in
    // its own sentence.
    return {
      state: controller.state,
      unmount,
      select,
      selectRelation,
      expand,
      collapse,
      replay,
      stopReplay,
      compare,
      labelOverlaps: () => labelOverlapPairs,
    };
  } catch (error) {
    unmount();
    throw error;
  }
}
