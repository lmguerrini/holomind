/** Loads the golden fixtures this suite exercises against, straight from the tracked fixture directory
 *  the projector and its own tests already share -- never a copy duplicated into this package. */

import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { repoPath } from "graph-explorer/scripts/repo-paths.mjs";

const packageTestDirectory = dirname(dirname(fileURLToPath(import.meta.url)));

export async function loadGoldenDocument() {
  return JSON.parse(await readFile(repoPath("golden", "snapshot", "expected_document.json"), "utf8"));
}

export async function loadNegativePrivateLeakDocument() {
  return JSON.parse(await readFile(repoPath("golden", "snapshot", "negative_private_leak.json"), "utf8"));
}

export async function loadNegativeMixedProducerDocument() {
  return JSON.parse(await readFile(repoPath("golden", "snapshot", "negative_mixed_producer.json"), "utf8"));
}

/** The undeclared-key negative fixture: the golden document carrying three keys no object of the pinned
 *  `GraphSnapshotV1` schema declares -- one at the document's root, one inside `provenance`, one inside a
 *  node. It belongs to this package rather than to `golden/snapshot/`, because the key sets it exercises
 *  are the viewer data source's own reading of the schema (`src/closed-key-sets.mjs`) and not a producer's
 *  projection; `golden/snapshot/` holds the fixtures the projector and the contract suite share. */
export async function loadNegativeExtraKeyDocument() {
  return JSON.parse(await readFile(join(packageTestDirectory, "negative-extra-key.json"), "utf8"));
}
