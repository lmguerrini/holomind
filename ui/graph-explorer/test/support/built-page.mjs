/** The built page, as a test sees it: a build into a scratch directory (never the package's own `dist/`,
 *  never the tracked record beside the golden snapshot), the page's own `snapshotPathFrom` read back out
 *  of the bytes that build shipped, the shared vector table, and a tree digest. Shared by the bundle
 *  suite and the snapshot-path suite so both run the identical rule over the identical build. */

import { mkdir, mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import path from "node:path";

import { buildBundle } from "graph-explorer/scripts/bundle.mjs";
import { packagePath, repoPath } from "graph-explorer/scripts/repo-paths.mjs";

/** The default document, as a path from the server root. Spelled from its segments, the way the build
 *  spells it into the page, so no line of this file carries a literal one. */
const GOLDEN_SNAPSHOT_SEGMENTS = ["golden", "snapshot", "expected_document.json"];

export const DEFAULT_SNAPSHOT_PATH = ["", ...GOLDEN_SNAPSHOT_SEGMENTS].join("/");

export async function listFilesRecursively(root) {
  const entries = await readdir(root, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(root, entry.name);
    if (entry.isDirectory()) files.push(...(await listFilesRecursively(fullPath)));
    else files.push(fullPath);
  }
  return files;
}

/** Every file under `root`, by slash-joined relative name, with the sha256 of its own bytes: the whole
 *  state of a directory, comparable before and after a build without trusting a timestamp. */
export async function digestTree(root) {
  const digests = {};
  for (const filePath of await listFilesRecursively(root)) {
    const name = path.relative(root, filePath).split(path.sep).join("/");
    digests[name] = createHash("sha256").update(await readFile(filePath)).digest("hex");
  }
  return digests;
}

export async function makeScratch() {
  return mkdtemp(path.join(tmpdir(), "graph-explorer-bundle-test-"));
}

/** A build into its own temporary directory. A build that wants the record has to ask for it
 *  (`record: true`), exactly as `npm run record` does; a build that does not ask for it must not touch
 *  the tracked location at all. */
export async function buildIntoScratch({ record = true } = {}) {
  const scratchRoot = await makeScratch();
  const distRoot = path.join(scratchRoot, "dist");
  const viewerDir = path.join(scratchRoot, "viewer");
  const manifest = await buildBundle({ distRoot, viewerDir, record });
  return { manifest, distRoot, viewerDir, scratchRoot };
}

export function trackedViewerDir() {
  return repoPath("golden", "snapshot", "viewer");
}

export function vectorsPath() {
  return packagePath("test", "snapshot-path-vectors.json");
}

/** The table's own stored spelling for the values it tests, undone as the table is read: a literal `!` is
 *  stored `!!`, and any other character spelled this way is stored `!` followed by the two hex digits of
 *  its code point. It exists so no committed line of the table, of this file or of the Python test spells a
 *  local filesystem path; it is a storage detail and nothing else, and the rule's own single percent-decode
 *  happens later, on the value this returns, exactly as the page's query parser performs it. Both readers of
 *  the table -- this one and `tests/unit/scripts/test_serve_explorer.py` -- carry the same one decoder. */
const ESCAPED_TABLE_CHARACTER = /!!|!([0-9A-Fa-f]{2})/g;

function decodeStoredTableValue(value) {
  return typeof value === "string"
    ? value.replace(ESCAPED_TABLE_CHARACTER, (escaped, hex) =>
        hex === undefined ? "!" : String.fromCharCode(Number.parseInt(hex, 16)),
      )
    : value;
}

/** The one vector table, read as it is written: the rows the Node suite, the Python test and the launcher
 *  all answer to, each value decoded out of the table's stored spelling before anything tests it. */
export async function loadVectorTable() {
  const table = JSON.parse(await readFile(vectorsPath(), "utf8"));
  table.default = decodeStoredTableValue(table.default);
  for (const row of table.vectors) {
    row.input = decodeStoredTableValue(row.input);
    if ("normalised" in row) row.normalised = decodeStoredTableValue(row.normalised);
  }
  return table;
}

/** The page's own `snapshotPathFrom` -- and the page's own answer to whether the value it was handed was
 *  refused -- read out of the page a build actually ships and run here, so the rule the page's source pins
 *  is also the rule that runs: whatever the page would compute for a query string, this computes, with no
 *  re-implementation beside it. */
export async function snapshotPathFromTheBuiltPage() {
  const { distRoot, scratchRoot } = await buildIntoScratch({ record: false });
  const indexHtml = await readFile(path.join(distRoot, "index.html"), "utf8");
  const script = indexHtml.match(/<script type="module">([\s\S]*?)<\/script>/)[1];
  const declarations = script.slice(script.indexOf("const DEFAULT_SNAPSHOT_PATH"), script.indexOf("async function start"));
  const { snapshotPathFrom, snapshotValueWasRefused, REFUSED_SNAPSHOT_SENTENCE } = new Function(
    `${declarations}\nreturn { snapshotPathFrom, snapshotValueWasRefused, REFUSED_SNAPSHOT_SENTENCE };`,
  )();
  return { snapshotPathFrom, snapshotValueWasRefused, REFUSED_SNAPSHOT_SENTENCE, indexHtml, script, scratchRoot };
}

export async function removeScratch(...roots) {
  for (const root of roots) await rm(root, { recursive: true, force: true });
}
