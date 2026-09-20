/** Loads the golden fixtures this suite exercises against, straight from the tracked fixture directory
 *  the projector and its own tests already share -- never a copy duplicated into this package. */

import { readFile } from "node:fs/promises";
import { repoPath } from "graph-explorer/scripts/repo-paths.mjs";

export async function loadGoldenDocument() {
  return JSON.parse(await readFile(repoPath("golden", "snapshot", "expected_document.json"), "utf8"));
}

export async function loadNegativePrivateLeakDocument() {
  return JSON.parse(await readFile(repoPath("golden", "snapshot", "negative_private_leak.json"), "utf8"));
}

export async function loadNegativeMixedProducerDocument() {
  return JSON.parse(await readFile(repoPath("golden", "snapshot", "negative_mixed_producer.json"), "utf8"));
}
