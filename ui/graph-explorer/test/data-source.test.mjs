import { test } from "node:test";
import assert from "node:assert/strict";

import { StaticGraphDataSource } from "graph-explorer/src/data-source.mjs";
import { repoPath } from "graph-explorer/scripts/repo-paths.mjs";
import {
  loadGoldenDocument,
  loadNegativeExtraKeyDocument,
  loadNegativeMixedProducerDocument,
  loadNegativePrivateLeakDocument,
} from "./support/golden.mjs";

/** A copy of the golden document a test may mutate freely, plus the one thing every refusal below is
 *  asserted to be: the data source's own sentence, and never a runtime's or a parser's. `assertRefused`
 *  is the whole of that claim in one place -- the sentence names the document's own field, and it carries
 *  no engine, parser or V8 text, so a caller reading it in a browser is told what the document did rather
 *  than what the runtime did with it. */
async function goldenCopy() {
  return structuredClone(await loadGoldenDocument());
}

async function assertRefused(document, pattern) {
  await assert.rejects(
    () => new StaticGraphDataSource({ document }).load(),
    (error) => {
      assert.match(error.message, /^StaticGraphDataSource refuses this document: /, "the refusal is not the data source's own sentence");
      assert.match(error.message, pattern);
      for (const leaked of ["is not iterable", "Cannot read", "undefined is not", "Unexpected token", "TypeError", "at Object.", "at mount"]) {
        assert.ok(!error.message.includes(leaked), `the refusal carries runtime text: ${leaked}`);
      }
      return true;
    },
  );
}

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

test("an unsupported schema_version is refused by name, and the refusal names what the document carried", async () => {
  const document = await loadGoldenDocument();

  // The refusal sentence states what the file carried where its schema_version belongs, in words a reader
  // reads as words: a value JSON can spell is spelled as JSON spells it, and the degenerate renderings a
  // template interpolation prints when it is handed nothing (`undefined`, `null`, `NaN`) never reach the
  // page -- each carrier is named by what it is instead.
  for (const [carrier, named] of [
    ["9.9", 'carries "9.9" as its schema_version'],
    [undefined, "carries no schema_version at all"],
    [null, "carries an explicit empty value where its schema_version belongs"],
    [42, "carries 42 as its schema_version"],
  ]) {
    const mutated = structuredClone(document);
    if (carrier === undefined) delete mutated.schema_version;
    else mutated.schema_version = carrier;
    await assert.rejects(
      () => new StaticGraphDataSource({ document: mutated }).load(),
      (error) => {
        assert.match(error.message, /unsupported schema_version: this document/);
        assert.ok(error.message.includes(named), `the refusal does not name the version carried: ${error.message}`);
        for (const degenerate of ["undefined", "null", "NaN"]) {
          assert.ok(!error.message.includes(degenerate), `the refusal printed ${degenerate} at a reader: ${error.message}`);
        }
        return true;
      },
    );
  }

  // The one carrier a template interpolation would render as `NaN`: arithmetic no sentence should print.
  // JSON cannot carry it, so it arrives the way a hand-built document does -- and is named as what it is.
  const nonFinite = structuredClone(document);
  nonFinite.schema_version = Number.NaN;
  await assert.rejects(
    () => new StaticGraphDataSource({ document: nonFinite }).load(),
    (error) => {
      assert.ok(
        error.message.includes("carries a number that is not a finite number where its schema_version belongs"),
        `the refusal does not name the non-finite carrier: ${error.message}`,
      );
      assert.ok(!error.message.includes("NaN"), `the refusal printed NaN at a reader: ${error.message}`);
      return true;
    },
  );
});

test("an unrecognised producer is refused by name", async () => {
  const document = await loadGoldenDocument();
  const mutated = structuredClone(document);
  mutated.provenance.producer = "PLAN_C_UNKNOWN";
  await assert.rejects(() => new StaticGraphDataSource({ document: mutated }).load(), /not a recognised producer/);
});

/** Runs `load()` against a stubbed same-origin `fetch` that answers with `body`, and hands the answer
 *  back -- no real network, and the real `fetch` is put back afterwards. */
async function loadOverStubbedFetch(body, init) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(body, { status: 200, ...init });
  try {
    return await new StaticGraphDataSource({ url: "same-origin-snapshot.json" }).load();
  } finally {
    globalThis.fetch = originalFetch;
  }
}

test("a same-origin response whose body is not JSON is refused by name, before any shape check", async () => {
  await assert.rejects(
    () => loadOverStubbedFetch("<!doctype html><title>not a snapshot</title>", { headers: { "content-type": "text/html" } }),
    (error) => {
      assert.equal(error.message, "StaticGraphDataSource refuses this document: document is not JSON");
      assert.ok(!error.message.includes("same-origin-snapshot.json"), "the refusal names the URL");
      assert.ok(!error.message.includes("200"), "the refusal carries the status code");
      assert.ok(!error.message.includes("<!doctype"), "the refusal carries an excerpt of the body");
      return true;
    },
  );
});

test("a body is judged on its bytes, not on a content-type header: a JSON body under a wrong type still loads", async () => {
  const document = await loadGoldenDocument();
  const loaded = await loadOverStubbedFetch(JSON.stringify(document), { headers: { "content-type": "text/plain" } });
  assert.deepEqual(loaded, document);
});

test("a same-origin response with a JSON body that is not a snapshot is still refused by the shape checks", async () => {
  await assert.rejects(
    () => loadOverStubbedFetch(JSON.stringify({ schema_version: "9.9" })),
    /unsupported schema_version/,
  );
});

test("a file whose bytes are not JSON is refused by the same name", async () => {
  const { mkdtemp, writeFile, rm } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const path = await import("node:path");
  const scratchRoot = await mkdtemp(path.join(tmpdir(), "graph-explorer-data-source-test-"));
  const filePath = path.join(scratchRoot, "not-a-document.json");
  await writeFile(filePath, "<!doctype html><title>not a snapshot</title>");
  try {
    await assert.rejects(
      () => new StaticGraphDataSource({ filePath }).load(),
      (error) => {
        assert.equal(error.message, "StaticGraphDataSource refuses this document: document is not JSON");
        assert.ok(!error.message.includes(filePath), "the refusal names the file path");
        return true;
      },
    );
  } finally {
    await rm(scratchRoot, { recursive: true, force: true });
  }
});

test("constructing a data source with more than one route is refused", () => {
  assert.throws(() => new StaticGraphDataSource({ document: {}, filePath: "irrelevant" }), /exactly one of/);
});

test("constructing a data source with no route is refused", () => {
  assert.throws(() => new StaticGraphDataSource({}), /exactly one of/);
});

/** A key outside an object's closed key set -- the undeclared key the shipped validator passed straight
 *  through, carrying it into the document it handed on -- and the non-enumerable own key that no JSON
 *  document can even carry. Both are refused by the route the key sits at, before an engine or a renderer
 *  is reached. */

test("the undeclared-key negative fixture is refused by name", async () => {
  await assertRefused(await loadNegativeExtraKeyDocument(), /generator_scratch/);
});

test("an undeclared key inside provenance is refused by the route it sits at", async () => {
  const document = await goldenCopy();
  document.provenance.private_source_url = "https://example.invalid/private/scan-0001";
  await assertRefused(document, /provenance carries "private_source_url"/);
});

test("an undeclared key inside a node is refused by the route it sits at", async () => {
  const document = await goldenCopy();
  document.semantic.nodes[0].claim_type = "interpretation";
  await assertRefused(document, /semantic\.nodes\[0\] carries "claim_type"/);
});

test("an undeclared key inside a camera preset is refused by the route it sits at", async () => {
  const document = await goldenCopy();
  document.presentation.camera_presets[0].easing = "linear";
  await assertRefused(document, /presentation\.camera_presets\[0\] carries "easing"/);
});

test("a non-enumerable own key is refused by name, though every enumerable route is clean", async () => {
  const document = await goldenCopy();
  Object.defineProperty(document.provenance, "__private_note", {
    value: "carried into the viewer without ever being stringified",
    enumerable: false,
    writable: false,
    configurable: true,
  });
  assert.deepEqual(Object.keys(document.provenance).includes("__private_note"), false, "the fixture's key is enumerable");
  await assertRefused(document, /provenance carries "__private_note", a key it does not enumerate as its own/);
});

test("a non-enumerable own key at the document's root is refused by name", async () => {
  const document = await goldenCopy();
  Object.defineProperty(document, "__private_note", { value: "smuggled", enumerable: false, configurable: true });
  await assertRefused(document, /the document carries "__private_note", a key it does not enumerate as its own/);
});

/** Port P-2, as carried onto this tree. The two pins it arrived with were `test.skip("DEFECT: …")`: on the
 *  tree they were written against, a document carrying keys outside its own key set -- and one carrying a
 *  hidden, non-enumerable key -- *loaded*, and the defect was that nothing refused either. The hardening
 *  has since closed the key sets at every object the pinned schema closes (`src/closed-key-sets.mjs`,
 *  applied by `validateClosedKeySets` before the engine is reached), so both pins are run here as
 *  ordinary tests, named for the property that now holds, and nothing is skipped. The tests above already
 *  pin the refusals route by route against copies of the golden document; what these two add to them is
 *  the fixture as the port wrote it -- every unlisted key carried at once -- and the one route the
 *  hardening's own tests do not reach, a hidden key inside a node. */

test("the extra-key fixture is refused for each of the three keys it carries, by the route each sits at", async () => {
  // The fixture is the golden document plus exactly the keys it names, so peeling them off one at a time
  // walks the same document down to the golden one: what is refused at each step is refused for the key
  // still left, and never because of one that has already gone.
  const fixture = await loadNegativeExtraKeyDocument();
  await assertRefused(fixture, /the document carries "generator_scratch", a key outside its own closed key set/);

  delete fixture.generator_scratch;
  await assertRefused(fixture, /semantic\.nodes\[0\] carries "claim_type", a key outside its own closed key set/);

  // The walk is depth-first in the schema's own declaration order, so `semantic` is walked before
  // `provenance` and names the node's key first; once it is gone, the provenance key is what is left.
  delete fixture.semantic.nodes[0].claim_type;
  await assertRefused(fixture, /provenance carries "private_source_url", a key outside its own closed key set/);

  delete fixture.provenance.private_source_url;
  const loaded = await new StaticGraphDataSource({ document: fixture }).load();
  assert.deepEqual(loaded, await loadGoldenDocument(), "the fixture, peeled of the keys it names, is no longer the golden document");
});

test("a hidden, non-enumerable key inside a node is refused by name, though every enumerable route is clean", async () => {
  // JSON cannot carry a hidden key, so this one is built the way a producer's in-memory object would
  // carry it: an own property the enumeration of the document's keys never lists.
  const document = await goldenCopy();
  Object.defineProperty(document.semantic.nodes[0], "__private_note", {
    value: { authority: "unrecorded" },
    enumerable: false,
    writable: true,
    configurable: true,
  });
  assert.deepEqual(Object.keys(document.semantic.nodes[0]).includes("__private_note"), false, "the fixture's key is enumerable");
  await assertRefused(document, /semantic\.nodes\[0\] carries "__private_note", a key it does not enumerate as its own/);
});

/** Fields a renderer reads. Every one of these was, before this check, a document that loaded cleanly and
 *  then failed inside `mount`: a raw V8 sentence out of a spread, or a panel that painted nothing at all
 *  and said nothing about it. */

test("a camera preset with no position is refused by name, not by a spread's own error", async () => {
  const document = await goldenCopy();
  delete document.presentation.camera_presets[0].position;
  await assertRefused(document, /camera preset entry "overview" position is not three finite numbers/);
});

test("a camera preset with a two-number position is refused by name instead of painting an empty view", async () => {
  const document = await goldenCopy();
  document.presentation.camera_presets[0].position = [4006, 4755];
  await assertRefused(document, /camera preset entry "overview" position is not three finite numbers/);
});

test("a camera preset carrying a non-number component is refused by name", async () => {
  const document = await goldenCopy();
  document.presentation.camera_presets[0].target = [-586, 163, "207"];
  await assertRefused(document, /camera preset entry "overview" target is not three finite numbers/);
});

test("a camera preset with no target is refused by name", async () => {
  const document = await goldenCopy();
  delete document.presentation.camera_presets[0].target;
  await assertRefused(document, /camera preset entry "overview" target is not three finite numbers/);
});

test("a camera preset with no id is refused by the slot it sits in", async () => {
  const document = await goldenCopy();
  delete document.presentation.camera_presets[0].id;
  await assertRefused(document, /camera preset\[0\] id is not a non-empty string/);
});

test("a camera preset list that is empty is legal: it is refused by nothing", async () => {
  const document = await goldenCopy();
  document.presentation.camera_presets = [];
  const loaded = await new StaticGraphDataSource({ document }).load();
  assert.deepEqual(loaded.presentation.camera_presets, []);
});

test("a node with no recorded position is refused by name, and the sentence says the engine never lays out", async () => {
  const document = await goldenCopy();
  const nodeId = document.semantic.nodes[0].id;
  delete document.presentation.node_positions[nodeId];
  await assertRefused(document, /has no recorded three-number position at presentation\.node_positions/);
});

test("a node whose recorded position is two numbers is refused by name", async () => {
  const document = await goldenCopy();
  const nodeId = document.semantic.nodes[0].id;
  document.presentation.node_positions[nodeId] = [1, 2];
  await assertRefused(document, /has no recorded three-number position/);
});

test("a node whose recorded position carries a null is refused by name", async () => {
  const document = await goldenCopy();
  const nodeId = document.semantic.nodes[0].id;
  document.presentation.node_positions[nodeId] = [1, 2, null];
  await assertRefused(document, /has no recorded three-number position/);
});

test("a node with no label is refused by name", async () => {
  const document = await goldenCopy();
  delete document.semantic.nodes[0].label;
  await assertRefused(document, /label is not a string/);
});

test("a node whose lens_membership is not a list of identifiers is refused by name", async () => {
  const document = await goldenCopy();
  document.semantic.nodes[0].lens_membership = [17];
  await assertRefused(document, /lens_membership carries 17, which is not an identifier/);
});

test("a relation whose control_point is two numbers is refused by name", async () => {
  const document = await goldenCopy();
  // `control_point` is an optional field of a relation, so a document that carries none is legal; one that
  // carries a two-number one is a bend the projection would read as a point nowhere.
  assert.equal(document.semantic.relations.every((candidate) => candidate.control_point === undefined), true);
  document.semantic.relations[0].control_point = [1, 2];
  await assertRefused(document, /control_point is not three finite numbers/);
});

test("a cluster whose node_ids carries a non-identifier is refused by name", async () => {
  const document = await goldenCopy();
  document.presentation.visible_clusters[0].node_ids = ["a", 42];
  await assertRefused(document, /node_ids carries 42, which is not an identifier/);
});

test("a lens state whose emphasis leaves the unit interval is refused by name", async () => {
  const document = await goldenCopy();
  const lensState = document.lens_states.find((candidate) => Object.keys(candidate.emphasis ?? {}).length > 0);
  assert.ok(lensState, "the golden document no longer carries a lens state with an emphasis map");
  const nodeId = Object.keys(lensState.emphasis)[0];
  lensState.emphasis[nodeId] = 4;
  await assertRefused(document, /emphasis for .* is not a finite number within the unit interval/);
});

test("a path whose ordered_node_ids is not an array is refused by name", async () => {
  const document = await goldenCopy();
  document.paths[0].ordered_node_ids = "n1,n2";
  await assertRefused(document, /ordered_node_ids is not an array/);
});

test("a source reference whose locator is missing is refused by name", async () => {
  const document = await goldenCopy();
  delete document.semantic.source_references[0].locator;
  await assertRefused(document, /locator is missing/);
});

test("a byte-range locator without its digest is refused by name", async () => {
  const document = await goldenCopy();
  const source = document.semantic.source_references.find((candidate) => candidate.locator.kind === "byte_range");
  assert.ok(source, "the golden document no longer carries a byte_range locator");
  delete source.locator.content_digest;
  await assertRefused(document, /locator content_digest is not a string/);
});

test("an assertion whose evidence carries a non-identifier is refused by name", async () => {
  const document = await goldenCopy();
  const assertion = document.semantic.assertions.find((candidate) => Array.isArray(candidate.evidence));
  assert.ok(assertion, "the golden document no longer carries an assertion with evidence");
  assertion.evidence = [null];
  await assertRefused(document, /evidence carries null, which is not an identifier/);
});
