import { test } from "node:test";
import assert from "node:assert/strict";

import { StaticGraphDataSource } from "graph-explorer/src/data-source.mjs";
import { repoPath } from "graph-explorer/scripts/repo-paths.mjs";
import { loadGoldenDocument, loadNegativeMixedProducerDocument, loadNegativePrivateLeakDocument } from "./support/golden.mjs";

test("a document handed in directly loads once validated", async () => {
  const document = await loadGoldenDocument();
  const dataSource = new StaticGraphDataSource({ document });
  const loaded = await dataSource.load();
  assert.equal(loaded.snapshot_id, document.snapshot_id);
});

test("a document read from a file path loads identically to one handed in directly", async () => {
  const inline = await new StaticGraphDataSource({ document: await loadGoldenDocument() }).load();
  const fromFile = await new StaticGraphDataSource({ filePath: repoPath("golden", "snapshot", "expected_document.json") }).load();
  assert.deepEqual(fromFile, inline);
});

test("the private-leak negative fixture is refused by name", async () => {
  const document = await loadNegativePrivateLeakDocument();
  await assert.rejects(() => new StaticGraphDataSource({ document }).load(), /not marked for public export/);
});

test("the mixed-producer negative fixture is refused by name", async () => {
  const document = await loadNegativeMixedProducerDocument();
  await assert.rejects(() => new StaticGraphDataSource({ document }).load(), /mixed producers are refused/);
});

test("an unsupported schema_version is refused by name", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  mutated.schema_version = "9.9";
  await assert.rejects(() => new StaticGraphDataSource({ document: mutated }).load(), /unsupported schema_version/);
});

test("an unrecognised producer is refused by name", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  mutated.provenance.producer = "PLAN_C_UNKNOWN";
  await assert.rejects(() => new StaticGraphDataSource({ document: mutated }).load(), /not a recognised producer/);
});

test("constructing a data source with more than one route is refused", () => {
  assert.throws(() => new StaticGraphDataSource({ document: {}, filePath: "irrelevant" }), /exactly one of/);
});

test("constructing a data source with no route is refused", () => {
  assert.throws(() => new StaticGraphDataSource({}), /exactly one of/);
});
