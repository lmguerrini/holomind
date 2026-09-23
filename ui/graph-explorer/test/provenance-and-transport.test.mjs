/** Two defect classes the page has to answer for, one in what it renders and one in how it loads.
 *
 *  A citation whose locator is a `human_anchor`. The pinned schema gives a `source_reference` two
 *  locator shapes, and `human_anchor` is the one a source without a digital byte offset is cited by:
 *  an object of four optional string fields (`page`, `folio`, `section`, `line`). The drawer renders a
 *  citation field by field; an object handed to a text node would read `[object Object]`, which is not a
 *  citation a reader can act on. There were two defects here, and the second is the one that hid the
 *  first: `hasLocator` admitted only `byte_range`, so a `human_anchor` citation never reached the drawer
 *  at all -- the `[object Object]` was unreachable, which is not the same as fixed. Both are pinned
 *  below: the citation reaches the drawer, and it arrives as the fields it records.
 *
 *  A transport failure. `fetch` rejecting (offline, a dropped connection, a request the browser
 *  refuses) is the one load failure whose own text belongs to the browser -- `Failed to fetch` -- rather
 *  than to this module, and it escaped as a raw `TypeError`. Every sentence the page can show for a failed
 *  load has to be the data source's own, so the rejection is caught and re-stated by name, with the path
 *  that could not be reached.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { StaticGraphDataSource } from "graph-explorer/src/data-source.mjs";
import { mount } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const REFUSAL_PREFIX = "StaticGraphDataSource refuses this document: ";

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** The golden document with the first relation's own assertion re-cited to a source whose locator is a
 *  `human_anchor` -- the contract's own shape for a source that has no byte offset to point at. The
 *  relation keeps its id, its family and its endpoints, so which node cites it does not move. */
async function documentWithHumanAnchorCitation() {
  const document_ = structuredClone(await loadGoldenDocument());
  const relation = document_.semantic.relations[0];
  const assertionId = relation.n_ary_configuration_ref ?? relation.id;
  const assertion = document_.semantic.assertions.find((candidate) => candidate.id === assertionId);
  assert.ok(assertion, "the golden document no longer carries the assertion the first relation cites");
  const source = document_.semantic.source_references[0];
  assert.ok(source, "the golden document no longer carries a source reference");
  source.locator = { kind: "human_anchor", human_anchor: { page: "12", folio: "3r", section: "Notes", line: "7" } };
  assertion.evidence = [source.id];
  delete relation.n_ary_configuration_ref;
  return { document_, relation, source };
}

test("a human_anchor citation reaches the drawer, rendered as the fields the contract shapes it by", async () => {
  const { document_, relation, source } = await documentWithHumanAnchorCitation();
  // The data source accepts this document: a `human_anchor` locator is legal, and it is not a byte_range.
  const loaded = await new StaticGraphDataSource({ document: document_ }).load();
  assert.equal(loaded.semantic.source_references[0].locator.kind, "human_anchor");

  const { container } = createFakeContainer();
  const explorer = mount(container, { document: loaded, reducedMotion: true });
  try {
    const result = explorer.select(relation.source);
    assert.equal(result.found, true, "the node the relation starts at was not found");
    const drawer = findByClass(container, "graph-explorer-provenance-drawer");
    assert.ok(drawer, "the explorer built no drawer");
    const text = drawer.textContent;
    assert.ok(text.includes(source.id), `the citation was dropped from the drawer: ${text}`);
    assert.ok(!text.includes("[object Object]"), `a legal citation was rendered as an opaque object: ${text}`);
    for (const [field, value] of Object.entries({ page: "12", folio: "3r", section: "Notes", line: "7" })) {
      assert.ok(text.includes(`human_anchor ${field}`), `the drawer does not name the anchor's ${field}: ${text}`);
      assert.ok(text.includes(value), `the drawer does not show the anchor's ${field}: ${text}`);
    }
  } finally {
    explorer.unmount();
  }
});

test("a byte-range citation is untouched, and a locator with nothing to point at is still left out", async () => {
  const { document_ } = await documentWithHumanAnchorCitation();
  const relation = document_.semantic.relations[0];
  // A second source, cited by the same assertion, whose locator names no anchor at all: the shape a
  // projector may leave behind, and one the drawer has nothing to show for. It must stay out of the
  // drawer rather than appearing as an empty term or an object.
  const empty = structuredClone(document_.semantic.source_references[0]);
  empty.id = "citation.empty-anchor";
  empty.locator = { kind: "human_anchor" };
  document_.semantic.source_references.push(empty);
  const assertionId = relation.id;
  const assertion = document_.semantic.assertions.find((candidate) => candidate.id === assertionId);
  assertion.evidence = [...assertion.evidence, empty.id];

  const loaded = await new StaticGraphDataSource({ document: document_ }).load();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document: loaded, reducedMotion: true });
  try {
    explorer.select(relation.source);
    const text = findByClass(container, "graph-explorer-provenance-drawer").textContent;
    assert.ok(!text.includes("[object Object]"), `the drawer rendered a locator as an opaque object: ${text}`);
    assert.ok(!text.includes(empty.id), `a locator with no anchor was shown as a citation: ${text}`);
    // The golden document's own byte-range citations reach the same drawer, unchanged.
    assert.ok(text.includes("content_digest"), `the byte-range citations stopped rendering: ${text}`);
    assert.ok(text.includes("start_byte–end_byte"), `the byte-range citations stopped rendering: ${text}`);
  } finally {
    explorer.unmount();
  }
});

test("a fetch that rejects is reported in the data source's own sentence, never the browser's", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    throw new TypeError("Failed to fetch");
  };
  try {
    await assert.rejects(
      () => new StaticGraphDataSource({ url: "same-origin-snapshot.json" }).load(),
      (error) => {
        assert.ok(error.message.startsWith(REFUSAL_PREFIX), `the refusal is not the data source's own sentence: ${error.message}`);
        assert.ok(!error.message.includes("Failed to fetch"), `the browser's own text reached the page: ${error.message}`);
        assert.ok(!error.message.includes("TypeError"), `a runtime's own name reached the page: ${error.message}`);
        assert.match(error.message, /same-origin-snapshot\.json/, "the refusal does not name the path that could not be reached");
        assert.match(error.message, /did not reach the server/, "the refusal does not say what happened");
        return true;
      },
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("a body that cannot be read is refused for that reason, not as a parse failure", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    text: async () => {
      throw new Error("network error");
    },
  });
  try {
    await assert.rejects(
      () => new StaticGraphDataSource({ url: "same-origin-snapshot.json" }).load(),
      (error) => {
        assert.ok(error.message.startsWith(REFUSAL_PREFIX), `the refusal is not the data source's own sentence: ${error.message}`);
        assert.match(error.message, /could not be read/);
        assert.ok(!error.message.includes("network error"), `the transport's own text reached the page: ${error.message}`);
        return true;
      },
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("a response that is not ok is refused with the status, in the data source's own sentence", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: false, status: 404 });
  try {
    await assert.rejects(
      () => new StaticGraphDataSource({ url: "same-origin-snapshot.json" }).load(),
      (error) => {
        assert.ok(error.message.startsWith(REFUSAL_PREFIX));
        assert.match(error.message, /returned status 404/);
        return true;
      },
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
