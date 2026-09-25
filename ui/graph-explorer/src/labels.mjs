/** The one label-placement pass every renderer of the scene model draws its text through, and the one
 *  place the document's own clusters are turned into enclosures.
 *
 *  Before this module, a label was drawn at one fixed offset from its own mark's centre and nowhere else:
 *  it landed on whatever was already there -- another label, another node's disc -- and ran off the canvas
 *  at the frame's edge with no mark of its own. This module answers the three separate questions that
 *  produces, once, for all four renderers:
 *
 *  - *Where does a label go?* Around each node there is a ladder of candidate boxes: eight directions,
 *    nearest ring first, each further ring pushing the box one label height out. The first candidate that
 *    is free -- inside the frame, clear of every label already placed, clear of every other node's drawn
 *    disc, and reachable by a leader that crosses no disc -- wins. Nothing else is tried and nothing else
 *    is invented.
 *  - *What if nothing is free?* The label is elided one character at a time, from its own recorded text
 *    down to `LABEL_MIN_CHARS`, and the whole ladder is tried again at each length. A cluster's name whose
 *    ladder is full at every length is not seated on a plate already down: it is offered the same ladder
 *    stepping outward from its enclosure, ring by ring, until it reaches clear canvas. A cluster is
 *    enclosed in the marks of its own members, so the rows it has to be named in are the rows those
 *    members' labels and discs have already taken -- and the outward rings are the room the frame still has
 *    for it. A label that still cannot be placed at its shortest, in the enclosure's own rows or out past
 *    them, is placed at the position that collides least and carries both the
 *    count of what it collides with (`overlaps`) and the identity of each thing (`overlapPartners` -- the
 *    document's own node or cluster id), so the failure is reported rather than hidden, and a caller can
 *    *name* the pair it could not separate rather than only count it.
 *  - *What makes it readable?* Every label, however it was placed, is drawn on an opaque plate of the
 *    explorer's own surface (`LABEL_PLATE_HUE`). The ink is then read against the plate -- 8.70:1 -- and
 *    never against a mark it happens to cross, which is the 1.45:1 a label over a `primitive` mark reads
 *    at. A label the ladder had to push out of the mark's own first ring -- any step above zero -- carries a
 *    leader line back to its own mark (`leaderFor`); a label seated in the first ring carries none.
 *  - *What was left out?* A name no candidate in the frame can hold, at any length, is reported in the
 *    plan's own `dropped` list rather than silently skipped: a name absent from the frame and a name the
 *    document never carried must not look the same to whatever reads the plan.
 *
 *  Every measurement here is in the pixels the renderer drawing it is working in, and every decision is a
 *  pure function of the scene, the projection and the frame: the same inputs place the same labels in the
 *  same order, on every renderer and on every run. Nothing here reads an epistemic field, and nothing here
 *  derives a label, a position or a cluster: a cluster is enclosure-worthy because the document's own
 *  `presentation.visible_clusters` names it, and its members are drawn where the projection put them. */

import {
  CLUSTER_LABEL_GAP_PX,
  CLUSTER_OUTLINE_HUE,
  CLUSTER_OUTLINE_WIDTH_PX,
  CLUSTER_PADDING_PX,
  LABEL_BASELINE_OFFSET_PX,
  LABEL_ELLIPSIS,
  LABEL_FONT_SIZE_PX,
  LABEL_GAP_PX,
  LABEL_LEADER_HUE,
  LABEL_LEADER_WIDTH_PX,
  LABEL_PLATE_HUE,
  LABEL_PLATE_PADDING_X_PX,
  LABEL_PLATE_PADDING_Y_PX,
  labelTextFor,
  measureLabelTextWidthPx,
  pixelRatioOf,
} from "./marks.mjs";

/** The shortest a label may be elided to, in characters. Four is the point below which a label stops
 *  naming anything -- `hm.o…` names nothing a reader can act on -- so a ladder that would have to go
 *  shorter places the label where it collides least instead, and says so. */
export const LABEL_MIN_CHARS = 4;

/** The eight directions a label is offered its node's own mark in, nearest-axis first: right, left, above,
 *  below, then the four diagonals. The order is the whole of the preference -- a label that fits to the
 *  right of its mark stays there, and a label that does not is pushed out one ring at a time rather than
 *  being moved somewhere arbitrary. */
const LABEL_DIRECTIONS = Object.freeze([
  Object.freeze([1, 0]),
  Object.freeze([-1, 0]),
  Object.freeze([0, -1]),
  Object.freeze([0, 1]),
  Object.freeze([1, -1]),
  Object.freeze([1, 1]),
  Object.freeze([-1, -1]),
  Object.freeze([-1, 1]),
]);

/** How many rings out the ladder reaches before a label is elided, and how far one ring pushes. Six rings
 *  of fourteen pixels is eighty-four pixels past the mark's own edge: far enough to clear a dense centre,
 *  short enough that a leader still reads as belonging to its own node. */
export const LABEL_RING_STEPS = 6;
export const LABEL_RING_STEP_PX = 14;

/** How much clear space is kept between two labels' plates, and between a plate and a disc it is not
 *  allowed to cross. Both are small: they keep two plates from touching edge to edge, which is what makes
 *  "no label overlaps another" true of what a reader sees rather than of what the arithmetic says. */
export const LABEL_SEPARATION_PX = 1;
export const LABEL_DISC_CLEARANCE_PX = 0.5;

/** How many rings out a cluster's own name is offered before it is elided again, where the enclosure's own
 *  three rows above and three below are the first three rings. An enclosure's own rows are a small
 *  neighbourhood: a name whose cluster sits in a crowded corner can have every one of them taken by the
 *  marks of the very nodes the enclosure was drawn around, and a ladder that stops there seats the name on
 *  a plate already down while the rest of the frame stands empty. Twelve rings of one label gap is far
 *  enough to reach clear canvas from any corner of a phone-sized frame, and still near enough that the name
 *  reads as belonging to the enclosure it sits beside. */
export const CLUSTER_LABEL_RING_STEPS = 12;

function finitePoint(position) {
  return Array.isArray(position) && Number.isFinite(position[0]) && Number.isFinite(position[1]);
}

/** Whether two rectangles overlap once each is grown by `margin` on every side. */
function rectsOverlap(a, b, margin = 0) {
  return (
    a.x - margin < b.x + b.width &&
    b.x - margin < a.x + a.width &&
    a.y - margin < b.y + b.height &&
    b.y - margin < a.y + a.height
  );
}

/** Whether `box` comes within `margin` of the disc centred at `centre` with radius `radius`. The test is
 *  against the box's own edges, not its corners alone, so a tall plate lying beside a disc is caught. */
function boxMeetsDisc(box, centre, radius, margin = 0) {
  const nearestX = Math.min(Math.max(centre[0], box.x), box.x + box.width);
  const nearestY = Math.min(Math.max(centre[1], box.y), box.y + box.height);
  const dx = centre[0] - nearestX;
  const dy = centre[1] - nearestY;
  const reach = radius + margin;
  return dx * dx + dy * dy < reach * reach;
}

/** Whether the segment `from`-`to` passes within `radius` of the disc centred at `centre`. */
function segmentMeetsDisc(from, to, centre, radius) {
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const lengthSquared = dx * dx + dy * dy;
  const t =
    lengthSquared === 0
      ? 0
      : Math.min(1, Math.max(0, ((centre[0] - from[0]) * dx + (centre[1] - from[1]) * dy) / lengthSquared));
  const nearestX = from[0] + t * dx;
  const nearestY = from[1] + t * dy;
  const ox = centre[0] - nearestX;
  const oy = centre[1] - nearestY;
  return ox * ox + oy * oy < radius * radius;
}

/** Where a text of `text` sits inside a plate box: the origin a `fillText` is handed, and the plate's own
 *  rectangle. The baseline is placed so the glyphs sit centred in the plate's own height, which is the
 *  padding plus one font size -- the vertical padding is what keeps a descender inside the plate. */
function textPlacementIn(box, fontPx) {
  return {
    x: box.x + LABEL_PLATE_PADDING_X_PX,
    y: box.y + LABEL_PLATE_PADDING_Y_PX + fontPx * 0.8,
  };
}

/** Every candidate box for one mark, nearest ring first and, within a ring, in `LABEL_DIRECTIONS` order.
 *  A box is placed so that the edge nearest its own mark stands `reach` away from the mark's centre along
 *  the direction, which is what keeps every candidate clear of the mark's own disc by construction. */
function candidateBoxes(position, radius, width, height, pixelRatio) {
  const boxes = [];
  for (let step = 0; step <= LABEL_RING_STEPS; step += 1) {
    const reach = (radius + LABEL_GAP_PX * pixelRatio + step * LABEL_RING_STEP_PX * pixelRatio) * 1;
    for (const [dx, dy] of LABEL_DIRECTIONS) {
      const centreX = position[0] + dx * (reach + (dx === 0 ? 0 : width / 2));
      const centreY = position[1] + dy * (reach + (dy === 0 ? 0 : height / 2));
      boxes.push({ x: centreX - width / 2, y: centreY - height / 2, width, height, step, direction: [dx, dy] });
    }
  }
  return boxes;
}

/** The leader a placed box carries back to its own mark, or `null` when the box sits in the mark's own
 *  first ring and needs none. The leader runs from the mark's own edge to the plate's nearest edge. */
function leaderFor(box, step, position, radius) {
  if (step === 0) return null;
  const from = [position[0], position[1]];
  const to = [
    Math.min(Math.max(position[0], box.x), box.x + box.width),
    Math.min(Math.max(position[1], box.y), box.y + box.height),
  ];
  if (from[0] === to[0] && from[1] === to[1]) return null;
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const length = Math.hypot(dx, dy);
  const start = length === 0 ? 0 : Math.min(1, radius / length);
  return { from: [from[0] + dx * start, from[1] + dy * start], to };
}

/** Cuts `text` to at most `length` characters, ending in the ellipsis -- the rule the mark table already
 *  applies at its own fixed maximum width, applied again here at whatever length the frame turned out to
 *  have room for. A text already at or under `length` is returned unchanged. */
function elideTo(text, length) {
  if (text.length <= length) return text;
  const keep = Math.max(1, length - 1);
  return `${text.slice(0, keep)}${LABEL_ELLIPSIS}`;
}

/** How wide a text of `text` is at `fontPx`, in the pixels the renderer is drawing in. The mark table's
 *  per-class advance ratios are the answer when nothing better is offered -- they are all the reference
 *  rasteriser and the SVG still have, having no font engine between them -- but a renderer drawing through
 *  a context that can measure is asked first: `ctx.measureText` is the font engine that will paint the
 *  glyphs, so a plate measured with it is never narrower than the ink it was sized for. A measurement that
 *  is not a usable width falls back to the approximation rather than shrinking the plate to nothing. */
function textWidthPx(text, fontPx, measure) {
  if (typeof measure === "function") {
    const measured = measure(text, fontPx);
    if (Number.isFinite(measured) && measured >= 0) return measured;
  }
  return measureLabelTextWidthPx(text, fontPx);
}

/** The plate rectangle a text of `text` needs at `fontPx`, in the pixels the renderer is drawing in.
 *  `measure` is the optional font engine of the context that will draw the text (see `textWidthPx`). */
function plateSizeFor(text, fontPx, pixelRatio, measure) {
  return {
    width: textWidthPx(text, fontPx, measure) + 2 * LABEL_PLATE_PADDING_X_PX * pixelRatio,
    height: fontPx + 2 * LABEL_PLATE_PADDING_Y_PX * pixelRatio,
  };
}

/** Everything one call to `planLabels` needs to know about the frame it is placing into, including the
 *  font engine its plates are measured with where the caller has one. */
function frameOf(viewport, pixelRatio, measure) {
  return { width: viewport.width, height: viewport.height, pixelRatio, measure };
}

function boxIsInsideFrame(box, frame) {
  return box.x >= 0 && box.y >= 0 && box.x + box.width <= frame.width && box.y + box.height <= frame.height;
}

/** Places one label: the ladder of candidates at each length from the label's own full text down to
 *  `LABEL_MIN_CHARS`, longest text first, and within a length the nearest free candidate. A label that no
 *  candidate at any length can hold is placed at the candidate that clears the fewest things and reports
 *  how many it still touches and which things they are, so a frame too crowded to place a label says so
 *  in data rather than in a silent overlap. */
function placeOneLabel(sourceText, options) {
  const { position, radius, discs, placed, frame, ownNodeId } = options;
  let fallback = null;
  // The shortest text this label can be elided to is its own length when that is already shorter than the
  // floor: a short label is never "too short to place", it is placed at the length it has.
  const floor = Math.min(LABEL_MIN_CHARS, sourceText.length);
  for (let length = sourceText.length; length >= floor; length -= 1) {
    const text = elideTo(sourceText, length);
    const size = plateSizeFor(text, frame.fontPx, frame.pixelRatio, frame.measure);
    for (const box of candidateBoxes(position, radius, size.width, size.height, frame.pixelRatio)) {
      if (!boxIsInsideFrame(box, frame)) continue;
      const leader = leaderFor(box, box.step, position, radius);
      const partners = collisionsWith(box, leader, ownNodeId, discs, placed, frame.pixelRatio);
      if (partners.length === 0) {
        return { text, box, leader, step: box.step, elided: text !== sourceText, overlaps: 0, partners };
      }
      // The fallback only ever considers the frame's own inside -- the `continue` above is the whole of that
      // rule, and there is no option to turn it off: a label whose only free-looking position is off the
      // canvas is a clipped label, and clipping is what this pass exists to remove.
      if (fallback === null || partners.length < fallback.overlaps) {
        fallback = { text, box, leader, step: box.step, elided: text !== sourceText, overlaps: partners.length, partners };
      }
    }
  }
  return fallback;
}

/** The four kinds of thing a plate can collide with, as the plan names them. They are kinds of *drawn
 *  thing* rather than kinds of document record, because a label and the mark it belongs to are two things
 *  a name can sit on and a reader is owed the difference: a plate on a node's own mark is a plate covering
 *  a drawing, and a plate on another node's label is two names running together. Both carry the document's
 *  own node id. `UNNAMED_PLATE` is what a caller's own bare rectangle is reported as -- a plate handed in
 *  without an identity is still counted and still reported, only not by name. */
export const NODE_LABEL_KIND = "node-label";
export const NODE_MARK_KIND = "node-mark";
export const CLUSTER_NAME_KIND = "cluster-name";
export const UNNAMED_PLATE_KIND = "label";

/** The identity of one plate already down, as the plan records it: the kind of drawn thing it was placed
 *  for and that thing's own document id. A plate handed in as a bare box has no identity to report. */
function identityOf(entry) {
  if (entry && typeof entry === "object" && "box" in entry) {
    return { kind: entry.kind ?? UNNAMED_PLATE_KIND, id: entry.id ?? null };
  }
  return { kind: UNNAMED_PLATE_KIND, id: null };
}

/** The rectangle of one entry of `placed`, which is either a plate's own box or a record carrying one. */
function boxOf(entry) {
  return entry && typeof entry === "object" && "box" in entry ? entry.box : entry;
}

/** Everything `box` collides with, each as `{kind, id}`: plates already placed, and discs other than its
 *  own node's. The leader is counted too -- a leader that crosses a disc is a line drawn through a mark,
 *  which is the thing the pass exists to prevent -- but never the label's own mark, which is where the
 *  leader starts. A disc met by both the box and its leader is one collision, not two: it is one thing
 *  the plate could not be separated from, and `length` is the count the plan has always reported.
 *
 *  Naming what was collided with is the whole point of returning identities rather than a number: a frame
 *  too crowded to separate two labels can say *which* two it could not separate, so a reader is not left
 *  with a plate sitting silently on a mark.
 *
 *  The two margins are the mark table's own CSS pixels, so each is multiplied by `pixelRatio` into the
 *  device pixels the box and the discs it is measured against are already in -- every other measurement
 *  here (the ring step, the gap, the font size, the plate's padding) is scaled the same way, and these
 *  two were the only ones left unscaled. A margin left in CSS pixels on a 2x backing store would mean two
 *  plates six tenths of a device pixel apart counting as clear, and two opaque plates that touch read as
 *  one block of ink. */
function collisionsWith(box, leader, ownNodeId, discs, placed, pixelRatio) {
  const partners = [];
  for (const other of placed) {
    if (rectsOverlap(box, boxOf(other), LABEL_SEPARATION_PX * pixelRatio)) partners.push(identityOf(other));
  }
  for (const disc of discs) {
    if (disc.nodeId === ownNodeId) continue;
    if (boxMeetsDisc(box, disc.position, disc.radius, LABEL_DISC_CLEARANCE_PX * pixelRatio)) partners.push({ kind: NODE_MARK_KIND, id: disc.nodeId });
    else if (leader && segmentMeetsDisc(leader.from, leader.to, disc.position, disc.radius)) partners.push({ kind: NODE_MARK_KIND, id: disc.nodeId });
  }
  return partners;
}

/** Places a label for every node of `scene` that the projection drew and that carries a label of its own:
 *  in the scene's own node order, so the placement is a pure function of the scene, the projection and the
 *  frame, and never of when a draw happened to run.
 *
 *  `options.screenPositions` is the projection's own map, `options.radiusById` the radius each node was
 *  actually drawn at (so a plate clears the mark a reader sees, ring and lens emphasis included), and
 *  `options.viewport`/`options.pixelRatio` the frame every measurement is taken in, and
 *  `options.measureText` the font engine to size each plate with where the caller has one -- a context that
 *  can measure gives the exact width of the glyphs it is about to paint (`textWidthPx`).
 *
 *  `options.textFor` overrides the text a label *starts* from: called as `textFor("node", id)`, and the
 *  string it returns -- when it returns one -- replaces `labelTextFor(node)` as the longest form the ladder
 *  tries. This exists so two frames printing the same node can be handed the same starting text: a caller
 *  that has already seen what each frame printed of its own accord passes the shorter of the two, and the
 *  pair then agree character for character (the ladder may still elide further inside a frame that cannot
 *  hold even the shared start, by the same rule as ever). The override never lengthens a label above the
 *  mark table's own fixed maximum -- `labelTextFor` is what enforces that, so a caller handing it a longer
 *  start gets the table's own answer, not a plate wider than the rule. */
export function planLabels(scene, options = {}) {
  const { screenPositions, radiusById } = options;
  const viewport = options.viewport ?? { width: 640, height: 480 };
  const pixelRatio = pixelRatioOf(options);
  const fontPx = LABEL_FONT_SIZE_PX * pixelRatio;
  // The frame carries the caller's own font engine, where it has one: every plate this pass sizes is then
  // sized by the very context that will paint its glyphs.
  const frame = { ...frameOf(viewport, pixelRatio, options.measureText), fontPx };

  const discs = [];
  const drawable = [];
  for (const node of scene.nodes) {
    const position = screenPositions?.get(node.id);
    if (!finitePoint(position)) continue;
    const radius = radiusById?.get(node.id) ?? 0;
    discs.push({ nodeId: node.id, position, radius });
    const forced = typeof options.textFor === "function" ? options.textFor("node", node.id) : undefined;
    const text = typeof forced === "string" && forced.length > 0 ? labelTextFor({ ...node, label: forced }) : labelTextFor(node);
    if (text.length > 0) drawable.push({ nodeId: node.id, text, position, radius });
  }

  const placed = [];
  const runs = [];
  const dropped = [];
  const overlaps = [];
  for (const entry of drawable) {
    const placement = placeOneLabel(entry.text, {
      position: entry.position,
      radius: entry.radius,
      discs,
      placed,
      frame,
      ownNodeId: entry.nodeId,
    });
    // No candidate at any length: a label this frame genuinely cannot hold. It is recorded rather than
    // only skipped, because a name missing from the frame with nothing said about it is indistinguishable
    // from a name the document never carried -- the reader, and the check that reads this plan, have to be
    // able to tell those two apart.
    if (!placement) {
      dropped.push({ nodeId: entry.nodeId, text: entry.text });
      continue;
    }
    const baseline = textPlacementIn(placement.box, fontPx);
    // The plate goes down carrying the record it was placed for, so the next label's ladder can say not
    // only that it was blocked but by which name -- the identity a caller needs to report the pair.
    placed.push({ kind: NODE_LABEL_KIND, id: entry.nodeId, box: placement.box });
    for (const partner of placement.partners) overlaps.push({ from: { kind: NODE_LABEL_KIND, id: entry.nodeId }, to: partner });
    runs.push({
      nodeId: entry.nodeId,
      text: placement.text,
      elided: placement.elided,
      overlaps: placement.overlaps,
      // What this plate was placed on top of, in the document's own ids: empty for every label the ladder
      // seated free, which is every label of a frame with room for its names.
      overlapPartners: placement.partners,
      x: baseline.x,
      y: baseline.y,
      fontSizePx: fontPx,
      plate: placement.box,
      leader: placement.leader,
      step: placement.step,
    });
  }
  // `dropped` is the plan's own account of the names it could not place, and `overlaps` the account of the
  // pairs it could not separate -- both data, not a silent skip.
  return { labelRuns: runs, discs, frame, dropped, overlaps };
}

/** One of the document's own clusters as an enclosure: the box the outline follows and the label that
 *  names it. A cluster none of whose members the projection drew gets no enclosure -- it has no drawn
 *  position to be drawn around, and none is invented for it. */
function enclosureFor(cluster, options) {
  const { screenPositions, radiusById } = options;
  const pixelRatio = pixelRatioOf(options);
  const members = [];
  for (const nodeId of cluster.nodeIds ?? []) {
    const position = screenPositions?.get(nodeId);
    if (finitePoint(position)) members.push({ nodeId, position, radius: radiusById?.get(nodeId) ?? 0 });
  }
  if (members.length === 0) return null;
  const xs = members.map((member) => member.position[0]);
  const ys = members.map((member) => member.position[1]);
  // The margin is the mark table's own CSS pixel figure, so it is scaled into the same device pixels the
  // members' radii arrive in -- `clusterLabelCandidates` scales the same constant the same way for the row
  // a name is offered inside the outline, and an outline whose margin was left in CSS pixels would sit a
  // ratio-dependent distance off its own outermost member.
  const pad = CLUSTER_PADDING_PX * pixelRatio + Math.max(...members.map((member) => member.radius));
  const box = {
    x: Math.min(...xs) - pad,
    y: Math.min(...ys) - pad,
    width: Math.max(...xs) - Math.min(...xs) + 2 * pad,
    height: Math.max(...ys) - Math.min(...ys) + 2 * pad,
  };
  return { clusterId: cluster.id, label: String(cluster.label ?? ""), box, members };
}

/** Every position a cluster's own name is offered, in preference order: the three rows above the
 *  enclosure (nearest first), then just inside its top edge, then below it, and at each row the five
 *  columns a plate of this width can take inside the enclosure's own horizontal span.
 *
 *  The rows below the first are what keep a name on a cluster the frame has no room above -- an enclosure
 *  whose top edge is near the top of the canvas. Without them such a cluster is enclosed and nameless, which
 *  is a label silently dropped rather than a label elided, and nothing about the frame would say so.
 *
 *  This is the enclosure's own neighbourhood and not the whole ladder: a name every one of these positions
 *  is taken for goes on to `outerClusterLabelCandidates`, which keeps stepping outward from the same box. */
function clusterLabelCandidates(box, plateWidth, fontPx, pixelRatio) {
  const gap = fontPx + CLUSTER_LABEL_GAP_PX * pixelRatio;
  const plateHeight = fontPx + 2 * LABEL_PLATE_PADDING_Y_PX * pixelRatio;
  const last = Math.max(box.x, box.x + box.width - plateWidth);
  const lefts = [box.x, (box.x + last) / 2, last, box.x + (last - box.x) / 4, box.x + (3 * (last - box.x)) / 4];
  const tops = [];
  for (let step = 0; step <= 2; step += 1) tops.push(box.y - step * gap - plateHeight);
  tops.push(box.y + CLUSTER_PADDING_PX * pixelRatio);
  for (let step = 0; step <= 2; step += 1) tops.push(box.y + box.height + step * gap);
  const candidates = [];
  for (const top of tops) for (const left of lefts) candidates.push([left, top]);
  return candidates;
}

/** The rows a cluster's name is offered once every one of the enclosure's own candidates is taken: the same
 *  ladder, stepping outward one ring at a time, the rows above and below the enclosure as before.
 *
 *  The columns are the enclosure's own horizontal fractions *without* the clamp `clusterLabelCandidates`
 *  applies to them. That clamp holds the name inside the enclosure's own span -- `last` is never left of
 *  `box.x` -- which is right for a plate that fits the span and collapses for one that does not: a plate
 *  wider than its enclosure has `box.width - plateWidth` negative, so all five of its columns come out on
 *  the enclosure's left edge and its whole ladder is seven rows at one x. Stepping outward without the
 *  clamp lets such a name hang over the enclosure's left edge as well as its right, which is the direction
 *  a name wider than the thing it names has to go. */
function outerClusterLabelCandidates(box, plateWidth, fontPx, pixelRatio) {
  const gap = fontPx + CLUSTER_LABEL_GAP_PX * pixelRatio;
  const plateHeight = fontPx + 2 * LABEL_PLATE_PADDING_Y_PX * pixelRatio;
  const span = box.width - plateWidth;
  const lefts = [box.x, box.x + span / 2, box.x + span, box.x + span / 4, box.x + (3 * span) / 4];
  const candidates = [];
  for (let ring = 3; ring <= CLUSTER_LABEL_RING_STEPS; ring += 1) {
    const tops = [box.y - ring * gap - plateHeight, box.y + box.height + ring * gap];
    for (const top of tops) for (const left of lefts) candidates.push([left, top]);
  }
  return candidates;
}

/** How many positions a cluster's own full name has left that are clear of every disc and of every plate
 *  already down. The measure of how hard that name is to seat: zero means its own neighbourhood is full --
 *  the name will have to be shortened, or step outward past the enclosure, before it can be seated -- and a
 *  large number means it can wait.
 *
 *  This counts the enclosure's own candidates only, and deliberately: it is what orders the turns, and
 *  counting the outward rings here would change that order for every frame, including the frames that are
 *  already separated. The outward rings are room, not precedence. */
function freeCandidatesFor(enclosure, { frame, fontPx, pixelRatio, discs, placed }) {
  const size = plateSizeFor(enclosure.label, fontPx, pixelRatio, frame.measure);
  let free = 0;
  for (const [left, top] of clusterLabelCandidates(enclosure.box, size.width, fontPx, pixelRatio)) {
    const box = { x: left, y: top, width: size.width, height: size.height };
    if (!boxIsInsideFrame(box, frame)) continue;
    if (collisionsWith(box, null, null, discs, placed, pixelRatio).length === 0) free += 1;
  }
  return free;
}

/** The document's own clusters as labelled enclosures around their members' drawn positions, enclosed in
 *  the document's own cluster order. Read from `presentation.visible_clusters` -- the engine's
 *  `scene.clusters` carries one record per entry of that field, `{id, label, nodeIds}`, and this reads
 *  exactly those three and nothing else. Presentation only: nothing here moves a node, adds a node or
 *  re-derives membership.
 *
 *  The two things a cluster gets are answered separately, because they fail separately: an enclosure is
 *  drawn for every cluster whose members the projection placed, whatever its label says, and a name is
 *  placed for every enclosure that has one. A cluster the document left unlabelled is enclosed and unnamed
 *  -- the outline is the document's own statement about which marks belong together, and it does not depend
 *  on the cluster having been given a name.
 *
 *  The names are seated hardest-first rather than in the document's order. How hard a name is to seat is
 *  read off the frame itself -- `freeCandidatesFor`, its own full name's clear positions -- and the name
 *  with the fewest goes first, while the frame is emptiest. Seating in document order instead lets a name
 *  with room all over the canvas take the one position a name with nowhere else to go was going to need,
 *  and the crowded name is then left elided onto a collision it did not have to have. Seating stays
 *  sequential and each name still sees only what is already down, so the rule below is unchanged: the
 *  first free candidate at the longest length wins, and a name is placed where it collides least only once
 *  its whole ladder is exhausted. Ties keep the document's order, so the pass stays deterministic. */
export function planClusters(scene, options = {}) {
  const { screenPositions, radiusById } = options;
  const viewport = options.viewport ?? { width: 640, height: 480 };
  const pixelRatio = pixelRatioOf(options);
  const fontPx = LABEL_FONT_SIZE_PX * pixelRatio;
  const frame = { ...frameOf(viewport, pixelRatio, options.measureText), fontPx };
  const placed = options.placed ?? [];
  const discs = options.discs ?? [];

  const enclosures = [];
  for (const cluster of scene.clusters?.all ?? []) {
    const enclosure = enclosureFor(cluster, { screenPositions, radiusById, pixelRatio });
    // A cluster none of whose members the projection drew has no drawn position to be drawn around, and
    // none is invented for it: no outline, and no name.
    if (enclosure) {
      enclosures.push({
        clusterId: enclosure.clusterId,
        label: enclosure.label,
        box: enclosure.box,
        hue: CLUSTER_OUTLINE_HUE,
        widthPx: CLUSTER_OUTLINE_WIDTH_PX * pixelRatio,
      });
    }
  }

  // A cluster the document left unlabelled gets no invented name, and takes no turn: it puts no plate down,
  // so it changes no other name's answer.
  const pending = enclosures.filter((enclosure) => enclosure.label.length > 0);
  const runs = [];
  const dropped = [];
  const overlaps = [];

  while (pending.length > 0) {
    let turn = 0;
    let fewest = Infinity;
    for (let index = 0; index < pending.length; index += 1) {
      const free = freeCandidatesFor(pending[index], { frame, fontPx, pixelRatio, discs, placed });
      if (free < fewest) {
        fewest = free;
        turn = index;
      }
    }
    const [enclosure] = pending.splice(turn, 1);
    // The same starting-text override the node labels take (`options.textFor`, called as
    // `textFor("cluster", id)`): it shortens the ladder's longest form, never adds a name -- a cluster the
    // document left unlabelled never reached `pending` at all, so there is nothing to override it with.
    const forced = typeof options.textFor === "function" ? options.textFor("cluster", enclosure.clusterId) : undefined;
    const sourceText = typeof forced === "string" && forced.length > 0 ? forced : enclosure.label;
    // The same rule the node labels are placed by: longest text first, first free candidate at that length
    // wins, and a name no candidate can hold free is placed where it collides least rather than dropped.
    // The count of what it still touches travels with the run, so a frame too crowded to separate its
    // annotations says so in data instead of hiding the name.
    let chosen = null;
    let fallback = null;
    // The ladder starts at the name's own length and stops at the shortest form worth drawing -- but a name
    // already shorter than that floor (`LABEL_MIN_CHARS`, the same floor `placeOneLabel` is bounded by) has
    // no length above the floor to try, so the loop never ran and the name was dropped even where a free
    // candidate was waiting for it. The floor is the name's own length when that is already shorter, which
    // is what the node path does and what keeps a two-character cluster name placeable.
    const floor = Math.min(LABEL_MIN_CHARS, sourceText.length);
    for (let length = sourceText.length; length >= floor; length -= 1) {
      const text = elideTo(sourceText, length);
      const size = plateSizeFor(text, fontPx, pixelRatio, frame.measure);
      for (const [left, top] of clusterLabelCandidates(enclosure.box, size.width, fontPx, pixelRatio)) {
        const box = { x: left, y: top, width: size.width, height: size.height };
        if (!boxIsInsideFrame(box, frame)) continue;
        const partners = collisionsWith(box, null, null, discs, placed, pixelRatio);
        if (partners.length === 0) {
          chosen = { text, box, elided: text !== sourceText, overlaps: 0, partners };
          break;
        }
        if (fallback === null || partners.length < fallback.overlaps) {
          fallback = { text, box, elided: text !== sourceText, overlaps: partners.length, partners };
        }
      }
      if (chosen) break;
    }
    // Every candidate off the frame at every length: there is no position in this frame for a name at all,
    // and a name drawn clipped is the thing this pass exists to remove. The enclosure is still drawn, and
    // the name is recorded as dropped rather than only skipped, by the same rule as the node labels.
    const placement = chosen ?? fallback;
    if (!placement) {
      dropped.push({ clusterId: enclosure.clusterId, text: sourceText });
      continue;
    }
    const baseline = textPlacementIn(placement.box, fontPx);
    placed.push({ kind: CLUSTER_NAME_KIND, id: enclosure.clusterId, box: placement.box });
    runs.push({
      clusterId: enclosure.clusterId,
      text: placement.text,
      elided: placement.elided,
      overlaps: placement.overlaps,
      // The same account a node label keeps: what this name was placed on top of, by the document's own ids.
      overlapPartners: placement.partners,
      x: baseline.x,
      y: baseline.y,
      fontSizePx: fontPx,
      plate: placement.box,
      leader: null,
      step: 0,
      outline: enclosure.box,
      outlineHue: enclosure.hue,
      outlineWidthPx: enclosure.widthPx,
    });
  }

  // A name seated where it collides least is the fallback, not the preference, and it is worth one more
  // search before it stands: the positions a cluster's name is offered are its own members' -- a cluster is
  // enclosed in the marks of its members, and those marks' labels and discs are exactly what fills the
  // neighbourhood -- so a name that meets a full ladder usually has clear canvas somewhere further out. Each
  // plate the fallback had to seat on something is offered the same ladder stepping outward from its
  // enclosure, ring by ring, against the plan as it now stands, and takes the first position out there that
  // is free of every plate and every mark.
  //
  // Nothing that was already clear moves for this: only a plate that landed on another is re-seated, and
  // only into room the whole plan agrees is empty -- so a frame that separates all its names already seats
  // every one of them exactly as it did, and the outward rings are never reached. A name with nothing free
  // out there either keeps its fallback placement and its count, and is reported as before.
  for (const run of runs) {
    if (run.overlaps === 0) continue;
    const enclosure = enclosures.find((entry) => entry.clusterId === run.clusterId);
    const others = placed.filter((entry) => !(entry.kind === CLUSTER_NAME_KIND && entry.id === run.clusterId));
    for (const [left, top] of outerClusterLabelCandidates(enclosure.box, run.plate.width, fontPx, pixelRatio)) {
      const box = { x: left, y: top, width: run.plate.width, height: run.plate.height };
      if (!boxIsInsideFrame(box, frame)) continue;
      if (collisionsWith(box, null, null, discs, others, pixelRatio).length > 0) continue;
      // The plate is moved in place, so the entry this run put down and the run itself keep sharing one box.
      run.plate.x = box.x;
      run.plate.y = box.y;
      const baseline = textPlacementIn(run.plate, fontPx);
      run.x = baseline.x;
      run.y = baseline.y;
      run.overlaps = 0;
      run.overlapPartners = [];
      break;
    }
  }

  // `dropped` is the same account the node labels keep, and `overlaps` the same account of the pairs this
  // frame could not separate: read off the runs, so a pair the pass above separated is no longer reported
  // and a pair it could not separate still is -- the account cannot disagree with the plates it describes.
  for (const run of runs) {
    for (const partner of run.overlapPartners) overlaps.push({ from: { kind: CLUSTER_NAME_KIND, id: run.clusterId }, to: partner });
  }
  return { clusterRuns: runs, enclosures, dropped, overlaps };
}

/** The whole label presentation of one frame: the node labels placed around their own marks, and the
 *  document's clusters as labelled enclosures. The node labels are placed first, so the cluster labels --
 *  which are annotations *about* the marks rather than names *of* them -- are the ones that give way to a
 *  crowded frame. */
export function planPresentation(scene, options = {}) {
  const labels = planLabels(scene, options);
  const clusters = planClusters(scene, {
    ...options,
    // The node labels' plates go down carrying the node each was placed for, so a cluster name seated on
    // top of one can name the node it covers rather than reporting an anonymous collision.
    placed: labels.labelRuns.map((run) => ({ kind: NODE_LABEL_KIND, id: run.nodeId, box: run.plate })),
    discs: labels.discs,
  });
  return {
    labelRuns: labels.labelRuns,
    clusterRuns: clusters.clusterRuns,
    enclosures: clusters.enclosures,
    discs: labels.discs,
    // Every name this frame could not place, node labels and cluster names alike: the plan's own account of
    // what a reader will not see, so a missing name is never the same thing as a name never recorded.
    dropped: [...labels.dropped, ...clusters.dropped],
    // Every pair this frame could not separate, node labels first and cluster names after, as
    // `{from, to}` identities in the document's own ids. The count of a run's own `overlaps` says how many
    // things a plate sits on; this list says which pairs they are, so a caller can state them by name
    // rather than only count them.
    overlaps: [...labels.overlaps, ...clusters.overlaps],
  };
}

/** The plate hue and the leader hue every renderer draws a label with, re-exported here so a renderer
 *  importing this module for its placement needs one import for the ink as well. */
export const LABEL_INK_PLATE = LABEL_PLATE_HUE;
export const LABEL_INK_LEADER = LABEL_LEADER_HUE;
export const LABEL_LEADER_WIDTH = LABEL_LEADER_WIDTH_PX;

/** An anchor one mark radius out from a node's own centre, on the first candidate the ladder offers: what
 *  a caller reads when it wants the offset a label *would* have had before any placement. */
export function firstCandidateAnchor(radius, position, pixelRatio = 1) {
  return [position[0] + (radius + LABEL_GAP_PX) * pixelRatio, position[1] + LABEL_BASELINE_OFFSET_PX * pixelRatio];
}
