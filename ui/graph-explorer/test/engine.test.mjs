import { test } from "node:test";
import assert from "node:assert/strict";

import { deriveScene } from "graph-explorer/src/engine.mjs";
import { EPISTEMIC_FIELD_NAMES } from "graph-explorer/src/vocabularies.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

function walk(value) {
  const items = [value];
  const stack = [value];
  while (stack.length > 0) {
    const current = stack.pop();
    if (Array.isArray(current)) {
      for (const item of current) {
        items.push(item);
        stack.push(item);
      }
    } else if (current && typeof current === "object") {
      for (const item of Object.values(current)) {
        items.push(item);
        stack.push(item);
      }
    }
  }
  return items;
}

test("scene node identities equal the snapshot's own semantic ids", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  const documentIds = new Set(document.semantic.nodes.map((node) => node.id));
  const sceneIds = new Set(scene.nodes.map((node) => node.id));
  assert.deepEqual(sceneIds, documentIds);
});

test("scene positions equal presentation.node_positions exactly", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  for (const node of scene.nodes) {
    assert.deepEqual(node.position, document.presentation.node_positions[node.id]);
  }
});

test("no epistemic key is reachable anywhere in the derived scene", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  for (const item of walk(scene)) {
    if (item && typeof item === "object" && !Array.isArray(item)) {
      for (const key of Object.keys(item)) {
        assert.ok(!EPISTEMIC_FIELD_NAMES.includes(key), `scene carries an epistemic field: ${key}`);
      }
    }
  }
});

test("every emphasis value in every lens state lies in the unit interval", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  for (const lens of scene.lensStates) {
    for (const value of Object.values(lens.emphasis)) {
      assert.ok(value >= 0 && value <= 1, `emphasis ${value} for lens ${lens.lensId} is outside [0, 1]`);
    }
  }
});

test("contexts, bridges and expansion clusters are exposed by kind", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  assert.ok(scene.clusters.contexts.length > 0, "no context cluster was exposed");
  assert.ok(scene.clusters.bridges.length > 0, "no bridge cluster was exposed");
  assert.ok(scene.clusters.expansions.size > 0, "no expansion cluster was exposed");
  const seedExpansions = scene.clusters.expansions.get("hm.primitive.yijing.trigrams.qian");
  assert.ok(seedExpansions && seedExpansions.length >= 2, "the golden seed should carry at least two expansion layers");
});

test("paths carry their CURATED/DERIVED provenance parsed from the narration", async () => {
  const document = await loadGoldenDocument();
  const scene = deriveScene(document);
  const provenanceKinds = new Set(scene.paths.map((path) => path.provenance));
  assert.ok(provenanceKinds.has("CURATED"));
  assert.ok(provenanceKinds.has("DERIVED"));
});

test("UNKNOWN survives into the scene, never substituted by a default kind", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  const targetNode = mutated.semantic.nodes.find((node) => node.id === "hm.primitive.yijing.trigrams.zhen");
  targetNode.kind = "UNKNOWN";
  const scene = deriveScene(mutated);
  const sceneNode = scene.nodes.find((node) => node.id === targetNode.id);
  assert.equal(sceneNode.kind, "UNKNOWN");
});

test("deriving the scene twice from the same document is byte-identical", async () => {
  const document = await loadGoldenDocument();
  const first = deriveScene(document);
  const second = deriveScene(document);
  assert.equal(JSON.stringify(first), JSON.stringify(second));
});

test("a changed layout_seed with unchanged node_positions changes nothing in the scene", async () => {
  const document = await loadGoldenDocument();
  const original = deriveScene(document);
  const reseeded = structuredClone(document);
  reseeded.presentation.layout_seed = document.presentation.layout_seed + 41;
  const rescened = deriveScene(reseeded);
  assert.deepEqual(rescened.nodes.map((node) => node.position), original.nodes.map((node) => node.position));
});

test("a node without a recorded position is refused rather than silently laid out", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  delete mutated.presentation.node_positions["hm.primitive.yijing.trigrams.qian"];
  assert.throws(() => deriveScene(mutated), /has no recorded three-number position/);
});
