/** AC4's keyboard half, made checkable: a control on the shipped page is operated by the keyboard, and
 *  the check that says so goes red for a panel wired for the pointer alone.
 *
 *  The panels exist so a reader can act; a native `<button>` is what makes that reachable by Tab and by
 *  Enter, and the whole of a control's behaviour hangs off one `click` listener. The older check for this
 *  dispatched `click` twice with payloads no handler reads -- it would have passed just as well against a
 *  panel that had been wired `pointerdown`-only, which is exactly the regression AC4 exists to exclude.
 *  What replaces it drives the browser's own activation: `pressKey` delivers the `keydown` a focused button
 *  receives for Enter or Space and then, unless a handler prevented it, the `click` the browser fires for
 *  that keypress -- a click with no pointer on it at all. A control listening for `click` is activated; a
 *  control listening for `pointerdown` is not.
 *
 *  The canary is the other half of the claim and the reason the check above is worth anything: the same
 *  document mounted into a host that attaches every `click` a module asks for as a `pointerdown` instead --
 *  `createFakeContainer({ pointerOnly: true })`, the regression itself, mountable on demand -- takes the
 *  same keypresses and changes nothing at all. So the ordinary-host check is shown to be capable of
 *  failing: it fails on precisely the wiring that was missing.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { NO_LENS_STATE_SENTENCE, mount } from "graph-explorer/src/mount.mjs";

import { createFakeContainer, pressKey } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

/** Every button inside `panel`, in document order -- the order Tab reaches them in. */
function buttonsIn(panel) {
  return walk(panel).filter((element) => element.tagName === "button");
}

/** What the panel says its own controls did, in the words a reader reads. */
function sentenceOf(panel) {
  return findByClass(panel, "graph-explorer-control-status").textContent;
}

/** The controller's own answer to the last activation a panel drove, read back off the panel. */
function resultOf(panel) {
  return JSON.parse(findByClass(panel, "graph-explorer-control-result").textContent);
}

/** Which lenses the panel shows as chosen, off the controls' own `aria-pressed` rather than off any
 *  variable this file keeps: what a reader is told is what is asserted. */
function pressedLensIds(panel) {
  return buttonsIn(panel)
    .filter((button) => button.getAttribute("aria-pressed") === "true")
    .map((button) => button.textContent);
}

function mounted(container, document_) {
  const explorer = mount(container, { document: document_, reducedMotion: true });
  const lens = findByClass(container, "graph-explorer-lens-controls");
  const canvas2D = findByClass(container, "graph-explorer-view-2d");
  return { explorer, lens, canvas2D, context: canvas2D.getContext("2d") };
}

test("an Enter and a Space at a focused control are that control's own act: its state changes and the frame is redrawn", async () => {
  const document_ = await loadGoldenDocument();
  const { container } = createFakeContainer();
  const { explorer, lens, context } = mounted(container, document_);
  try {
    const buttons = buttonsIn(lens);
    assert.ok(buttons.length >= 2, "the lens panel carries fewer than the two controls this check presses at");
    assert.deepEqual(pressedLensIds(lens), [], "a lens is shown as chosen before any control was pressed");
    const idle = sentenceOf(lens);
    assert.notEqual(idle, "", "the lens panel says nothing at all before a control is pressed");

    // Enter, at the first control.
    const beforeEnter = context.arcs.length;
    pressKey(buttons[0], "Enter");
    assert.deepEqual(
      pressedLensIds(lens),
      [buttons[0].textContent],
      "Enter at a focused lens control did not change the control's own state",
    );
    assert.ok(context.arcs.length > beforeEnter, "Enter at a lens control did not redraw the frame");
    assert.notEqual(sentenceOf(lens), idle, "the panel's own sentence did not follow the activation");
    assert.deepEqual(
      resultOf(lens).lensIds,
      [buttons[0].textContent],
      "the panel does not carry the controller's own answer to the activation Enter drove",
    );

    // Space, at the second -- the other key a button responds to, and a control the first press left alone.
    const beforeSpace = context.arcs.length;
    pressKey(buttons[1], " ");
    assert.deepEqual(
      pressedLensIds(lens),
      [buttons[0].textContent, buttons[1].textContent],
      "Space at a focused lens control did not change the control's own state",
    );
    assert.ok(context.arcs.length > beforeSpace, "Space at a lens control did not redraw the frame");
    assert.deepEqual(
      resultOf(lens).lensIds,
      [buttons[0].textContent, buttons[1].textContent],
      "the panel's controller answer does not name both lenses the two keypresses chose",
    );

    // A key that is not one of the two a button answers to is delivered and does nothing: no control in
    // the panel answers to it, and none is left half-pressed by it.
    const beforeTab = context.arcs.length;
    pressKey(buttons[0], "Tab");
    assert.equal(context.arcs.length, beforeTab, "a key no button answers to redrew the frame");
    assert.deepEqual(pressedLensIds(lens), [buttons[0].textContent, buttons[1].textContent]);
  } finally {
    explorer.unmount();
  }
});

test("the same keypresses into a panel wired for the pointer alone change nothing -- the canary for the check above", async () => {
  const document_ = await loadGoldenDocument();
  // The regression itself: every `click` this module attaches is attached as a `pointerdown`, so a keypress
  // -- which produces a click and never a pointer press -- reaches no handler at all.
  const { container } = createFakeContainer({ pointerOnly: true });
  const { explorer, lens, context } = mounted(container, document_);
  try {
    const buttons = buttonsIn(lens);
    assert.ok(buttons.length >= 2, "the lens panel carries fewer than the two controls this check presses at");
    // The rewrite really happened, so the canary is about the wiring and not about a document with no
    // controls: this button listens for the pointer, and for nothing a keyboard can produce.
    assert.equal(buttons[0].listenerCount("click"), 0, "the pointer-only host left the control listening for a click");
    assert.ok(buttons[0].listenerCount("pointerdown") > 0, "the pointer-only host did not wire the control to the pointer");

    const idle = sentenceOf(lens);
    const before = context.arcs.length;
    pressKey(buttons[0], "Enter");
    pressKey(buttons[1], " ");
    assert.deepEqual(pressedLensIds(lens), [], "a keypress changed the state of a control wired for the pointer alone");
    assert.equal(context.arcs.length, before, "a keypress redrew the frame through a control wired for the pointer alone");
    assert.equal(sentenceOf(lens), idle, "a keypress moved the sentence of a panel wired for the pointer alone");
    assert.equal(
      findByClass(lens, "graph-explorer-control-result").textContent,
      "",
      "a keypress recorded a controller answer for a control wired for the pointer alone",
    );

    // And the pointer is the path such a panel does answer to -- so the canary's silence is the wiring's
    // doing, not a panel that is dead to every input.
    buttons[0].dispatch("pointerdown", {});
    assert.deepEqual(pressedLensIds(lens), [buttons[0].textContent], "the pointer-only panel does not answer the pointer either");
  } finally {
    explorer.unmount();
  }
});

test("a control pressed by pointer and one pressed by key draw the same frame", async () => {
  const document_ = await loadGoldenDocument();
  const byPointer = createFakeContainer();
  const byKeyboard = createFakeContainer();
  const pointer = mounted(byPointer.container, document_);
  const keyboard = mounted(byKeyboard.container, document_);
  try {
    const pointerButton = buttonsIn(pointer.lens)[0];
    const keyboardButton = buttonsIn(keyboard.lens)[0];
    assert.equal(pointerButton.textContent, keyboardButton.textContent, "the two mounts do not carry the same first control");

    const pointerMarker = pointer.context.arcs.length;
    pointerButton.dispatch("click", { pointerType: "mouse", detail: 1 });
    const keyboardMarker = keyboard.context.arcs.length;
    pressKey(keyboardButton, "Enter");

    assert.deepEqual(
      keyboard.context.arcs.slice(keyboardMarker),
      pointer.context.arcs.slice(pointerMarker),
      "the control's keyboard activation drew a different frame from its pointer activation",
    );
    assert.equal(sentenceOf(keyboard.lens), sentenceOf(pointer.lens), "the two activations left the panels saying different things");
    assert.deepEqual(resultOf(keyboard.lens), resultOf(pointer.lens), "the two activations left the controller with different answers");
  } finally {
    pointer.explorer.unmount();
    keyboard.explorer.unmount();
  }
});

test("a panel with no lens states says so, and carries no control a key could be pressed at", async () => {
  // The empty panel is the one state in which the keyboard claim could quietly become vacuous: no buttons,
  // no presses, no wiring to be wrong. It is checked in words instead -- the panel states what the document
  // does not record, and there is nothing to press.
  const document_ = await loadGoldenDocument();
  const withoutLenses = structuredClone(document_);
  withoutLenses.lens_states = [];
  const { container } = createFakeContainer();
  const { explorer, lens } = mounted(container, withoutLenses);
  try {
    assert.equal(buttonsIn(lens).length, 0, "a document with no lens states still carries controls to press");
    // The panel's caption is where a panel with nothing to offer says so; its status sentence is about what
    // is chosen, and stands -- honestly -- at "nothing is".
    assert.equal(
      findByClass(lens, "graph-explorer-control-label").textContent,
      NO_LENS_STATE_SENTENCE,
      "the empty lens panel does not say what the document lacks",
    );
    assert.notEqual(sentenceOf(lens), "", "the empty lens panel's status says nothing at all");
  } finally {
    explorer.unmount();
  }
});
