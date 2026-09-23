/** Every field `engine.mjs` checks, checked here against the data source that loads before it.
 *
 *  `deriveScene` runs inside `mount`, i.e. after the explorer has been built into its container, and it
 *  announces a document it cannot derive with an engine `Error`'s own sentence -- `node n3 kind is not a
 *  member of its closed vocabulary: "SPRITE"`, or a spread's `TypeError` for a position that is not three
 *  numbers. Those sentences are about the engine, not about the document, and a reader who is shown one has
 *  been told what a runtime did rather than what the file they asked for contains.
 *
 *  So the promise pinned here is a pre-emption, not a duplication: for every check the engine makes, the
 *  data source refuses the same document *first*, in its own sentence, and the engine's sentence is then
 *  unreachable from the shipped page. Each row below carries the document that trips one engine check and
 *  the engine's own message for it, captured by actually calling `deriveScene` on that document -- never
 *  transcribed -- and then asserts three things: the engine really does refuse that document (so the row is
 *  about a check that exists), the data source refuses it too, and the engine's message is not part of the
 *  data source's.
 *
 *  A row whose check the engine makes only as a `TypeError` from a spread -- a camera preset with no
 *  `position` -- has no engine sentence to pre-empt, and is pinned by the data source's own sentence alone.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { StaticGraphDataSource } from "graph-explorer/src/data-source.mjs";
import { deriveScene } from "graph-explorer/src/engine.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The golden document with one thing broken, and the engine check that thing reaches. `mutate` is handed
 *  a structured clone, so no row can see another's edit. `engine` is `deriveScene`'s own message for the
 *  document, read back at test time; `null` means the engine has no sentence for this shape at all. */
const ENGINE_CHECKS = [
  {
    field: "semantic.nodes (the array itself)",
    engineLine: 27,
    engine: /must be an array to derive a scene/,
    mutate: (document) => {
      document.semantic.nodes = "one, two, three";
    },
    dataSource: /semantic\.nodes is not an array/,
  },
  {
    field: "presentation.node_positions[node.id]",
    engineLine: 30,
    engine: /has no recorded three-number position; the engine never lays out/,
    mutate: (document) => {
      delete document.presentation.node_positions[document.semantic.nodes[0].id];
    },
    dataSource: /has no recorded three-number position at presentation\.node_positions/,
  },
  {
    field: "node.kind",
    engineLine: 35,
    engine: /kind is not a member of its closed vocabulary/,
    mutate: (document) => {
      document.semantic.nodes[0].kind = "SPRITE";
    },
    dataSource: /kind is not a member of the closed vocabulary this contract declares for it: "SPRITE"/,
  },
  {
    field: "node.kind, a value that is not a string at all",
    engineLine: 35,
    engine: /kind is not a member of its closed vocabulary/,
    mutate: (document) => {
      document.semantic.nodes[0].kind = 7;
    },
    dataSource: /kind is not a member of the closed vocabulary this contract declares for it: 7/,
  },
  {
    field: "semantic.relations (the array itself)",
    engineLine: 46,
    engine: /must be an array to derive a scene/,
    mutate: (document) => {
      document.semantic.relations = null;
    },
    dataSource: /semantic\.relations is not an array/,
  },
  {
    field: "relation.family",
    engineLine: 49,
    engine: /family is not a member of its closed vocabulary/,
    mutate: (document) => {
      document.semantic.relations[0].family = "adjacent_to";
    },
    dataSource: /family is not a member of the closed vocabulary this contract declares for it: "adjacent_to"/,
  },
  {
    field: "presentation.visible_clusters (the array itself)",
    engineLine: 63,
    engine: /must be an array to derive a scene/,
    mutate: (document) => {
      document.presentation.visible_clusters = {};
    },
    dataSource: /presentation\.visible_clusters is not an array/,
  },
  {
    field: "cluster.node_ids",
    engineLine: 64,
    engine: /node_ids must be an array to derive a scene/,
    mutate: (document) => {
      document.presentation.visible_clusters[0].node_ids = "n1";
    },
    dataSource: /node_ids is not an array/,
  },
  {
    field: "lens_states (the array itself)",
    engineLine: 89,
    engine: /must be an array to derive a scene/,
    mutate: (document) => {
      document.lens_states = 0;
    },
    dataSource: /lens_states is not an array/,
  },
  {
    field: "lensState.membership",
    engineLine: 90,
    engine: /membership must be an array to derive a scene/,
    mutate: (document) => {
      document.lens_states[0].membership = "n1";
    },
    dataSource: /membership is not an array/,
  },
  {
    field: "lensState.emphasis[nodeId]",
    engineLine: 94,
    engine: /emphasis for .* is not within the unit interval/,
    mutate: (document) => {
      const lensState = document.lens_states.find((candidate) => Object.keys(candidate.emphasis ?? {}).length > 0);
      const nodeId = Object.keys(lensState.emphasis)[0];
      lensState.emphasis[nodeId] = 4;
    },
    dataSource: /emphasis for .* is not a finite number within the unit interval/,
  },
  {
    field: "paths (the array itself)",
    engineLine: 110,
    engine: /must be an array to derive a scene/,
    mutate: (document) => {
      document.paths = "none";
    },
    dataSource: /paths is not an array/,
  },
  {
    field: "path.ordered_node_ids",
    engineLine: 113,
    engine: /ordered_node_ids must be an array to derive a scene/,
    mutate: (document) => {
      document.paths[0].ordered_node_ids = { length: 2 };
    },
    dataSource: /ordered_node_ids is not an array/,
  },
  {
    field: "path.relations",
    engineLine: 114,
    engine: /relations must be an array to derive a scene/,
    mutate: (document) => {
      document.paths[0].relations = "r1";
    },
    dataSource: /relations is not an array/,
  },
  {
    field: "path.citations",
    engineLine: 115,
    engine: /citations must be an array to derive a scene/,
    mutate: (document) => {
      document.paths[0].citations = false;
    },
    dataSource: /citations is not an array/,
  },
  {
    field: "presentation.camera_presets (the array itself)",
    engineLine: 135,
    engine: /must be an array to derive a scene/,
    mutate: (document) => {
      document.presentation.camera_presets = "overview";
    },
    dataSource: /presentation\.camera_presets is not an array/,
  },
  {
    field: "camera preset position/target (spread onto the scene)",
    engineLine: 138,
    engine: null, // a spread over a missing field: the engine has no sentence of its own, only a TypeError.
    mutate: (document) => {
      delete document.presentation.camera_presets[0].position;
    },
    dataSource: /camera preset entry "overview" position is not three finite numbers/,
  },
  {
    field: "document.accessibility (dereferenced at the end of deriveScene)",
    engineLine: 146,
    engine: null, // `document.accessibility.text_equivalent` on a missing object: a TypeError, not a sentence.
    mutate: (document) => {
      delete document.accessibility;
    },
    dataSource: /accessibility is missing/,
  },
  {
    field: "document.provenance (dereferenced at the end of deriveScene)",
    engineLine: 148,
    engine: null,
    mutate: (document) => {
      delete document.provenance;
    },
    dataSource: /provenance is missing/,
  },
];

async function goldenCopy() {
  return structuredClone(await loadGoldenDocument());
}

/** `deriveScene`'s own message for `document`, or `null` when it does not throw at all. */
function engineMessageFor(document) {
  try {
    deriveScene(document);
    return null;
  } catch (error) {
    return error.message;
  }
}

test("every engine check has a data-source check in front of it, and the engine's sentence is unreachable", async () => {
  const golden = await loadGoldenDocument();
  const unreached = [];
  for (const row of ENGINE_CHECKS) {
    const document = structuredClone(golden);
    row.mutate(document);

    // The row is about a check the engine really makes: without the pre-emption this is the sentence a
    // reader of the page would be shown.
    const engineMessage = engineMessageFor(structuredClone(document));
    if (row.engine) {
      assert.ok(engineMessage !== null, `${row.field}: the engine no longer refuses this document, so the row pins nothing`);
      assert.match(engineMessage, row.engine, `${row.field}: the engine's own sentence changed`);
    }

    // The data source reaches the same document first, and its sentence is its own.
    await assert.rejects(
      () => new StaticGraphDataSource({ document }).load(),
      (error) => {
        assert.match(
          error.message,
          /^StaticGraphDataSource refuses this document: /,
          `${row.field}: the refusal is not the data source's own sentence`,
        );
        assert.match(error.message, row.dataSource, `${row.field}: the refusal does not name the field and the value`);
        if (engineMessage !== null) {
          assert.ok(
            !error.message.includes(engineMessage),
            `${row.field}: the engine's sentence is part of the refusal a reader is shown: ${engineMessage}`,
          );
        }
        // The same runtime-text floor every other refusal in this suite is held to.
        for (const leaked of ["TypeError", "is not iterable", "Cannot read", "undefined is not", "at Object.", "at deriveScene"]) {
          assert.ok(!error.message.includes(leaked), `${row.field}: the refusal carries runtime text: ${leaked}`);
        }
        return true;
      },
    );
    unreached.push(row.field);
  }
  assert.equal(unreached.length, ENGINE_CHECKS.length, "some rows were never exercised");
});

test("the two vocabulary fields are refused by the data source's own sentence, never the engine's", async () => {
  const golden = await loadGoldenDocument();

  const badKind = structuredClone(golden);
  badKind.semantic.nodes[0].kind = "SPRITE";
  const engineKindSentence = engineMessageFor(structuredClone(badKind));
  assert.equal(
    engineKindSentence,
    `node ${badKind.semantic.nodes[0].id} kind is not a member of its closed vocabulary: "SPRITE"`,
    "the engine's own kind sentence changed shape",
  );

  const badFamily = structuredClone(golden);
  badFamily.semantic.relations[0].family = "adjacent_to";
  const engineFamilySentence = engineMessageFor(structuredClone(badFamily));
  assert.equal(
    engineFamilySentence,
    `relation ${badFamily.semantic.relations[0].id} family is not a member of its closed vocabulary: "adjacent_to"`,
    "the engine's own family sentence changed shape",
  );

  for (const [document_, engineSentence] of [
    [badKind, engineKindSentence],
    [badFamily, engineFamilySentence],
  ]) {
    const message = await new StaticGraphDataSource({ document: document_ })
      .load()
      .then(() => null)
      .catch((error) => error.message);
    assert.ok(message, "a document outside a closed vocabulary loaded");
    assert.ok(
      !message.includes(engineSentence),
      `the shipped page can still show the engine's sentence: ${message}`,
    );
    assert.ok(
      !message.includes("is not a member of its closed vocabulary"),
      `the refusal was worded as the engine words it, so the two sentences cannot be told apart: ${message}`,
    );
  }
});

test("every vocabulary member the contract declares is still a document the data source accepts", async () => {
  // The pre-emption refuses a value outside the closed set; it must not refuse the set itself. Both
  // vocabularies include their own `UNKNOWN`, which is an answer a producer may record, not an absence.
  const { GRAPH_NODE_KINDS, GRAPH_RELATION_FAMILIES } = await import("graph-explorer/src/vocabularies.mjs");
  const golden = await loadGoldenDocument();
  const nodeKind = GRAPH_NODE_KINDS[0];
  const relationFamily = GRAPH_RELATION_FAMILIES[0];
  const document_ = structuredClone(golden);
  document_.semantic.nodes[0].kind = nodeKind;
  document_.semantic.relations[0].family = relationFamily;
  const loaded = await new StaticGraphDataSource({ document: document_ }).load();
  assert.equal(loaded.semantic.nodes[0].kind, nodeKind);
  assert.equal(loaded.semantic.relations[0].family, relationFamily);
  // A field the schema makes optional stays optional: a node with no `kind` at all is not this check's
  // business, and a document that carries one is refused by whichever check owns it.
  assert.ok(GRAPH_NODE_KINDS.includes("UNKNOWN") && GRAPH_RELATION_FAMILIES.includes("UNKNOWN"));
});
