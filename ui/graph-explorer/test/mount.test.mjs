import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

test("mount refuses a container missing the minimal DOM contract", () => {
  assert.throws(() => mount({}), /appendChild and ownerDocument/);
});

test("mount refuses to run without an already-loaded document", () => {
  const { container } = createFakeContainer();
  assert.throws(() => mount(container), /options\.document/);
});

test("mount builds its scaffold inside the given container and unmount tears it down", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });
  assert.equal(container.children.length, 1);
  const root = container.children[0];
  const tags = root.children.map((child) => child.tagName);
  assert.deepEqual(tags.sort(), ["canvas", "canvas", "div", "div", "div", "div", "div"].sort());
  explorer.unmount();
  assert.equal(container.children.length, 0);
});

test("select finds a real node and reports its provenance", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const result = explorer.select("hm.primitive.yijing.trigrams.qian");
  assert.equal(result.found, true);
  assert.ok(result.sources.length > 0);
});

test("selectRelation finds a real relation and reports its provenance", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const relationId = document.semantic.relations.find((relation) => relation.family !== "encodes").id;
  const result = explorer.selectRelation(relationId);
  assert.equal(result.found, true);
  assert.equal(result.id, relationId);
});

test("selecting a relation outside the dataset shows the explicit notice and invents nothing", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const result = explorer.selectRelation("not-a-real-relation-id");
  assert.equal(result.found, false);
  assert.match(result.notice, /not in this dataset/);
});

test("selecting a node outside the dataset shows the explicit notice and invents nothing", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const result = explorer.select("not-a-real-node-id");
  assert.equal(result.found, false);
  assert.match(result.notice, /not in this dataset/);
});

test("expand opens a seed's precomputed layers one at a time", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const first = explorer.expand("hm.primitive.yijing.trigrams.qian");
  const second = explorer.expand("hm.primitive.yijing.trigrams.qian");
  assert.equal(first.layer, 1);
  assert.equal(second.layer, 2);
});

test("replay labels a path CURATED or DERIVED from its own narration", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  const curatedPathId = document.paths.find((path) => path.narration.startsWith("CURATED")).id;
  const result = explorer.replay(curatedPathId);
  assert.equal(result.provenance, "CURATED");
});

test("compare with an unknown lens id is refused", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const explorer = mount(container, { document });
  assert.throws(() => explorer.compare(["not-a-real-lens"]), /unknown lens id/);
});

test("keyboard navigation cycles selection with ArrowRight", async () => {
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  mount(container, { document });
  const root = container.children[0];
  root.dispatch("keydown", { key: "ArrowRight" });
  const drawer = root.children.find((child) => child.className === "graph-explorer-provenance-drawer");
  assert.ok(drawer.textContent.length > 0);
});
