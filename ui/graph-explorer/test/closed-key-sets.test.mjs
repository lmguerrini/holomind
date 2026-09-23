/** Proves `src/closed-key-sets.mjs` is a reading of the pinned contract rather than a table someone typed
 *  once: every closed object the data source enforces is resolved here out of the `GraphSnapshotV1` schema
 *  of the pinned `holo-contracts` checkout, its key set computed the way JSON Schema itself computes one --
 *  a literal `additionalProperties: false` over the object's own `properties`, or an
 *  `unevaluatedProperties: false` over the union of the object's `allOf` branches -- and compared, key for
 *  key, against the table. An object the schema leaves open must be open in the table too, or the data
 *  source would refuse a contract-legal document. A schema the two disagree about fails here, by name,
 *  rather than as a document refused in a browser.
 *
 *  Where that checkout is is not this file's to assume. The root is resolved exactly the way
 *  `tests/contract/contracts.test.mjs` resolves it -- the process environment first, then the repository's
 *  own `.env`, with `contracts/PIN.json` naming the revision and version that make it the pinned checkout
 *  -- and a machine where neither names it has no schema to read: every test below then *skips*, naming
 *  `HOLOCONTRACTS_ROOT` and the pin in its reason. It never fails with `ENOENT` on a path relative to
 *  nothing, and it never quietly passes as though it had read the contract. */

import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { CLOSED_KEY_SETS, closedKeySetAt, closedObjectRoutes } from "graph-explorer/src/closed-key-sets.mjs";

const SNAPSHOT_SCHEMA = "graph_snapshot_v1.schema.json";
const repositoryRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");

/** The value rules of `scripts/contracts_install.sh`'s `.env` reader, mirrored here as they are mirrored in
 *  `tests/contract/contracts.test.mjs`: a trailing ` # comment` is not part of the value, surrounding
 *  quotes are theirs, and what is left is trimmed. */
function parseEnvValue(raw) {
  const commentIndex = raw.search(/\s#/);
  let value = commentIndex === -1 ? raw : raw.slice(0, commentIndex);
  value = value.trim();
  if (value.length >= 2 && value[0] === value[value.length - 1] && (value[0] === '"' || value[0] === "'")) {
    value = value.slice(1, -1);
  }
  return value.trim();
}

function rootNamedByProcessEnvironment() {
  return process.env.HOLOCONTRACTS_ROOT || null;
}

function rootNamedByRepositoryEnvironment() {
  const environment = path.join(repositoryRoot, ".env");
  if (!existsSync(environment)) return null;
  const line = readFileSync(environment, "utf8").split(/\r?\n/).find((item) => item.startsWith("HOLOCONTRACTS_ROOT="));
  if (!line) return null;
  return parseEnvValue(line.slice("HOLOCONTRACTS_ROOT=".length)) || null;
}

/** The pin `contracts/PIN.json` records: the revision and version the checkout must be at to be the one
 *  this table is a reading of. */
function pinnedContract() {
  return JSON.parse(readFileSync(path.join(repositoryRoot, "contracts", "PIN.json"), "utf8"));
}

/** The root this file reads its schema from, or the sentence it skips with.
 *
 *  `null` from both sources is the one case worth naming alone: there is nothing to read and nothing to
 *  compare against, so the tests skip, loudly, naming the variable that would have answered. A root that
 *  *is* named but is not the pinned checkout -- it is not a checkout at all, or it is at another revision
 *  or version -- is the same kind of answer for the same reason: reading some other schema and comparing
 *  the table against it would be a measurement of the wrong contract, so it is named and skipped rather
 *  than read. */
function pinnedSchemaDirectory() {
  const named = rootNamedByProcessEnvironment() ?? rootNamedByRepositoryEnvironment();
  const pin = pinnedContract();
  if (named === null) {
    return {
      skip: `HOLOCONTRACTS_ROOT is unset and the repository's own .env does not name it, so the pinned contract schema cannot be read and this table cannot be compared against it; set HOLOCONTRACTS_ROOT to the holo-contracts checkout at ${pin.revision} (version ${pin.version}) to run these tests`,
    };
  }
  let revision = null;
  try {
    revision = execFileSync("git", ["-C", named, "rev-parse", "HEAD"], { encoding: "utf8" }).trim();
  } catch {
    revision = null;
  }
  const versionPath = path.join(named, "VERSION");
  const version = existsSync(versionPath) ? readFileSync(versionPath, "utf8").trim() : null;
  const mismatch =
    revision !== pin.revision
      ? `it is at revision ${revision ?? "unknown"}, not the pinned ${pin.revision}`
      : version !== pin.version
        ? `it is at version ${version ?? "unknown"}, not the pinned ${pin.version}`
        : null;
  if (mismatch) {
    return {
      skip: `the HOLOCONTRACTS_ROOT checkout is not the pinned holo-contracts one -- ${mismatch} (contracts/PIN.json) -- so the schema here is not the schema this table is a reading of; the tests read the pinned schema or none`,
    };
  }
  return { schemaDirectory: path.join(named, "schemas") };
}

const pinned = pinnedSchemaDirectory();
const SKIP = pinned.skip ?? false;
const schemaDirectory = pinned.schemaDirectory;

const cache = new Map();

async function loadSchemaFile(name) {
  if (!cache.has(name)) {
    cache.set(name, JSON.parse(await readFile(path.join(schemaDirectory, name), "utf8")));
  }
  return cache.get(name);
}

/** Resolves a JSON Schema `$ref` -- `file.json#/a/b` or `#/$defs/a` -- against the file it appears in, and
 *  then again for as long as the resolved value is itself another `$ref`. Returns the value and the file
 *  it now lives in, because a `$ref` that crossed a file boundary keeps resolving against its new home. */
async function resolveRef(node, file) {
  let current = node;
  let currentFile = file;
  const seen = new Set();
  while (current && typeof current === "object" && typeof current.$ref === "string") {
    const ref = current.$ref;
    if (seen.has(`${currentFile}|${ref}`)) {
      throw new Error(`the schema's $ref cycle returned to ${ref} in ${currentFile}`);
    }
    seen.add(`${currentFile}|${ref}`);
    const [filePart, pointer = ""] = ref.split("#");
    const targetFile = filePart === "" ? currentFile : filePart;
    let target = await loadSchemaFile(targetFile);
    for (const step of pointer.split("/").filter((part) => part !== "")) {
      target = target[decodeURIComponent(step.replace(/~1/g, "/").replace(/~0/g, "~"))];
      if (target === undefined) throw new Error(`the schema's $ref ${ref} does not resolve in ${targetFile}`);
    }
    current = target;
    currentFile = targetFile;
  }
  return { schema: current, file: currentFile };
}

/** Every property this schema object declares, following `$ref` and `allOf`: in JSON Schema a sibling
 *  `properties` and the `properties` of each `allOf` branch all apply to the same instance, which is why
 *  an object written as `allOf` + `unevaluatedProperties` closes over their union. */
async function declaredProperties(node, file, properties = new Map()) {
  if (!node || typeof node !== "object") return properties;
  const { schema: resolved, file: resolvedFile } = await resolveRef(node, file);
  for (const [name, property] of Object.entries(resolved.properties ?? {})) {
    if (!properties.has(name)) properties.set(name, { schema: property, file: resolvedFile });
  }
  for (const branch of resolved.allOf ?? []) {
    await declaredProperties(branch, resolvedFile, properties);
  }
  return properties;
}

/** The key set `node` closes, or `undefined` where it closes nothing. Both spellings of closure in this
 *  schema count: `additionalProperties: false` closes over the schema object's own `properties`, and
 *  `unevaluatedProperties: false` closes over everything the object's own applicators evaluated, which
 *  here is its `properties` plus every `allOf` branch's. */
async function closedKeySetOf(node, file) {
  const { schema: resolved, file: resolvedFile } = await resolveRef(node, file);
  if (!resolved || typeof resolved !== "object") return undefined;
  const closed = resolved.additionalProperties === false || resolved.unevaluatedProperties === false;
  if (!closed) return undefined;
  return [...(await declaredProperties(resolved, resolvedFile)).keys()];
}

/** Walks one route of `closedObjectRoutes()` down the schema: `a.b[]` names property `b` of `a`'s element
 *  schema, and a bare `a` names property `a`. */
async function schemaAtRoute(route) {
  let current = { schema: await loadSchemaFile(SNAPSHOT_SCHEMA), file: SNAPSHOT_SCHEMA };
  for (const step of route === "" ? [] : route.split(".")) {
    const element = /^(.*)\[\]$/.exec(step);
    if (element) {
      const property = (await declaredProperties(current.schema, current.file)).get(element[1]);
      assert.ok(property, `the schema has no property ${element[1]} at ${route}`);
      const { schema: resolved, file } = await resolveRef(property.schema, property.file);
      assert.ok(resolved.items, `the schema's ${element[1]} is not an array at ${route}`);
      current = { schema: resolved.items, file };
    } else {
      const property = (await declaredProperties(current.schema, current.file)).get(step);
      assert.ok(property, `the schema has no property ${step} at ${route}`);
      current = { schema: property.schema, file: property.file };
    }
  }
  return current;
}

test("the pinned schema is the one this table reads: it closes its root and declares these eight keys", { skip: SKIP }, async () => {
  const schema = await loadSchemaFile(SNAPSHOT_SCHEMA);
  assert.equal(schema.additionalProperties, false, "the pinned snapshot schema is no longer closed at its root");
  assert.deepEqual([...Object.keys(schema.properties)].sort(), [...CLOSED_KEY_SETS.keys].sort());
});

test("every closed object of the table matches the pinned schema's own key set, key for key", { skip: SKIP }, async () => {
  const routes = closedObjectRoutes();
  assert.ok(routes.includes(""), "the walk no longer reaches the document itself");
  assert.ok(routes.includes("semantic.assertions[].epistemic_axes"), "the walk no longer descends through an allOf");
  assert.ok(routes.length >= 19, `the walk found only ${routes.length} objects`);
  for (const route of routes) {
    const { schema, file } = await schemaAtRoute(route);
    const expected = await closedKeySetOf(schema, file);
    const actual = closedKeySetAt(route);
    assert.deepEqual(
      actual === undefined ? undefined : [...actual].sort(),
      expected === undefined ? undefined : [...expected].sort(),
      `${route === "" ? "the document" : route} disagrees with the pinned schema`,
    );
  }
});

test("the two objects the schema leaves open are left open here too", { skip: SKIP }, async () => {
  for (const route of ["presentation.node_positions", "lens_states[].emphasis"]) {
    const { schema, file } = await schemaAtRoute(route);
    assert.equal(await closedKeySetOf(schema, file), undefined, `${route} is closed by the pinned schema`);
    assert.equal(closedKeySetAt(route), undefined, `${route} is closed by the table`);
  }
});

test("the schema closes the objects the data source enforces, not fewer: the list is not silently empty", { skip: SKIP }, async () => {
  const closed = [];
  for (const route of closedObjectRoutes()) {
    const { schema, file } = await schemaAtRoute(route);
    if ((await closedKeySetOf(schema, file)) !== undefined) closed.push(route === "" ? "the document" : route);
  }
  assert.deepEqual(closed, [
    "the document",
    "semantic",
    "semantic.nodes[]",
    "semantic.nodes[].epistemic",
    "semantic.nodes[].epistemic.epistemic_axes",
    "semantic.relations[]",
    "semantic.source_references[]",
    "semantic.source_references[].locator",
    "semantic.source_references[].locator.human_anchor",
    "semantic.assertions[]",
    "semantic.assertions[].epistemic_axes",
    "semantic.assertions[].temporal",
    "presentation",
    "presentation.camera_presets[]",
    "presentation.visible_clusters[]",
    "lens_states[]",
    "paths[]",
    "provenance",
    "accessibility",
  ]);
});
