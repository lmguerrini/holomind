/** A `?snapshot=` value the rule refuses is a decision the page makes on the reader's behalf, and it has
 *  to say so.
 *
 *  Falling back to the default document for a parameter that names nothing is not the same act as falling
 *  back for a parameter that named something the rule would not fetch: the first is what an unparameterised
 *  page does, and the second is a refusal a reader asked for by name. Until this, the two looked identical
 *  -- the page drew the golden document either way and said nothing -- so a reader who mistyped a path, or
 *  who was handed a link whose parameter had been mangled, could not tell a refusal from a default.
 *
 *  The notice is one fixed sentence the page itself owns. It names the refusal and what the page did
 *  instead, and it never carries the refused value: that value is arbitrary bytes a caller chose, and
 *  echoing it into the DOM -- even escaped -- would put a stranger's text on the page. Both halves are
 *  pinned here: the sentence, read out of the page a build actually ships and run over the rule's own
 *  inputs, and the fact that nothing but the sentence is ever written.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { loadVectorTable, removeScratch, snapshotPathFromTheBuiltPage, DEFAULT_SNAPSHOT_PATH } from "./support/built-page.mjs";

test("the built page answers the rule's own vector table the same way it always did", async () => {
  const { snapshotPathFrom, snapshotValueWasRefused, REFUSED_SNAPSHOT_SENTENCE, scratchRoot } = await snapshotPathFromTheBuiltPage();
  try {
    const table = await loadVectorTable();
    assert.ok(table.vectors.length >= 60, "the shared vector table shrank");
    for (const row of table.vectors) {
      const search = `?snapshot=${row.input}`;
      const path = snapshotPathFrom(search);
      const refused = snapshotValueWasRefused(search);
      if (row.expect === "accepted") {
        assert.equal(path, row.normalised, `the page no longer fetches exactly what it tested for ${JSON.stringify(row.input)}`);
        assert.equal(refused, false, `the page reports an accepted value as refused: ${JSON.stringify(row.input)}`);
      } else {
        assert.equal(path, DEFAULT_SNAPSHOT_PATH, `the page did not fall back for ${JSON.stringify(row.input)}`);
        if (row.input === "") {
          // `?snapshot=` is the one rejected row the page cannot tell from an absent parameter: the query
          // parser hands back the same empty string for both, and a page asked for nothing has nothing to
          // report. It falls back exactly as an unparameterised page does, and says nothing -- which is
          // the row's own meaning, and the reason the notice is keyed on a value that is present.
          assert.equal(snapshotValueWasRefused(`?snapshot=${row.input}`), false);
          assert.equal(snapshotValueWasRefused(""), false);
          continue;
        }
        assert.equal(refused, true, `the page falls back silently for ${JSON.stringify(row.input)}`);
      }
    }
    // A page with no parameter at all is not a page whose value was refused: nothing was asked for.
    for (const search of ["", "?other=1", "?snapshot=", "?"]) {
      assert.equal(snapshotValueWasRefused(search), false, `an absent parameter was reported as a refusal: ${JSON.stringify(search)}`);
    }
    // The sentence itself: it names the refusal and the fallback, and it is fixed text.
    assert.match(REFUSED_SNAPSHOT_SENTENCE, /\?snapshot=/);
    assert.match(REFUSED_SNAPSHOT_SENTENCE, /refused/);
    assert.match(REFUSED_SNAPSHOT_SENTENCE, /default snapshot was loaded instead/);
  } finally {
    await removeScratch(scratchRoot);
  }
});

test("the page writes the sentence and nothing else: a refused value never reaches the DOM", async () => {
  const { indexHtml, script, scratchRoot } = await snapshotPathFromTheBuiltPage();
  try {
    assert.ok(
      indexHtml.includes("graph-explorer-refused-snapshot"),
      "the built page carries no element class for the refusal notice",
    );
    assert.ok(
      indexHtml.includes("notice.textContent = REFUSED_SNAPSHOT_SENTENCE;"),
      "the page does not write its own fixed sentence into the notice",
    );
    assert.ok(
      indexHtml.includes("const REFUSED_SNAPSHOT_SENTENCE ="),
      "the page carries no fixed sentence for a refused value",
    );
    assert.ok(
      script.includes("snapshotValueWasRefused(window.location.search)"),
      "the page never asks whether its own value was refused",
    );
    // The one way the value could reach the page: interpolated or assigned into the notice, or into the
    // error the page shows. Neither may appear; the sentence is a constant.
    for (const forbidden of [
      /textContent\s*=\s*[^;]*\brefused\b[^;]*\+/,
      /REFUSED_SNAPSHOT_SENTENCE\s*\+/,
      /textContent\s*=\s*[^;]*\brequested\b/,
      /\$\{[^}]*requested[^}]*\}/,
    ]) {
      assert.ok(!forbidden.test(script), `the page interpolates a refused value into its own text: ${forbidden}`);
    }
    // And the value itself is not smuggled into the notice's element id or class either.
    assert.ok(!/graph-explorer-refused-snapshot-/.test(script), "the refusal notice is named after the value it refuses");
  } finally {
    await removeScratch(scratchRoot);
  }
});

test("the notice is put where a reader can see it, in both outcomes of a start-up", async () => {
  const { script, scratchRoot } = await snapshotPathFromTheBuiltPage();
  try {
    // The success path: at the head of the mounted explorer's panel deck, not merely appended to the
    // container. The deck is the budgeted row of panels under the two views and the page's own scroll
    // container, so the notice is the first thing in it -- a reader who scrolls the panels meets the
    // refusal before any panel -- and it never takes a cell of the root's own grid, where it would be
    // re-cutting the rows the composition froze.
    assert.ok(
      script.includes('mounted.querySelector(".graph-explorer-panels")'),
      "the refusal notice does not look for the mounted explorer's panel deck",
    );
    assert.ok(script.includes("deck.prepend(notice)"), "the refusal notice is not placed where it is read first");
    // The failure path states it too, after the failure sentence.
    const failurePath = script.slice(script.indexOf("container.appendChild(failure)"));
    assert.ok(
      failurePath.includes("showRefusedSnapshotNotice()"),
      "a failed start-up says nothing about the refused value it fell back from",
    );
  } finally {
    await removeScratch(scratchRoot);
  }
});
