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
