/** The one viewport fit the four renderers apply to a projected scene, and the measurement of how much of
 *  the frame a projection actually fills.
 *
 *  The projection module (`scene-projection.mjs`, frozen) hands back screen positions that are complete
 *  but not framed: the top-down orthographic path fits them to the frame with the projection's own fixed
 *  48px padding, the perspective path projects into the normalized device cube and stops, and the
 *  orthographic-camera path fits the camera-space extent to the frame with that same fixed padding. All
 *  three leave the framing the caller can afford unread -- the padding is a constant, so a large frame is
 *  drawn small and a perspective projection is not framed at all. The cost is measured: at a 620x420 frame
 *  the 2D view filled 84.5% x 77.1% of it while the 3D view filled 40.0% x 47.8% -- the same document,
 *  drawn at half the size because one projection was framed and the other was not.
 *
 *  What this module does is deliberately the smallest thing that fixes that. The 2D path's own fit --
 *  inside the frozen projection module -- fits each axis independently to its padded frame, a per-axis
 *  fit, which is why a 2D drawing fills both axes whatever the cloud's aspect; this fit is uniform
 *  instead: one scale, the smaller of the two the frame can afford, on both axes alike, plus a
 *  translation to centre the result in the frame. The two rules are different on purpose -- the 2D
 *  drawing is a top-down map whose axes are the page's own, while the 3D drawing is a camera's view, and
 *  a per-axis stretch would change the shape that camera sees -- and the uniform fit's guarantee is on
 *  the dimension that limits it. It is a change of *framing*, never of viewpoint. The camera preset is the
 *  document's own and is read, not moved: no position is recomputed, no camera is invented, the scene model
 *  is untouched, and two nodes that project to the same point still project to the same point afterwards.
 *  The transform is one scale and one translation applied to every point alike, so every relation the
 *  projection drew still joins the same nodes, every family is still recoverable from the geometry, and the
 *  identity a frozen acceptance check compares across projections is unchanged by it.
 *
 *  An empty or degenerate projection is returned exactly as it came in: a scene the camera sees nothing of
 *  has nothing to fit, and a fit that scaled an empty point set by a division by zero would turn "nothing
 *  is drawn" into "something is drawn at a NaN" -- the empty-view notices depend on the difference. */

/** The fraction of the frame's *drawing* dimension left as margin on each side. Eight percent leaves the
 *  projected scene filling roughly 84% of that dimension: comfortably over the 80% the capability asks
 *  for, with enough edge left that a mark on the boundary is not flush against the frame. */
export const VIEWPORT_FIT_MARGIN_FRACTION = 0.08;

/** The dimension the margin above is a fraction of: the smaller of the frame's own two dimensions and the
 *  height the projection's own proportion asks for at the frame's width.
 *
 *  Those two are the same number for any frame no taller than the shape the cloud is drawn in -- the
 *  shipped 1280x800 frame is 1.63:1 against a cloud 1.62:1, so the frame's height is already the smaller
 *  of the two and this rule changes nothing there. They differ for a frame that letterboxes: at 1400x1400
 *  the 3D frame grew past the cloud's proportion to spend the page's released height, and measuring the
 *  margin by that frame's own smaller dimension would spend 8% of 795px -- 64px a side -- on a letterbox
 *  that is already 240px deep, shrinking the drawing for a margin it does not need. Measured by the height
 *  the cloud's proportion asks for instead, the margin stays 8% of the drawing in both cases: the frame's
 *  extra height goes into the letterbox, which is what the letterbox is for, and never into shrinking what
 *  is drawn. A degenerate span (all points on one line) falls back to the frame's own smaller dimension,
 *  which is the only dimension such a projection has.
 *
 *  Exported because it is half of the fit's own rule rather than a detail of it: a check of where the fit
 *  leaves the scene needs the margin the fit used, and reading that margin off the frame's own smaller
 *  dimension -- as every caller could before -- would be reading a number the fit no longer uses on a frame
 *  that letterboxes. */
export function fitMarginReference(viewport, spanX, spanY) {
  const byProportion = spanX > 0 && spanY > 0 ? (viewport.width * spanY) / spanX : Infinity;
  return Math.min(viewport.width, viewport.height, byProportion);
}

/** The scale and offset a projection is framed by: `x' = x * scale + offsetX`, the same `scale` on both
 *  axes, so the framing can never shear, rotate or stretch what the camera projected. */
function fitTransform(bounds, viewport, marginFraction) {
  const { minX, minY, maxX, maxY } = bounds;
  const spanX = maxX - minX;
  const spanY = maxY - minY;
  const margin = marginFraction * fitMarginReference(viewport, spanX, spanY);
  const usableWidth = viewport.width - 2 * margin;
  const usableHeight = viewport.height - 2 * margin;
  if (!(usableWidth > 0) || !(usableHeight > 0)) return null;
  const scaleX = spanX > 0 ? usableWidth / spanX : Infinity;
  const scaleY = spanY > 0 ? usableHeight / spanY : Infinity;
  const scale = Math.min(scaleX, scaleY);
  if (!Number.isFinite(scale)) return null; // a single point, or none: nothing to frame.
  return {
    scale,
    offsetX: (viewport.width - spanX * scale) / 2 - minX * scale,
    offsetY: (viewport.height - spanY * scale) / 2 - minY * scale,
  };
}

/** The bounds of a projection's own finite points, or `null` when it has none. A projection that lost a
 *  point to the near plane (a non-finite coordinate) is measured by the points it did keep, which are the
 *  points it will draw. */
export function projectedBoundsOf(screenPositions, viewport = null) {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  let count = 0;
  const points = screenPositions instanceof Map ? screenPositions.values() : Object.values(screenPositions ?? {});
  for (const position of points) {
    const x = position?.[0];
    const y = position?.[1];
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x);
    maxY = Math.max(maxY, y);
    count += 1;
  }
  if (count === 0) return null;
  return { minX, minY, maxX, maxY, count, viewport };
}

/** A projection's own screen positions, framed into `viewport` by the uniform fit this module owns -- one
 *  scale on both axes, unlike the 2D view's own per-axis fit inside the frozen projection module. The map
 *  is copied, never mutated: a caller that wants the unframed projection still has it.
 *  Points that are not finite are carried through unchanged rather than dropped, so the set of nodes a
 *  renderer thinks it drew is the projection's own answer and not this module's. */
export function fitProjectedToViewport(screenPositions, viewport, options = {}) {
  const marginFraction =
    typeof options.marginFraction === "number" && Number.isFinite(options.marginFraction)
      ? options.marginFraction
      : VIEWPORT_FIT_MARGIN_FRACTION;
  const copy = new Map();
  if (!(screenPositions instanceof Map)) return copy;
  const bounds = projectedBoundsOf(screenPositions, viewport);
  const transform = bounds && viewport ? fitTransform(bounds, viewport, marginFraction) : null;
  for (const [id, position] of screenPositions) {
    if (!transform || !Number.isFinite(position?.[0]) || !Number.isFinite(position?.[1])) {
      copy.set(id, position);
      continue;
    }
    copy.set(id, [position[0] * transform.scale + transform.offsetX, position[1] * transform.scale + transform.offsetY]);
  }
  return copy;
}

/** How much of the frame a projection fills in each dimension, as a fraction of that dimension, and the
 *  one the capability's own threshold is stated in: the fraction of **the dimension that limits the fit**.
 *
 *  That dimension is the one the fit's own scale is set by -- the dimension for which the projection's
 *  extent comes closest to the room the frame has for it once the margin is taken out (`roomFor` below),
 *  and which therefore ends up carrying the most of the drawing once the fit has been applied. It is
 *  reported this way, rather than as the smaller of the two fractions, because the other dimension's
 *  fraction is a fact about the projection's own aspect ratio against the frame's and not about the
 *  framing: a perspective projection is nearly square in a 3:2 frame, so its width fraction is small
 *  however well the scene is framed, and a measurement that read the smaller of the two would call a
 *  perfectly framed scene a badly framed one. The 2D view the capability names as the reference -- 84.5%
 *  x 77.1% at the 620x420 frame above -- is itself below 80% in its smaller dimension, which is the same
 *  arithmetic: what the fit can guarantee is that the dimension it is limited by reaches
 *  `1 - 2 * VIEWPORT_FIT_MARGIN_FRACTION` of its own frame, and that is the number reported here.
 *
 *  Measured on the drawn marks' own extents, so a scene whose marks all sit in the middle of the frame
 *  reads as the small number it is, and on the projection the caller hands in -- so the same call before
 *  the fit and after it is exactly the before-and-after of the fix. A projection with no finite points
 *  fills nothing and reports zeros. */
export function frameUsageOf(screenPositions, viewport, options = {}) {
  const bounds = projectedBoundsOf(screenPositions);
  if (!bounds || !viewport) return { widthFraction: 0, heightFraction: 0, limitingDimension: null, limitingFraction: 0 };
  const widthFraction = viewport.width > 0 ? (bounds.maxX - bounds.minX) / viewport.width : 0;
  const heightFraction = viewport.height > 0 ? (bounds.maxY - bounds.minY) / viewport.height : 0;
  const marginFraction =
    typeof options.marginFraction === "number" && Number.isFinite(options.marginFraction)
      ? options.marginFraction
      : VIEWPORT_FIT_MARGIN_FRACTION;
  // The room each dimension has for the projection's own extent, both margins taken out of both
  // dimensions alike (the fit's own margin rule, margin reference included): the smaller of the two is the
  // dimension that limits it. Measuring with the same reference as the fit is what keeps this honest -- a
  // frame that letterboxes reports the dimension that actually set the scale, not the letterbox's depth.
  const spanX = bounds.maxX - bounds.minX;
  const spanY = bounds.maxY - bounds.minY;
  const margin = marginFraction * fitMarginReference(viewport, spanX, spanY);
  const roomFor = (span, usable) => (span > 0 && usable > 0 ? usable / span : Infinity);
  const roomAcross = roomFor(spanX, viewport.width - 2 * margin);
  const roomDown = roomFor(spanY, viewport.height - 2 * margin);
  const limitingDimension = roomAcross <= roomDown ? "width" : "height";
  return {
    widthFraction,
    heightFraction,
    limitingDimension,
    limitingFraction: limitingDimension === "width" ? widthFraction : heightFraction,
  };
}
