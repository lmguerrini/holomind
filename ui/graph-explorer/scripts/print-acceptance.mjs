#!/usr/bin/env node
/** Prints the sixteen acceptance outcomes for the golden snapshot, one line per check, with no network
 *  and no build step -- the same `runAcceptanceSuite` the bundle script records into
 *  `BUNDLE_MANIFEST.json`, run here for a human to read directly. */

import { StaticGraphDataSource } from "graph-explorer/src/data-source.mjs";
import { runAcceptanceSuite } from "graph-explorer/src/acceptance.mjs";
import { repoPath } from "./repo-paths.mjs";

const dataSource = new StaticGraphDataSource({ filePath: repoPath("golden", "snapshot", "expected_document.json") });
const document_ = await dataSource.load();
for (const { id, outcome, detail } of runAcceptanceSuite(document_)) {
  process.stdout.write(`${id} ${outcome}: ${detail}\n`);
}
