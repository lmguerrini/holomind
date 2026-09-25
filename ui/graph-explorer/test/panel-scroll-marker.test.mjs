/** A box that holds more than it can show says so, at rest, without being touched.
 *
 *  Under the composition `panel-fit.test.mjs` checks, the panel column is the page's one scroll container
 *  and the provenance drawer -- the one panel longer than the column's whole band -- is capped and given a
 *  container of its own. Both are boxes a reader has to scroll, and a box a reader has to scroll is a box
 *  that has to *say* so: a host whose scrollbars are overlays draws none at rest, and a panel standing
 *  whole with its content cut off below the fold reads exactly like a panel that simply ends. So the page
 *  paints its own marker beside each of those two boxes, and paints it from nothing but the box's own three
 *  numbers: how tall it is, how tall its content is, and where in that content it is scrolled to.
 *
 *  Three things about that are easy to get subtly wrong, and this file pins all three. The bar must not be
 *  a child of the box it marks -- an absolutely positioned child of a scroll container scrolls with the
 *  content, so a bar placed inside would be thrown off the edge it exists to report the moment a reader
 *  used it -- which is why the deck's bar is a grid item of the deck's own cell and the drawer's bar is a
 *  sibling of the drawer's own container. The thumb must be the box's own share of its content and sit at
 *  the box's own read of where the reader is, so it says both how much is showing and where: at the top
 *  only at the top, at the bottom only at the bottom. And a box that does *not* overflow must be marked as
 *  not overflowing and given no thumb geometry at all, so a bar that disappears cannot leave a stale
 *  reading behind it.
 *
 *  What the two elements look like -- the hues, the width, the hiding rule -- is `explorer.css`'s and is
 *  checked there (`panel-fit.test.mjs`). What this file checks is what `mount` builds, places and paints. */

import { test } from "node:test";
import assert from "node:assert/strict";

import { mount } from "graph-explorer/src/mount.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

const SEED_ID = "hm.primitive.yijing.trigrams.qian";
const MARKER = "graph-explorer-scroll-marker";
const THUMB = "graph-explorer-scroll-marker-thumb";
const DRAWER_SCROLL = "graph-explorer-provenance-drawer-scroll";

/** A host that lays the two views out and leaves every box a test assigns to stand: the frames answer with
 *  a real box so `mount` builds them, and the deck and the drawer's own container are left to the test,
 *  which states their `clientHeight` and `scrollHeight` directly -- this double has no layout engine, and a
 *  test of what is painted from an overflow should say what the overflow is. */
function hosted() {
  const boxFor = (element) => {
    if (element.className === "graph-explorer-view-2d-frame") return { width: 529, height: 768 };
    if (element.className === "graph-explorer-view-3d-frame") return { width: 726, height: 446 };
    return null;
  };
  const { container, document: fakeDocument } = createFakeContainer({ hostBox: boxFor });
  container.clientWidth = 1264;
  container.clientHeight = 784;
  return { container, fakeDocument };
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** The deck's own marker: the one that is a child of the root rather than of the deck. */
function deckMarkerOf(container) {
  const root = container.children[0];
  const marker = root.children.find((child) => child.className === MARKER) ?? null;
  assert.ok(marker, "the root carries no scroll marker of its own, so a deck holding more than its box says nothing at rest");
  return marker;
}

/** The geometry the page's own rule gives a marker, written here from the rule rather than from the
 *  module: the thumb is the box's share of its content, held to at least a visible 16px and to at most the
 *  box itself, and placed at the reader's fraction of the distance the box has left to scroll. */
function thumbGeometry(client, content, scrollTop) {
  const span = Math.max(Math.min(16, client), (client * client) / content);
  const scrolled = Math.max(0, Math.min(scrollTop, content - client));
  return { span, top: (scrolled / (content - client)) * (client - span) };
}

/** One box, stated the way a browser would report it: how tall it is, how tall its content is, and where
 *  in that content the reader is. */
function boxOf(clientHeight, scrollHeight, scrollTop = 0) {
  return { clientHeight, scrollHeight, scrollTop };
}

function paint(element, box) {
  element.clientHeight = box.clientHeight;
  element.scrollHeight = box.scrollHeight;
  element.scrollTop = box.scrollTop;
  element.dispatch("scroll", {});
}

test("the deck's marker is the root's own child, hidden at rest, and painted from the deck's own three numbers", async () => {
  const { container } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const root = container.children[0];
    const deck = findByClass(container, "graph-explorer-panels");
    const marker = deckMarkerOf(container);
    // The bar stands in the deck's own cell, not inside the deck.
    assert.equal(root.children[3], marker, "the deck's marker is not the root's fourth child, where the stylesheet's own rule places it");
    assert.ok(!walk(deck).includes(marker), "the deck's marker is inside the box it marks, so it would scroll away from the edge it reports the moment a reader used it");
    assert.equal(marker.children.length, 1, "the marker is not exactly a bar with a thumb in it");
    assert.equal(marker.children[0].className, THUMB, "the marker's one child is not the thumb");
    assert.ok(root.children.includes(deck), "the deck is not a child of the root at all");

    // A deck whose content is exactly its box: marked as not overflowing, and given no thumb geometry at
    // all -- a bar hidden by the stylesheet with a height still written inside it is a reading left over
    // from a state the box is no longer in.
    paint(deck, boxOf(313.6, 313.6));
    assert.equal(marker.getAttribute("data-overflow"), "false", "a deck whose content is exactly its box was reported as overflowing");
    assert.equal(marker.children[0].style.height, "", "a deck that does not overflow was left with a thumb height to hide");
    assert.equal(marker.children[0].style.top, "", "a deck that does not overflow was left with a thumb position to hide");

    // The deck as the page carries it on arrival at 1280x800: 419px of panels in a 313.6px band.
    paint(deck, boxOf(313.6, 419));
    assert.equal(marker.getAttribute("data-overflow"), "true", "a deck holding 419px of panels in a 313.6px box was not reported as overflowing");
    const arrival = thumbGeometry(313.6, 419, 0);
    assert.equal(marker.children[0].style.height, `${arrival.span}px`, "the thumb is not the deck's own share of its content");
    assert.equal(marker.children[0].style.top, "0px", "the thumb is not at the top of a bar the deck has not been scrolled in");
    assert.ok(
      arrival.span > 16 && arrival.span < 313.6,
      "this fixture no longer exercises the share rule rather than its floor",
    );
  } finally {
    explorer.unmount();
  }
});

test("a marker is painted for a box that overflows, not for the engine's own rounding", async () => {
  const { container } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const deck = findByClass(container, "graph-explorer-panels");
    const marker = deckMarkerOf(container);
    // Fractionally taller is the layout engine's own rounding, not a scroll a reader could make.
    paint(deck, boxOf(300, 300.4));
    assert.equal(marker.getAttribute("data-overflow"), "false", "a deck 0.4px taller than its box was reported as overflowing: a bar drawn for a scroll nobody can make");
    paint(deck, boxOf(300, 300.6));
    assert.equal(marker.getAttribute("data-overflow"), "true", "a deck 0.6px taller than its box was reported as fitting");
    // A box with no height at all -- a hidden panel, or one the host has not laid out yet -- is not an
    // overflow however tall its content is: there is no bar to draw beside a box with no box.
    paint(deck, boxOf(0, 419));
    assert.equal(marker.getAttribute("data-overflow"), "false", "a deck with no height of its own was reported as overflowing");
  } finally {
    explorer.unmount();
  }
});

test("the thumb says how much of the box is showing and where in it the reader is", async () => {
  const { container } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const deck = findByClass(container, "graph-explorer-panels");
    const marker = deckMarkerOf(container);
    const thumb = marker.children[0];
    // A quarter of the content showing in a 300px box: a thumb a quarter of the bar.
    paint(deck, boxOf(300, 1200, 0));
    assert.equal(thumb.style.height, "75px", "a box showing a quarter of its content did not get a quarter-height thumb");
    assert.equal(thumb.style.top, "0px", "the thumb left the top of the bar while the box was at its top");
    // Half way through the 900px the box has left to scroll: half way down the 225px the thumb has left to move.
    paint(deck, boxOf(300, 1200, 450));
    assert.equal(thumb.style.top, "112.5px", "the thumb does not sit at the reader's own fraction of the distance the box has left to scroll");
    // At the bottom only at the bottom: the thumb's own bottom edge reaches the box's.
    paint(deck, boxOf(300, 1200, 900));
    assert.equal(thumb.style.top, "225px", "the thumb does not reach the bottom of the bar when the box is scrolled to its bottom");
    assert.equal(
      Number.parseFloat(thumb.style.top) + Number.parseFloat(thumb.style.height),
      300,
      "the thumb runs past the bottom of the box it belongs to",
    );
    // A list far longer than its box: the share rule would draw a hairline, so the floor holds it visible.
    paint(deck, boxOf(120, 4000, 0));
    assert.equal(thumb.style.height, "16px", "a very long list was given a thumb too short to see, or one longer than the rule allows");
    paint(deck, boxOf(120, 4000, 3880));
    assert.equal(thumb.style.top, "104px", "the shortest thumb does not still report the bottom of the box it belongs to");
    // A scroll position outside what the box can reach -- a host mid-layout, or a resize that shrank the
    // content -- is clamped rather than believed: the thumb never leaves the bar.
    paint(deck, boxOf(120, 4000, -50));
    assert.equal(thumb.style.top, "0px", "a negative scroll position put the thumb above the bar");
    paint(deck, boxOf(120, 4000, 99999));
    assert.equal(thumb.style.top, "104px", "a scroll position past the box's own end put the thumb below the bar");
  } finally {
    explorer.unmount();
  }
});

test("the drawer a selection opens is capped inside a container of its own with the marker outside it", async () => {
  const { container } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const drawer = findByClass(container, "graph-explorer-provenance-drawer");
    assert.ok(drawer, "the mounted scaffold carries no provenance drawer for a selection to report to");
    assert.equal(drawer.children.length, 0, "the drawer carries furniture before anything was selected, so `:empty` cannot take it out of the deck");
    assert.equal(findByClass(container, MARKER), deckMarkerOf(container), "the only marker on an unselected page is not the deck's");

    assert.ok(explorer.select(SEED_ID).found, "the fixture no longer carries the node this check selects");
    const scroller = findByClass(container, DRAWER_SCROLL);
    const marker = walk(drawer).find((element) => element.className === MARKER) ?? null;
    assert.ok(scroller, "the selected node's definition list is not inside a scroll container of its own, so the drawer's cap has nothing to scroll");
    assert.ok(marker, "the drawer carries no marker, so a definition list longer than its cap says nothing at rest");
    assert.ok(scroller.children.some((child) => child.tagName === "dl"), "the drawer's own container holds no definition list");
    assert.ok(!walk(scroller).includes(marker), "the drawer's marker is inside the container that scrolls, so it would move with the list instead of standing at the panel's edge");
    assert.equal(walk(drawer).includes(scroller) && walk(drawer).includes(marker), true, "the drawer's container or its marker is outside the panel it belongs to");
    assert.equal(drawer.children.length, 2, "the capped drawer is not exactly its own container and its marker");

    // The drawer at the height a browser measured for a selected node: 438.59px of definition list in a cap
    // cut from the deck's band (237.6px at 1280x800).
    paint(scroller, boxOf(237.6, 438.59, 0));
    assert.equal(marker.getAttribute("data-overflow"), "true", "a capped drawer holding more than its cap was not reported as overflowing");
    const capped = thumbGeometry(237.6, 438.59, 0);
    assert.equal(marker.children[0].style.height, `${capped.span}px`, "the drawer's thumb is not the panel's own share of its list");
    assert.equal(marker.children[0].style.top, "0px", "the drawer's thumb is not at the top of a list scrolled to its top");
    // Scrolling the drawer's own container moves its own thumb -- and leaves the deck's marker alone, since
    // the deck itself has not moved.
    const deckMarker = deckMarkerOf(container);
    paint(findByClass(container, "graph-explorer-panels"), boxOf(313.6, 419));
    const deckThumbTop = deckMarker.children[0].style.top;
    paint(scroller, boxOf(237.6, 438.59, 201));
    assert.equal(marker.children[0].style.top, `${thumbGeometry(237.6, 438.59, 201).top}px`, "scrolling the drawer's own container did not move its own thumb");
    assert.equal(deckMarker.children[0].style.top, deckThumbTop, "scrolling the drawer moved the deck's own thumb, which no deck scroll had moved");
  } finally {
    explorer.unmount();
  }
});

test("a selection the controller does not find leaves neither a container nor a marker behind", async () => {
  const { container } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    explorer.select(SEED_ID);
    assert.ok(findByClass(container, DRAWER_SCROLL), "the fixture no longer opens a drawer at all");
    const drawer = findByClass(container, "graph-explorer-provenance-drawer");
    const missing = explorer.select("not-a-node-this-document-carries");
    assert.equal(missing.found, false, "the fixture grew a node that does not exist, so this check pins nothing");
    assert.equal(drawer.children.length, 0, "a selection nothing was found for left a container or a marker in the drawer");
    assert.equal(findByClass(container, DRAWER_SCROLL), null, "a selection nothing was found for left the drawer's container on the page");
    assert.equal(
      walk(drawer).some((element) => element.className === MARKER),
      false,
      "a selection nothing was found for left an affordance beside a panel `:empty` takes out of the deck",
    );
  } finally {
    explorer.unmount();
  }
});

test("a draw repaints the markers, so a panel that grew is marked without the reader scrolling anything", async () => {
  const { container, fakeDocument } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  try {
    const deck = findByClass(container, "graph-explorer-panels");
    const marker = deckMarkerOf(container);
    // The state a reader arrives in: panels that fit, marked as fitting.
    paint(deck, boxOf(600, 419));
    assert.equal(marker.getAttribute("data-overflow"), "false", "the arrival deck was reported as overflowing at a box it fits in");
    // A control panel grows -- the omitted-evidence sentence, a longer legend -- and the next draw is what
    // reports it. Nothing about the reader's own scrolling is involved: the box's numbers changed.
    deck.scrollHeight = 900;
    fakeDocument.defaultView.dispatch("resize", {});
    assert.equal(marker.getAttribute("data-overflow"), "true", "a draw after the deck's content grew left the page saying the deck fits");
    assert.ok(
      Number.parseFloat(marker.children[0].style.height) > 0,
      "the deck was reported as overflowing with no thumb height to show for it",
    );
  } finally {
    explorer.unmount();
  }
});

test("unmount takes both boxes' scroll listeners with the rest of the scaffold", async () => {
  const { container, fakeDocument } = hosted();
  const explorer = mount(container, { document: await loadGoldenDocument(), reducedMotion: true });
  const deck = findByClass(container, "graph-explorer-panels");
  explorer.select(SEED_ID);
  const scroller = findByClass(container, DRAWER_SCROLL);
  assert.ok(scroller, "the fixture no longer opens a drawer, so this check would only cover the deck");
  assert.equal(deck.listenerCount("scroll"), 1, "the deck carries no scroll listener, so a reader's own scrolling never repaints its marker");
  assert.equal(scroller.listenerCount("scroll"), 1, "the drawer's container carries no scroll listener, so a reader's own scrolling never repaints its marker");
  explorer.unmount();
  assert.equal(deck.listenerCount("scroll"), 0, "unmount left the deck's scroll listener attached");
  assert.equal(scroller.listenerCount("scroll"), 0, "unmount left the drawer's container listening");
  assert.equal(walk(container).length, 1, "unmount left something in the container");
  // And a repaint after the teardown is a no-op rather than a throw: the listener is gone, and the boxes it
  // would paint from are gone with it.
  fakeDocument.defaultView.dispatch("resize", {});
});
