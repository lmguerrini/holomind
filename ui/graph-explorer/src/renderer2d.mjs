/** The Canvas2D renderer: draws the same scene model the WebGL2 renderer and the reference rasteriser
 *  draw, through the same projection math (`scene-projection.mjs`), the same mark table (`marks.mjs`) and
 *  the same hit-testing rule (`hit-testing.mjs`). It only ever runs where a real `CanvasRenderingContext2D`
 *  exists -- a browser, or a host that hands it one -- and refuses, rather than silently doing nothing,
 *  when it does not. It holds no colour or radius of its own: every one of them comes from the mark
 *  table, so a tint or a radius that changes there changes here too. The mark table's constants are CSS
 *  pixels; where the backing store was scaled by a device pixel ratio (`view.pixelRatio`), every one of
 *  them is multiplied into device pixels before it is drawn, so a mark keeps its physical size relative
 *  to the layout instead of shrinking with the ratio. */

import { EMPTY_EMPHASIS, LABEL_FONT_SIZE_PX, LABEL_FONT_STACK, LABEL_HUE, BACKGROUND_HUE, labelAnchorFor, labelTextFor, markForNode, nodeIsEmphasised, pixelRatioOf, relationIsEmphasised, strokeForRelation } from "./marks.mjs";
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

  function draw(scene, view = {}, options = {}) {
    const { screenPositions, viewport } = projectSceneToScreen(scene, { ...view, mode: "2d" });
    canvas.width = viewport.width;
    canvas.height = viewport.height;

    const emphasis = options.emphasis ?? EMPTY_EMPHASIS;
    const activeLensId = options.activeLensId;
    // The ratio this backing store was scaled by: every constant the mark table gives is CSS pixels, so
    // each one is multiplied into the device pixels actually drawn here -- on a 2x display a 6px disc
    // covers 12 device pixels, its physical size relative to the layout, not half of it.
    const pixelRatio = pixelRatioOf(view);

    context.fillStyle = BACKGROUND_HUE;
    context.fillRect(0, 0, viewport.width, viewport.height);

    const drawnEdgeEndpoints = new Map();
    for (const edge of scene.edges) {
      const from = screenPositions.get(edge.source);
      const to = screenPositions.get(edge.target);
      if (!from || !to) continue;
      const stroke = strokeForRelation(edge, { emphasised: relationIsEmphasised(emphasis, edge.id) });
      context.strokeStyle = stroke.hue;
      context.lineWidth = stroke.width * pixelRatio;
      context.beginPath();
      context.moveTo(from[0], from[1]);
      context.lineTo(to[0], to[1]);
      context.stroke();
      drawnEdgeEndpoints.set(edge.id, [from, to]);
    }

    const radiusById = new Map();
    const drawnNodes = [];
    for (const node of scene.nodes) {
      const position = screenPositions.get(node.id);
      if (!position) continue; // a node the projection left undrawn (behind a perspective camera, say) is never drawn here either.
      const mark = markForNode(node, {
        activeLensId,
        selected: emphasis.selectedId === node.id,
        emphasised: nodeIsEmphasised(emphasis, node.id),
      });
      radiusById.set(node.id, mark.radius * pixelRatio);
      drawnNodes.push({ node, position, mark });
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

    context.font = `${LABEL_FONT_SIZE_PX * pixelRatio}px ${LABEL_FONT_STACK}`;
    context.fillStyle = LABEL_HUE;
    const textRuns = [];
    for (const { node, position, mark } of drawnNodes) {
      const text = labelTextFor(node);
      if (text.length === 0) continue; // a node the scene carries with no label gets no label; none is derived.
      const [x, y] = labelAnchorFor(mark, position, pixelRatio);
      context.fillText(text, x, y);
      textRuns.push({ nodeId: node.id, text, x, y });
    }

    lastDraw = { scene, screenPositions, radiusById, drawnEdgeEndpoints, textRuns };
    return { viewport, screenPositions, radiusById, textRuns };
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
