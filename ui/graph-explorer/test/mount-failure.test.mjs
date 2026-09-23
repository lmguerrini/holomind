/** A mount that fails leaves nothing behind. Before this, a draw that threw *after* the scaffold had been
 *  appended left a half-built explorer in the container -- the root, its frames, its canvases and its
 *  listeners all still there, wired to a draw that throws every time -- and the refusal the page then
 *  showed sat *under* it, below the fold.
 *
 *  The failure has to happen after the append to reach that path, and it now takes a host to produce
 *  one: the data source refuses every malformed document before `mount` is reached
 *  (`test/data-source.test.mjs`), and `mount` now answers a document that records no
 *  camera preset with a notice instead of throwing (`test/no-camera-preset.test.mjs`). So these tests hand
 *  `mount` a host that cannot draw -- a 2D canvas context that throws the moment the renderer takes it --
 *  which is exactly the shape of the original failure from `mount`'s side: the scaffold is up, the
 *  container has been written to, and the first draw does not finish. The malformed document is kept as a
 *  control below, and it is honest about what it shows: such a document now fails inside `deriveScene`,
 *  before anything is appended, so it proves the container is untouched rather than that it was cleaned. */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";
import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** A host whose 2D canvas context throws as soon as a renderer asks for it: the one remaining way to make
 *  `mount` fail after `container.appendChild(root)` has already run. Everything else about the host is the
 *  ordinary double, so the scaffold -- frames, label layer, listeners, observer -- is built exactly as it
 *  is for a host that works, and only the draw fails. */
function hostWithLayout() {
  const { document: doc, container } = createFakeContainer({ hostBox: () => ({ width: 620, height: 420 }) });
  return { document: withA2DContextThatThrows(doc), container };
}

function hostWithoutLayout() {
  const { document: doc, container } = createFakeContainer();
  return { document: withA2DContextThatThrows(doc), container };
}

/** The same host with the one difference that matters to the two tests below: it can draw. A host that
 *  cannot is what makes `mount` take its failure path, so it can never answer the question those tests
 *  ask -- whether that path tears down an explorer that mounted, or whether `unmount` survives being
 *  called twice. That question needs a mount that succeeded, and therefore a host whose 2D canvas hands
 *  out a context. */
function hostThatDraws() {
  return createFakeContainer({ hostBox: () => ({ width: 620, height: 420 }) });
}

function withA2DContextThatThrows(doc) {
  const createElement = doc.createElement;
  doc.createElement = (tag) => {
    const element = createElement(tag);
    if (tag !== "canvas") return element;
    const getContext = element.getContext;
    element.getContext = (kind) => {
      if (kind === "2d") throw new Error("this host cannot give the explorer a 2D context");
      return getContext(kind);
    };
    return element;
  };
  return doc;
}

test("a draw that throws after the scaffold went up leaves the container empty", async () => {
  const document = await loadGoldenDocument();
  const { container } = hostWithLayout();
  assert.throws(() => mount(container, { document, reducedMotion: true }), /cannot give the explorer a 2D context/);
  assert.equal(container.children.length, 0, "a half-mounted explorer was left in the container");
});

test("a failed mount leaves the container empty even for a host that reports no layout", async () => {
  const document = await loadGoldenDocument();
  const { container } = hostWithoutLayout();
  assert.throws(() => mount(container, { document, reducedMotion: true }));
  assert.equal(container.children.length, 0, "a half-mounted explorer was left in the container");
});

test("a failed mount removes the listeners it had already attached", async () => {
  const document = await loadGoldenDocument();
  const { container, document: doc } = hostWithLayout();
  assert.throws(() => mount(container, { document, reducedMotion: true }));
  // The window `resize` listener was attached before the first draw threw. If it were still attached, this
  // dispatch would call back into a draw that throws, and the test would fail with that error instead of
  // reaching its own assertion.
  assert.doesNotThrow(() => doc.defaultView.dispatch("resize"));
  assert.equal(container.children.length, 0);
});

test("an unvalidated document the engine itself refuses leaves the container untouched", async () => {
  // The control, and it is a control rather than the proof: with the data source's own checks in place this
  // document never reaches `mount`, and mounting it directly fails inside `deriveScene` -- before the
  // scaffold is appended, so the container is empty for a reason that has nothing to do with the failure
  // path. It is here so that a future change to the derivation order cannot quietly turn it into the
  // post-append case without this file noticing.
  const document = await loadGoldenDocument();
  delete document.presentation.camera_presets[0].position;
  const { container } = hostWithLayout();
  assert.throws(() => mount(container, { document, reducedMotion: true }));
  assert.equal(container.children.length, 0);
});

test("a mount that succeeds is not torn down by the failure path: the explorer it returns still works", async () => {
  const document = await loadGoldenDocument();
  const { container } = hostThatDraws();
  const explorer = mount(container, { document, reducedMotion: true });
  // The failure path is the same `unmount`, run from the catch at the end of `mount`. Had it run for a
  // mount that returned, the root would be gone from the container and every method below would be wired
  // to a scaffold nothing is in -- which is what this asserts against, by using the explorer afterwards.
  assert.equal(container.children.length, 1);
  const selected = explorer.select("hm.primitive.yijing.trigrams.qian");
  assert.equal(selected.found, true);
  explorer.unmount();
  assert.equal(container.children.length, 0);
});

test("unmount is callable twice, and the second call is not an error", async () => {
  const document = await loadGoldenDocument();
  const { container } = hostThatDraws();
  const explorer = mount(container, { document, reducedMotion: true });
  explorer.unmount();
  assert.doesNotThrow(() => explorer.unmount());
  assert.equal(container.children.length, 0);
});
