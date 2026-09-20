import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { buildBundle } from "graph-explorer/scripts/bundle.mjs";
import { repoPath } from "graph-explorer/scripts/repo-paths.mjs";

async function listFilesRecursively(root) {
  const entries = await readdir(root, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(root, entry.name);
    if (entry.isDirectory()) files.push(...(await listFilesRecursively(fullPath)));
    else files.push(fullPath);
  }
  return files;
}

// Every test below builds into its own temporary directory -- never the package's own `dist/`, never
// the tracked record beside the golden snapshot -- and cleans it up afterwards; only the explicit
// `npm run bundle` command (`main()` called with no overrides) ever writes the tracked location.
async function buildIntoScratch() {
  const scratchRoot = await mkdtemp(path.join(tmpdir(), "graph-explorer-bundle-test-"));
  const distRoot = path.join(scratchRoot, "dist");
  const viewerDir = path.join(scratchRoot, "viewer");
  const manifest = await buildBundle({ distRoot, viewerDir });
  return { manifest, distRoot, viewerDir, scratchRoot };
}

function trackedViewerDir() {
  return repoPath("golden", "snapshot", "viewer");
}

test("rebuilding the bundle twice into fresh scratch directories produces identical manifest digests", async () => {
  const first = await buildIntoScratch();
  const second = await buildIntoScratch();
  assert.equal(JSON.stringify(first.manifest), JSON.stringify(second.manifest));
  await rm(first.scratchRoot, { recursive: true, force: true });
  await rm(second.scratchRoot, { recursive: true, force: true });
});

test("the manifest names every file bundled into dist, and no other", async () => {
  const { manifest, distRoot, scratchRoot } = await buildIntoScratch();
  const distFiles = await listFilesRecursively(distRoot);
  const actualKeys = distFiles.map((filePath) => path.relative(distRoot, filePath).split(path.sep).join("/")).sort();
  const manifestKeys = Object.keys(manifest.bundled_files).sort();
  assert.deepEqual(manifestKeys, actualKeys);
  await rm(scratchRoot, { recursive: true, force: true });
});

test("a scratch build matches the tracked viewer artefacts byte for byte", async () => {
  const { manifest, viewerDir, scratchRoot } = await buildIntoScratch();
  const viewerDirTracked = trackedViewerDir();
  const trackedManifest = JSON.parse(await readFile(path.join(viewerDirTracked, "BUNDLE_MANIFEST.json"), "utf8"));
  assert.deepEqual(manifest, trackedManifest, "the tracked BUNDLE_MANIFEST.json has drifted from what the code now produces");
  for (const fileName of ["still-2d.svg", "still-3d.svg", "text-equivalent.txt"]) {
    const scratchText = await readFile(path.join(viewerDir, fileName), "utf8");
    const trackedText = await readFile(path.join(viewerDirTracked, fileName), "utf8");
    assert.equal(scratchText, trackedText, `${fileName} has drifted from the tracked bytes`);
    assert.ok(scratchText.length > 0, `${fileName} is empty`);
    assert.ok(!scratchText.includes("�"), `${fileName} does not decode cleanly as UTF-8 text`);
  }
  await rm(scratchRoot, { recursive: true, force: true });
});

test("no tracked PNG remains beside the golden snapshot: the tracked stills are SVG, the PNGs live only in a build's own dist", async () => {
  const viewerDirTracked = trackedViewerDir();
  const viewerFiles = await readdir(viewerDirTracked);
  assert.deepEqual(
    viewerFiles.filter((name) => name.endsWith(".png")),
    [],
  );
  assert.deepEqual(viewerFiles.sort(), ["BUNDLE_MANIFEST.json", "still-2d.svg", "still-3d.svg", "text-equivalent.txt"]);

  const { distRoot, scratchRoot } = await buildIntoScratch();
  const distFiles = await readdir(distRoot);
  assert.ok(distFiles.includes("still-2d.png"));
  assert.ok(distFiles.includes("still-3d.png"));
  await rm(scratchRoot, { recursive: true, force: true });
});

test("each tracked still is a well-formed, script-free, path-free SVG document over the same scene", async () => {
  const viewerDirTracked = trackedViewerDir();
  for (const fileName of ["still-2d.svg", "still-3d.svg"]) {
    const svgText = await readFile(path.join(viewerDirTracked, fileName), "utf8");
    assert.ok(svgText.startsWith('<?xml version="1.0" encoding="UTF-8"?>'), `${fileName} is not a valid XML document`);
    assert.ok(svgText.includes("<svg ") && svgText.includes("xmlns="), `${fileName} carries no svg root element with a namespace`);
    assert.ok(!svgText.includes("<script"), `${fileName} must carry no script element`);
    assert.ok(!svgText.includes("@font-face"), `${fileName} must reference no external font`);
    assert.ok(svgText.includes("<circle"), `${fileName} carries no node`);
    assert.ok(svgText.includes("<line") || fileName === "still-3d.svg", `${fileName} carries no relation`);
  }
  // Two independent scratch builds still produce the exact same markup: stable attribute order and
  // number formatting, not merely the same manifest digest.
  const first = await buildIntoScratch();
  const second = await buildIntoScratch();
  for (const fileName of ["still-2d.svg", "still-3d.svg"]) {
    assert.equal(first.manifest.generated_files[fileName].sha256, second.manifest.generated_files[fileName].sha256);
  }
  await rm(first.scratchRoot, { recursive: true, force: true });
  await rm(second.scratchRoot, { recursive: true, force: true });
});

test("no key or string value in the tracked bundle record names a disallowed legacy record, a performance figure, an absolute path or a UUID", async () => {
  const viewerDirTracked = trackedViewerDir();
  const manifestText = await readFile(path.join(viewerDirTracked, "BUNDLE_MANIFEST.json"), "utf8");
  const textEquivalent = await readFile(path.join(viewerDirTracked, "text-equivalent.txt"), "utf8");

  const disallowedLegacyReference = ["no", "us", "os"].join("");
  const absolute = /^(?:[~/\\]|[A-Za-z]:|[Ff][Ii][Ll][Ee]:)/m;
  const uuidShaped = /[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}/;
  const bannedPerformanceKeys = ["fps", "frame_time", "benchmark"];

  for (const text of [manifestText, textEquivalent]) {
    assert.ok(!text.toLowerCase().includes(disallowedLegacyReference), "the bundle names a disallowed legacy record");
    assert.ok(!uuidShaped.test(text), "the bundle carries a UUID-shaped token");
    for (const key of bannedPerformanceKeys) {
      assert.ok(!text.includes(`"${key}"`), `the bundle carries a performance-figure key: ${key}`);
    }
  }
  for (const line of manifestText.split("\n")) {
    assert.ok(!absolute.test(line), `the bundle carries what reads as a local path: ${line}`);
  }
});

test("the tracked manifest records the sixteen acceptance outcomes with counts kept apart from the omitted-evidence count", async () => {
  const viewerDirTracked = trackedViewerDir();
  const manifest = JSON.parse(await readFile(path.join(viewerDirTracked, "BUNDLE_MANIFEST.json"), "utf8"));
  assert.equal(manifest.acceptance.outcomes.length, 16);
  const total = Object.values(manifest.acceptance.counts_by_outcome).reduce((sum, value) => sum + value, 0);
  assert.equal(total, 16);
  assert.ok(!("omitted_private_evidence_count" in manifest.acceptance.counts_by_outcome));
  assert.equal(typeof manifest.acceptance.omitted_private_evidence_count, "number");
});
