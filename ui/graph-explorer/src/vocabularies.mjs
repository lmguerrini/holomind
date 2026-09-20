/** The closed vocabularies a GraphSnapshotV1 document types its values against, mirrored here so the
 *  viewer can tell a genuine vocabulary member (including its own "third answer", UNKNOWN) from a value
 *  it has never seen. This module owns no policy: it only names the closed sets the pinned contract
 *  already declares, so the engine and the acceptance suite can refuse, by name, anything outside them
 *  rather than silently rendering it as if it were some default member. */

export const GRAPH_NODE_KINDS = Object.freeze([
  "concept",
  "symbol",
  "primitive",
  "operator",
  "topology",
  "lens",
  "ratio",
  "state",
  "domain",
  "work",
  "author",
  "tradition",
  "edition",
  "figure",
  "diagram",
  "UNKNOWN",
]);

export const GRAPH_RELATION_FAMILIES = Object.freeze([
  "combines_with",
  "emanates_to",
  "corresponds_to",
  "opposes",
  "mirrors",
  "binds",
  "encodes",
  "compresses",
  "manifests_as",
  "harmonizes_with",
  "cites",
  "UNKNOWN",
]);

export const CLAIM_TYPES = Object.freeze([
  "historical",
  "textual",
  "interpretive",
  "design_mapping",
  "creative",
  "mathematical",
  "UNKNOWN",
]);

export const GROUNDING_MODES = Object.freeze([
  "primary_text",
  "academic",
  "mystical_perennial",
  "symbolic_analogical",
  "design_mapping",
  "synthetic_research_provisional",
  "formal_computation",
  "UNKNOWN",
]);

export const EPISTEMIC_AXIS_VALUES = Object.freeze(["HIGH", "MEDIUM", "LOW", "UNKNOWN"]);

export const AUTHORITY_STATUSES = Object.freeze([
  "verified_primary",
  "verified_secondary",
  "provisional_primary",
  "synthetic_or_design_hypothesis",
]);

export const PRODUCER_KINDS = Object.freeze(["PLAN_A_HOLOMIND", "PLAN_B_CURATED"]);

export const RIGHTS_CLASS_PUBLIC_BUILD_ALLOWLIST = Object.freeze(["PUBLIC_DOMAIN", "ORIGINAL", "LICENSED"]);

export const LICENCE_ID_PUBLIC_BUILD_ALLOWLIST = Object.freeze([
  "public_domain",
  "cc0",
  "cc_by",
  "cc_by_sa",
  "project_owned",
]);

export const ACCEPTANCE_OUTCOMES = Object.freeze(["PASS", "FAIL", "NOT_RUN", "UNKNOWN"]);

/** Fields the presentation layer must never carry: the epistemic content the engine keeps out of the
 *  scene model so a renderer can never key a visual policy on an evidentiary judgement (A-09). */
export const EPISTEMIC_FIELD_NAMES = Object.freeze(["epistemic_axes", "claim_type", "grounding_mode", "rights_class"]);

/** Refuses, by name, a value outside its declared closed vocabulary; a member is accepted whatever it
 *  is, including the vocabulary's own UNKNOWN or provisional third answer -- the third answer is a
 *  legitimate member, never a reason to refuse. */
export function requireVocabularyMember(vocabulary, value, description) {
  if (!vocabulary.includes(value)) {
    throw new Error(`${description} is not a member of its closed vocabulary: ${JSON.stringify(value)}`);
  }
  return value;
}
