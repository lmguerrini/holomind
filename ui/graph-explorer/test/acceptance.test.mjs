import { test } from "node:test";
import assert from "node:assert/strict";

import { runAcceptanceSuite, countByOutcome, drawnEqualsPicked, closedVocabulariesAndThirdAnswer, explicitDatasetLimit, provenanceDrawerAndCoherentSelection, cameraInvarianceOfRelationIdentity } from "graph-explorer/src/acceptance.mjs";
import { ACCEPTANCE_OUTCOMES } from "graph-explorer/src/vocabularies.mjs";
import { deriveScene } from "graph-explorer/src/engine.mjs";
import { render } from "graph-explorer/src/raster.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

test("all sixteen checks run on the golden snapshot and every outcome is a member of the closed vocabulary", async () => {
  const document = await loadGoldenDocument();
  const results = runAcceptanceSuite(document);
  assert.equal(results.length, 16);
  const expectedIds = Array.from({ length: 16 }, (_, index) => `A-${String(index + 1).padStart(2, "0")}`);
  assert.deepEqual(results.map((result) => result.id), expectedIds);
  for (const result of results) {
    assert.ok(ACCEPTANCE_OUTCOMES.includes(result.outcome), `${result.id} outcome ${result.outcome} is outside the closed vocabulary`);
    assert.ok(result.detail && result.detail.length > 0, `${result.id} carries no detail`);
  }
});

test("the golden snapshot passes every one of the sixteen checks", async () => {
  const document = await loadGoldenDocument();
  const results = runAcceptanceSuite(document);
  const failing = results.filter((result) => result.outcome !== "PASS");
  assert.deepEqual(failing, [], `expected every check to PASS on the golden snapshot: ${JSON.stringify(failing)}`);
});

test("a thrown check is reported as FAIL, never as a pass", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  delete mutated.semantic; // guaranteed to make every check that derives a scene throw
  const results = runAcceptanceSuite(mutated);
  // A-11 and A-12 never read document.semantic at all (one is a self-contained reporting-discipline
  // check, the other walks the whole document generically), so they alone are expected to still resolve.
  const checksIndependentOfSemantic = new Set(["A-11", "A-12"]);
  for (const result of results) {
    if (checksIndependentOfSemantic.has(result.id)) continue;
    assert.equal(result.outcome, "FAIL", `${result.id} should FAIL, not ${result.outcome}, against a document with no semantic object`);
    assert.match(result.detail, /threw instead of returning an outcome/);
  }
});

test("countByOutcome keeps its counts apart from any omitted-evidence concept and sums to the input length", () => {
  const counts = countByOutcome(["PASS", "PASS", "FAIL", "NOT_RUN", "UNKNOWN", "PASS"]);
  assert.deepEqual(counts, { PASS: 3, FAIL: 1, NOT_RUN: 1, UNKNOWN: 1 });
  assert.ok(!("omitted_private_evidence_count" in counts));
});

test("countByOutcome refuses an outcome outside its closed vocabulary", () => {
  assert.throws(() => countByOutcome(["PASS", "MOSTLY"]), /outside its closed vocabulary/);
});

test("the doubling-offset negative control is detected: an offset pick reader must not still resolve to the original node", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  const result = render(scene, { mode: "2d" });
  const [nodeId, position] = [...result.screenPositions.entries()][0];
  const radius = result.nodeRadiusById.get(nodeId);
  const offset = radius * 2 + 4;
  const offsetPick = result.pick(position[0] + offset, position[1] + offset);
  assert.notEqual(offsetPick, nodeId);
});

test("drawnEqualsPicked fails when two nodes are doubled onto the same drawn position", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  const nodeIds = mutated.semantic.nodes.map((node) => node.id);
  mutated.presentation.node_positions[nodeIds[1]] = [...mutated.presentation.node_positions[nodeIds[0]]];
  const outcome = drawnEqualsPicked(mutated);
  assert.equal(outcome.outcome, "FAIL");
});

test("the closed-vocabulary check injects its own UNKNOWN-kind control into a copy and leaves the document untouched", async () => {
  const document = await loadGoldenDocument();
  const nodeCountBefore = document.semantic.nodes.length;
  const outcome = closedVocabulariesAndThirdAnswer(document);
  assert.equal(outcome.outcome, "PASS");
  assert.match(outcome.detail, /injected UNKNOWN-kind node/);
  assert.equal(document.semantic.nodes.length, nodeCountBefore);
  assert.ok(!("graph-explorer-acceptance-suite-unknown-kind-control" in document.presentation.node_positions));
});

test("the dataset-limit check demands the literal wording in its own detail", async () => {
  const document = await loadGoldenDocument();
  const outcome = explicitDatasetLimit(document);
  assert.equal(outcome.outcome, "PASS");
  assert.match(outcome.detail, /"not in this dataset"/);
});

test("the drawer check reports NOT_RUN, never PASS, when no node carries a source reference -- and still runs the rest", async () => {
  const document = await loadGoldenDocument();
  const withoutSources = structuredClone(document);
  withoutSources.semantic.source_references = [];
  for (const assertion of withoutSources.semantic.assertions) assertion.evidence = [];
  for (const path of withoutSources.paths) path.citations = [];
  const outcome = provenanceDrawerAndCoherentSelection(withoutSources);
  assert.equal(outcome.outcome, "NOT_RUN");
  assert.match(outcome.detail, /no node in this document has a recorded source reference/);

  // A replay defect is still a FAIL on the same source-less document: the other parts are not skipped.
  const brokenReplay = structuredClone(withoutSources);
  for (const path of brokenReplay.paths) path.narration = path.narration.replace(/^CURATED — /, "").replace(/^DERIVED — /, "");
  const broken = provenanceDrawerAndCoherentSelection(brokenReplay);
  assert.equal(broken.outcome, "FAIL");
});

test("the camera-invariance check compares each family's drawn colour across the presets and projections", async () => {
  const document = await loadGoldenDocument();
  const outcome = cameraInvarianceOfRelationIdentity(document);
  assert.equal(outcome.outcome, "PASS");
  assert.match(outcome.detail, /drawn colour is the same across all of them/);
});
