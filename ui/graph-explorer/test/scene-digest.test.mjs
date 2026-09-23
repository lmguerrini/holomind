/** Pins the scene the engine derives from the golden document, byte for byte, so that presentation work
 *  in the renderers can never change what is drawn -- only how. The digest is over the canonical JSON
 *  (keys sorted at every level) of `deriveScene(golden document)`; it was recorded before any renderer
 *  changed, and a renderer capability that moves it has changed the scene model, which it must not. */

import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";

import { deriveScene } from "graph-explorer/src/engine.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const RECORDED_SCENE_DIGEST = "2a593ac4977b62dfb13753478856ee0df1a5934ff7ea580493f3251d0b160a61";

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical(value[key])]));
  }
  return value;
}

test("the scene derived from the golden document is byte-identical to the recorded digest", async () => {
  const scene = deriveScene(await loadGoldenDocument());
  const digest = createHash("sha256").update(JSON.stringify(canonical(scene))).digest("hex");
  assert.equal(digest, RECORDED_SCENE_DIGEST);
});
