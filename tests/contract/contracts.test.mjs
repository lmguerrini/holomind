import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const repositoryRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");

// Mirrors the value rules of scripts/contracts_install.sh's .env reader and tests/contract/conftest.py.
function parseEnvValue(raw) {
  const commentIndex = raw.search(/\s#/);
  let value = commentIndex === -1 ? raw : raw.slice(0, commentIndex);
  value = value.trim();
  if (value.length >= 2 && value[0] === value[value.length - 1] && (value[0] === '"' || value[0] === "'")) {
    value = value.slice(1, -1);
  }
  return value.trim();
}

function contractsRoot() {
  if (process.env.HOLOCONTRACTS_ROOT) return process.env.HOLOCONTRACTS_ROOT;
  const environment = path.join(repositoryRoot, ".env");
  if (fs.existsSync(environment)) {
    const line = fs.readFileSync(environment, "utf8").split(/\r?\n/).find((item) => item.startsWith("HOLOCONTRACTS_ROOT="));
    if (line) {
      const value = parseEnvValue(line.slice("HOLOCONTRACTS_ROOT=".length));
      if (value) return value;
    }
  }
  throw new Error("HOLOCONTRACTS_ROOT is unset; configure the pinned checkout");
}

const root = contractsRoot();
const pin = JSON.parse(fs.readFileSync(path.join(repositoryRoot, "contracts/PIN.json"), "utf8"));
const revision = execFileSync("git", ["-C", root, "rev-parse", "HEAD"], { encoding: "utf8" }).trim();
if (revision !== pin.revision) {
  throw new Error("HOLOCONTRACTS_ROOT is not at the pinned revision");
}
const status = execFileSync("git", ["-C", root, "status", "--porcelain"], { encoding: "utf8" });
if (status.trim()) {
  throw new Error("HOLOCONTRACTS_ROOT checkout is not clean; the pinned checkout must have no local changes");
}
const version = fs.readFileSync(path.join(root, "VERSION"), "utf8").trim();
if (version !== pin.version) {
  throw new Error("HOLOCONTRACTS_ROOT does not have the pinned version");
}
const validatorPath = path.join(root, "typescript/dist/src/validate.js");
if (!fs.existsSync(validatorPath)) {
  throw new Error("The holo-contracts TypeScript distribution is absent; build the checkout before running this suite.");
}

// The distribution lives under the git-ignored typescript/dist/ of the checkout, so checkout
// cleanliness says nothing about it. Every file the suite requires (directly or transitively,
// following only local relative requires) is instead attested by content: it must be listed in
// the tracked contracts/TS_BUILD.json (the reproducible build of the pinned revision) with a
// matching sha256, or the suite would be exercising a distribution nobody can vouch for.
function sha256(filePath) {
  return crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
}

function localRequires(filePath) {
  const text = fs.readFileSync(filePath, "utf8");
  const requirePattern = /require\((["'])(\.[^"']+)\1\)/g;
  const dependencies = new Set();
  let match;
  while ((match = requirePattern.exec(text)) !== null) {
    let resolved = path.resolve(path.dirname(filePath), match[2]);
    if (!resolved.endsWith(".js")) resolved += ".js";
    dependencies.add(resolved);
  }
  return dependencies;
}

function distDependenciesOf(entryPath) {
  const visited = new Set();
  const queue = [entryPath];
  while (queue.length) {
    const current = queue.pop();
    if (visited.has(current)) continue;
    visited.add(current);
    for (const dependency of localRequires(current)) queue.push(dependency);
  }
  return visited;
}

const build = JSON.parse(fs.readFileSync(path.join(repositoryRoot, "contracts/TS_BUILD.json"), "utf8"));
if (build.revision !== pin.revision) {
  throw new Error("contracts/TS_BUILD.json records a build of a revision other than the pinned one.");
}

const distRoot = path.join(root, "typescript/dist");
for (const distFile of distDependenciesOf(validatorPath)) {
  const relative = path.relative(distRoot, distFile).split(path.sep).join("/");
  const recordedDigest = build.files[relative];
  if (recordedDigest === undefined) {
    throw new Error(`${relative} is not covered by the recorded build of the pinned revision (contracts/TS_BUILD.json).`);
  }
  const observedDigest = sha256(distFile);
  if (observedDigest !== recordedDigest) {
    throw new Error(
      `${relative}: recorded digest ${recordedDigest} does not match observed digest ${observedDigest}; ` +
        "the distribution does not match the recorded build of the pinned revision.",
    );
  }
}

const lockPath = path.join(root, "typescript/package-lock.json");
const lock = JSON.parse(fs.readFileSync(lockPath, "utf8"));
const lockedTypescript = lock.packages && lock.packages["node_modules/typescript"] && lock.packages["node_modules/typescript"].version;
const lockedAjv = lock.packages && lock.packages["node_modules/ajv"] && lock.packages["node_modules/ajv"].version;
if (lockedTypescript !== build.compiler.typescript) {
  throw new Error("typescript/package-lock.json records a typescript version other than the recorded build's compiler.");
}
if (lockedAjv !== build.runtime_dependencies.ajv) {
  throw new Error("typescript/package-lock.json records an ajv version other than the recorded build's runtime dependency.");
}

const installedAjvPath = path.join(root, "typescript/node_modules/ajv/package.json");
if (!fs.existsSync(installedAjvPath)) {
  throw new Error("typescript/node_modules/ajv is absent; install the checkout's TypeScript dependencies before running this suite.");
}
const installedAjv = JSON.parse(fs.readFileSync(installedAjvPath, "utf8"));
if (installedAjv.version !== build.runtime_dependencies.ajv) {
  throw new Error("typescript/node_modules/ajv does not match the recorded build's runtime dependency version.");
}

const { loadDocument, validate } = createRequire(import.meta.url)(validatorPath);
const fixturesRoot = path.join(repositoryRoot, "contracts/fixtures");
const manifest = JSON.parse(fs.readFileSync(path.join(fixturesRoot, "FIXTURES.json"), "utf8"));

test("TypeScript validator reproduces all fixture outcomes", () => {
  for (const entry of manifest.fixtures) {
    const document = loadDocument(fs.readFileSync(path.join(fixturesRoot, entry.path)));
    assert.equal(validate(document, entry.schema).length === 0, entry.expect === "accept", entry.path);
  }
});

// The produced golden specification lives under this repository's own golden directory rather than
// the shared contracts fixtures (which must stay portable to the contracts repository, where no
// such golden exists), so it is validated here in its own right: the same pinned TypeScript
// validator, the same stem the shared accept fixture carries, and the expectation that a document
// this project stands behind is accepted -- not merely the Python-side validator's word for it.
test("TypeScript validator accepts the produced golden specification", () => {
  const goldenRoot = path.join(repositoryRoot, "golden/specification");
  const document = loadDocument(fs.readFileSync(path.join(goldenRoot, "expected_document.json")));
  const errors = validate(document, "artifact_specification_v1");
  assert.equal(errors.length, 0, JSON.stringify(errors));
  const runRecord = JSON.parse(fs.readFileSync(path.join(goldenRoot, "expected_run_record.json"), "utf8"));
  assert.equal(document.provenance.holomind_run_ref, runRecord.digest);
});

// The same canonicalisation the Python side digests through, written a second time in this language
// from the same rule: keys sorted, no whitespace between them, non-ASCII left as the characters
// themselves. Two implementations of one rule agree here or the binding below is not a binding.
function sortKeysDeep(value) {
  if (Array.isArray(value)) return value.map(sortKeysDeep);
  if (value !== null && typeof value === "object") {
    const sorted = {};
    for (const key of Object.keys(value).sort()) sorted[key] = sortKeysDeep(value[key]);
    return sorted;
  }
  return value;
}

function canonicalSha256(value) {
  return crypto.createHash("sha256").update(Buffer.from(JSON.stringify(sortKeysDeep(value)), "utf8")).digest("hex");
}

// The handoff manifest is bound to the golden specification, that document's own snapshot reference
// and the run record beside it. Its digests are recomputed here rather than read: the digest of the
// document with the run reference removed from its provenance, the digest of the record's payload
// with its own digest removed, and the digest of the manifest's payload with the manifest digest
// removed. The document and the snapshot reference are put to the pinned validator in this language
// as well, so its word for the handoff's two inputs is not the Python validator's word alone.
test("TypeScript validator accepts the golden snapshot reference and the manifest digests recompute", () => {
  const handoffRoot = path.join(repositoryRoot, "fixtures/handoff");
  const handoffText = fs.readFileSync(path.join(handoffRoot, "expected_manifest.json"), "utf8");
  const handoff = JSON.parse(handoffText);
  const goldenRoot = path.join(repositoryRoot, "golden/specification");
  const document = loadDocument(fs.readFileSync(path.join(goldenRoot, "expected_document.json")));
  const record = JSON.parse(fs.readFileSync(path.join(goldenRoot, "expected_run_record.json"), "utf8"));

  const specificationErrors = validate(document, "artifact_specification_v1");
  assert.equal(specificationErrors.length, 0, JSON.stringify(specificationErrors));
  const referenceErrors = validate(document.graph_snapshot_reference, "graph_snapshot_reference_v1");
  assert.equal(referenceErrors.length, 0, JSON.stringify(referenceErrors));
  assert.deepEqual(handoff.graph_snapshot_reference, document.graph_snapshot_reference);

  const provenance = { ...document.provenance };
  delete provenance.holomind_run_ref;
  assert.equal(handoff.specification_ref.sha256, canonicalSha256({ ...document, provenance }));
  assert.equal(handoff.specification_ref.id, document.id);
  assert.equal(handoff.specification_ref.version, document.version);

  const recordPayload = { ...record };
  delete recordPayload.digest;
  assert.equal(handoff.run_ref, canonicalSha256(recordPayload));
  assert.equal(handoff.run_ref, document.provenance.holomind_run_ref);
  assert.equal(handoff.derivation_key, document.provenance.derivation_key);
  assert.equal(handoff.corpus_revision_id, document.provenance.corpus_revision_id);
  assert.equal(handoff.produced_at, record.produced_at);
  assert.equal(handoff.generator_version, record.generator_version);

  const manifestPayload = { ...handoff };
  delete manifestPayload.manifest_sha256;
  assert.equal(handoff.manifest_sha256, canonicalSha256(manifestPayload));

  assert.equal(handoffText, JSON.stringify(sortKeysDeep(handoff), null, 2) + "\n");
});
