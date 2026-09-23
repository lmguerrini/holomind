/** Resolves the provenance a selected node or relation actually carries, straight from the document's
 *  own `semantic.assertions` and `semantic.source_references` -- never from the scene model, which never
 *  carries this material in the first place (A-09). A derived result node or its `encodes` edge carries
 *  no citation by design (it is never canon), so both resolvers return an empty list for one rather than
 *  inventing a citation that was never recorded. */

function assertionIdFor(relation) {
  if (relation.family === "encodes") return null;
  return relation.n_ary_configuration_ref ?? relation.id;
}

function assertionById(document, assertionId) {
  return document.semantic.assertions.find((assertion) => assertion.id === assertionId) ?? null;
}

/** A citation reaches the drawer only when it carries a locator the drawer can actually point at: a
 *  complete byte range, or a `human_anchor` object, which is the pinned schema's own other locator shape
 *  and the one a source without a digital byte offset is cited by. A citation entry carrying neither is
 *  left out rather than shown with nothing to point at. */
function hasLocator(source) {
  const locator = source && source.locator;
  if (!locator) return false;
  if (locator.kind === "human_anchor") return typeof locator.human_anchor === "object" && locator.human_anchor !== null;
  return (
    locator.kind === "byte_range" &&
    typeof locator.content_digest === "string" &&
    Number.isInteger(locator.start_byte) &&
    Number.isInteger(locator.end_byte)
  );
}

function sourceReferencesFor(document, citationIds) {
  const byId = new Map(document.semantic.source_references.map((source) => [source.id, source]));
  const resolved = [];
  for (const citationId of citationIds) {
    const source = byId.get(citationId);
    if (source && hasLocator(source)) resolved.push(source);
  }
  return resolved;
}

/** The source references a relation's own approved assertion actually cites, drawer-ready (locator
 *  present). An unresolved relation id or one with no matching assertion yields an empty list, never a
 *  thrown lookup failure -- the drawer must be able to say "nothing recorded" as plainly as it says
 *  what is recorded. */
export function relationSourceReferences(document, relationId) {
  const relation = document.semantic.relations.find((candidate) => candidate.id === relationId);
  if (!relation) return [];
  const assertionId = assertionIdFor(relation);
  if (assertionId === null) return [];
  const assertion = assertionById(document, assertionId);
  if (!assertion) return [];
  return sourceReferencesFor(document, assertion.evidence ?? []);
}

/** The source references of every canon relation touching this node (source or target), deduplicated
 *  and sorted by id so the drawer's own listing is deterministic. An `encodes` edge into a derived
 *  result node contributes nothing, by design. */
export function nodeSourceReferences(document, nodeId) {
  const citationIds = new Set();
  for (const relation of document.semantic.relations) {
    if (relation.source !== nodeId && relation.target !== nodeId) continue;
    const assertionId = assertionIdFor(relation);
    if (assertionId === null) continue;
    const assertion = assertionById(document, assertionId);
    if (!assertion) continue;
    for (const citationId of assertion.evidence ?? []) citationIds.add(citationId);
  }
  return sourceReferencesFor(document, [...citationIds].sort());
}
