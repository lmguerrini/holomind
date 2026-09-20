/** The one hit-testing rule every renderer shares: which node, if any, a drawn scene resolves a point
 *  to. The reference rasteriser and the two browser renderers all call this same function over their own
 *  screen positions and radii, so "drawn = picked" (A-07) is guaranteed by sharing one rule rather than
 *  by three renderers happening to agree. */

/** The node whose drawn disc contains `(x, y)`, or `null` when none does. A point inside two
 *  overlapping discs resolves to the smaller (nearer-drawn) radius, then to the smaller id -- a fixed,
 *  deterministic tie-break so the same point always picks the same node from the same drawn frame. */
export function pickNode(nodeIds, screenPositions, radiusById, x, y) {
  let winner = null;
  let winnerRadius = Infinity;
  for (const nodeId of nodeIds) {
    const position = screenPositions.get(nodeId);
    if (!position) continue;
    const radius = radiusById.get(nodeId);
    const dx = x - position[0];
    const dy = y - position[1];
    if (dx * dx + dy * dy > radius * radius) continue;
    if (radius < winnerRadius || (radius === winnerRadius && (winner === null || nodeId < winner))) {
      winner = nodeId;
      winnerRadius = radius;
    }
  }
  return winner;
}
