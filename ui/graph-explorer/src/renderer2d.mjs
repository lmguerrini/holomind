/** The Canvas2D renderer: draws the same scene model the WebGL2 renderer and the reference rasteriser
 *  draw, through the same projection math (`scene-projection.mjs`), the same mark table (`marks.mjs`) and
 *  the same hit-testing rule (`hit-testing.mjs`). It only ever runs where a real `CanvasRenderingContext2D`
 *  exists -- a browser, or a host that hands it one -- and refuses, rather than silently doing nothing,
 *  when it does not. It holds no colour or radius of its own: every one of them comes from the mark
 *  table, so a tint or a radius that changes there changes here too. The mark table's constants are CSS
 *  pixels; where the backing store was scaled by a device pixel ratio (`view.pixelRatio`), every one of
 *  them is multiplied into device pixels before it is drawn, so a mark keeps its physical size relative
 *  to the layout instead of shrinking with the ratio. */

import { EMPTY_EMPHASIS, INNER_MARK_HUE, LABEL_FONT_SIZE_PX, LABEL_FONT_STACK, LABEL_HUE, LABEL_LEADER_HUE, LABEL_LEADER_WIDTH_PX, LABEL_PLATE_HUE, BACKGROUND_HUE, markForNode, nodeIsEmphasised, pixelRatioOf, relationIsEmphasised, strokeForRelation } from "./marks.mjs";
import { planPresentation } from "./labels.mjs";
import { projectSceneToScreen } from "./scene-projection.mjs";
import { pickNode } from "./hit-testing.mjs";

/** Wraps one `<canvas>` element (or any host object exposing the same `getContext("2d")` surface) as a
 *  renderer of the scene model. `draw` is idempotent and reduced-motion-safe: called twice with the same
 *  scene, view and emphasis it paints the same frame both times, since it never carries state between
 *  calls beyond what `draw` itself just computed. */
export function createRenderer2D(canvas) {
  if (!canvas || typeof canvas.getContext !== "function") {
    throw new Error("createRenderer2D requires a canvas-like host with getContext('2d')");
  }
  const context = canvas.getContext("2d");
  if (!context) throw new Error("createRenderer2D could not obtain a 2D rendering context from the given canvas");

  let lastDraw = null;

  /** The width this context's own font engine gives a text at `fontPx`, or `undefined` for a host whose
   *  context cannot measure -- the tests' scripted doubles, a canvas without a font engine. The plate a
   *  label is drawn on is then sized from the very engine that paints its glyphs, so a plate is never
   *  narrower than the ink inside it; a host without one keeps the mark table's advance-ratio
   *  approximation, which is what the reference rasteriser and the SVG still size their plates with. */
  const measureText =
    typeof context.measureText === "function"
      ? (text, fontPx) => {
          context.font = `${fontPx}px ${LABEL_FONT_STACK}`;
          return context.measureText(text).width;
        }
      : undefined;

  function draw(scene, view = {}, options = {}) {
    const { screenPositions, viewport } = projectSceneToScreen(scene, { ...view, mode: "2d" });
    canvas.width = viewport.width;
    canvas.height = viewport.height;

    const emphasis = options.emphasis ?? EMPTY_EMPHASIS;
    const activeLensId = options.activeLensId;
    // The combined reading: several lenses drawn at once, which is what a comparison of two of them means
    // here. Read straight through to the mark table, which is the one place the combination is defined.
    const activeLensIds = options.activeLensIds;
    // The pair channel: two compared lenses told apart *by hue* in this view, which is the view the
    // comparison is carried in -- the 3D view draws the pair the way it always has, in the kind hues, so a
    // reader comparing lens A with lens B compares them under this one projection. `undefined` leaves the
    // kind channel as it was, for every draw a pair is not chosen in.
    const lensPair = options.lensPair;
    // A starting text for each label, where the caller has already seen what both views print of it and
    // wants the two to agree (see `planLabels`). `undefined` draws every label from its own recorded text.
    const textFor = options.textFor;
    // The ratio this backing store was scaled by: every constant the mark table gives is CSS pixels, so
    // each one is multiplied into the device pixels actually drawn here -- on a 2x display a 6px disc
    // covers 12 device pixels, its physical size relative to the layout, not half of it.
    const pixelRatio = pixelRatioOf(view);

    context.fillStyle = BACKGROUND_HUE;
    context.fillRect(0, 0, viewport.width, viewport.height);

    // Every mark this frame will draw, and the radius each is drawn at -- computed before anything is
    // painted, because the label placement pass measures its plates and its candidate positions against
    // exactly the discs a reader is about to see, emphasis-driven radius and all.
    const radiusById = new Map();
    const drawnNodes = [];
    for (const node of scene.nodes) {
      const position = screenPositions.get(node.id);
      if (!position) continue; // a node the projection left undrawn (behind a perspective camera, say) is never drawn here either.
      const mark = markForNode(node, {
        activeLensId,
        activeLensIds,
        selected: emphasis.selectedId === node.id,
        emphasised: nodeIsEmphasised(emphasis, node.id),
        lensPair,
      });
      radiusById.set(node.id, mark.radius * pixelRatio);
      drawnNodes.push({ node, position, mark });
    }
    // The one placement pass: where each label goes, on what plate, with what leader, and what the
    // document's own clusters enclose. Computed here, from the positions and radii above, and drawn below
    // -- so the label a reader sees is the label this data describes.
    const presentation = planPresentation(scene, { screenPositions, radiusById, viewport, pixelRatio, measureText, textFor });

    const drawnEdgeEndpoints = new Map();
    for (const edge of scene.edges) {
      const from = screenPositions.get(edge.source);
      const to = screenPositions.get(edge.target);
      if (!from || !to) continue;
      // `familyHue` is the reader-facing half of the family channel: this view draws each relation in its
      // own family's hue, so a family is recoverable from the frame a reader is looking at. The mark
      // table's own default stays the shared plain stroke, which is what the reference rasteriser -- and
      // the frozen check that reads it -- keep drawing (see `RELATION_HUE_BY_FAMILY`).
      const stroke = strokeForRelation(edge, { emphasised: relationIsEmphasised(emphasis, edge.id), familyHue: true });
      context.strokeStyle = stroke.hue;
      context.lineWidth = stroke.width * pixelRatio;
      context.beginPath();
      context.moveTo(from[0], from[1]);
      context.lineTo(to[0], to[1]);
      context.stroke();
      drawnEdgeEndpoints.set(edge.id, [from, to]);
    }

    // The enclosures go down before the marks: an outline is a statement about which marks are inside it,
    // and an outline drawn over a mark would hide the very thing it is grouping.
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

    for (const { position, mark } of drawnNodes) {
      if (mark.ring) {
        context.strokeStyle = mark.ring.hue;
        context.lineWidth = mark.ring.width * pixelRatio;
        context.beginPath();
        context.arc(position[0], position[1], (mark.radius + mark.ring.width / 2) * pixelRatio, 0, 2 * Math.PI);
        context.stroke();
      }
      context.fillStyle = mark.hue;
      context.beginPath();
      context.arc(position[0], position[1], mark.radius * pixelRatio, 0, 2 * Math.PI);
      context.fill();
    }

    // The second kind channel: the kind's own inner mark, punched through its disc in the field's own
    // colour. One pass of its own, after every disc, so a neighbour drawn later can never paint over it --
    // the same reason the rings have a pass of their own above. The vertices are the mark table's, scaled
    // by the radius this frame drew the disc at (the lens-emphasis radius, times the ratio the backing
    // store was scaled by), so the glyph is the same glyph in every renderer at every size.
    context.fillStyle = INNER_MARK_HUE;
    for (const { position, mark } of drawnNodes) {
      if (!mark.inner) continue;
      const scale = mark.radius * pixelRatio;
      for (const polygon of mark.inner.polygons) {
        context.beginPath();
        polygon.forEach(([x, y], index) => {
          const point = [position[0] + x * scale, position[1] + y * scale];
          if (index === 0) context.moveTo(point[0], point[1]);
          else context.lineTo(point[0], point[1]);
        });
        // No `closePath` before the fill: `fill` closes every open subpath itself, and a host that hands
        // this renderer a context without `closePath` -- the tests' scripted doubles do -- would otherwise
        // throw on a mark whose kind carries an inner mark.
        context.fill();
      }
    }

    // The label ink, in three passes so the layering is a fact about the code rather than about the order
    // the placement pass happened to return: every leader first, then every plate, then every glyph. A
    // plate can therefore never be drawn over by another label's leader, and a glyph never sits under a
    // plate but its own.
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
    const textRuns = [];
    for (const run of presentation.labelRuns) {
      context.fillText(run.text, run.x, run.y);
      textRuns.push({ nodeId: run.nodeId, text: run.text, x: run.x, y: run.y });
    }
    for (const run of presentation.clusterRuns) {
      context.fillText(run.text, run.x, run.y);
      textRuns.push({ clusterId: run.clusterId, text: run.text, x: run.x, y: run.y });
    }

    lastDraw = { scene, screenPositions, radiusById, drawnEdgeEndpoints, textRuns };
    return { viewport, screenPositions, radiusById, textRuns, presentation };
  }

  function pick(x, y) {
    if (!lastDraw) return null;
    return pickNode(
      lastDraw.scene.nodes.map((node) => node.id),
      lastDraw.screenPositions,
      lastDraw.radiusById,
      x,
      y,
    );
  }

  function endpointsOf(edgeId) {
    if (!lastDraw) return null;
    return lastDraw.drawnEdgeEndpoints.get(edgeId) ?? null;
  }

  return { draw, pick, endpointsOf };
}
