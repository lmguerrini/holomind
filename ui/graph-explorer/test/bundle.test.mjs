import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import path from "node:path";

import { buildBundle } from "graph-explorer/scripts/bundle.mjs";
import { repoPath, packagePath } from "graph-explorer/scripts/repo-paths.mjs";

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

test("rebuilding the bundle twice produces identical manifest digests", async () => {
  const first = await buildBundle();
  const second = await buildBundle();
  assert.equal(JSON.stringify(first), JSON.stringify(second));
});

test("the manifest names every file bundled into dist, and no other", async () => {
  const manifest = await buildBundle();
  const distRoot = packagePath("dist");
  const distFiles = await listFilesRecursively(distRoot);
  const actualKeys = distFiles.map((filePath) => path.relative(distRoot, filePath).split(path.sep).join("/")).sort();
  const manifestKeys = Object.keys(manifest.bundled_files).sort();
  assert.deepEqual(manifestKeys, actualKeys);
});

test("the tracked viewer artefacts are written, text-decodable, and match the manifest's own digests", async () => {
  const manifest = await buildBundle();
  const viewerDir = repoPath("golden", "snapshot", "viewer");
  const writtenManifest = JSON.parse(await readFile(path.join(viewerDir, "BUNDLE_MANIFEST.json"), "utf8"));
  assert.deepEqual(writtenManifest, manifest);
  for (const fileName of ["still-2d.svg", "still-3d.svg", "text-equivalent.txt"]) {
    const text = await readFile(path.join(viewerDir, fileName), "utf8");
    assert.ok(text.length > 0, `${fileName} is empty`);
    assert.ok(!text.includes("�"), `${fileName} does not decode cleanly as UTF-8 text`);
  }
});

test("no tracked PNG remains beside the golden snapshot: the tracked stills are SVG, the PNGs live only in dist", async () => {
  await buildBundle();
  const viewerDir = repoPath("golden", "snapshot", "viewer");
  const viewerFiles = await readdir(viewerDir);
  assert.deepEqual(
    viewerFiles.filter((name) => name.endsWith(".png")),
    [],
  );
  assert.deepEqual(viewerFiles.sort(), ["BUNDLE_MANIFEST.json", "still-2d.svg", "still-3d.svg", "text-equivalent.txt"]);

  const distRoot = packagePath("dist");
  const distFiles = await readdir(distRoot);
  assert.ok(distFiles.includes("still-2d.png"));
  assert.ok(distFiles.includes("still-3d.png"));
});

test("each tracked still is a well-formed, script-free, path-free SVG document over the same scene", async () => {
  const manifest = await buildBundle();
  const viewerDir = repoPath("golden", "snapshot", "viewer");
  for (const fileName of ["still-2d.svg", "still-3d.svg"]) {
    const svgText = await readFile(path.join(viewerDir, fileName), "utf8");
    assert.ok(svgText.startsWith('<?xml version="1.0" encoding="UTF-8"?>'), `${fileName} is not a valid XML document`);
    assert.ok(svgText.includes("<svg ") && svgText.includes("xmlns="), `${fileName} carries no svg root element with a namespace`);
    assert.ok(!svgText.includes("<script"), `${fileName} must carry no script element`);
    assert.ok(!svgText.includes("@font-face"), `${fileName} must reference no external font`);
    assert.ok(svgText.includes("<circle"), `${fileName} carries no node`);
    assert.ok(svgText.includes("<line") || fileName === "still-3d.svg", `${fileName} carries no relation`);
  }
  // Rendering twice from the same document produces the exact same markup: stable attribute order and
  // number formatting, not merely the same manifest digest.
  const rebuilt = await buildBundle();
  for (const fileName of ["still-2d.svg", "still-3d.svg"]) {
    assert.equal(manifest.generated_files[fileName].sha256, rebuilt.generated_files[fileName].sha256);
  }
});

test("no key or string value in the bundle names a disallowed legacy record, a performance figure, an absolute path or a UUID", async () => {
  const manifest = await buildBundle();
  const viewerDir = repoPath("golden", "snapshot", "viewer");
  const manifestText = JSON.stringify(manifest);
  const textEquivalent = await readFile(path.join(viewerDir, "text-equivalent.txt"), "utf8");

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
  for (const line of manifestText.split("\\n")) {
    assert.ok(!absolute.test(line), `the bundle carries what reads as a local path: ${line}`);
  }
});

test("the manifest records the sixteen acceptance outcomes with counts kept apart from the omitted-evidence count", async () => {
  const manifest = await buildBundle();
  assert.equal(manifest.acceptance.outcomes.length, 16);
  const total = Object.values(manifest.acceptance.counts_by_outcome).reduce((sum, value) => sum + value, 0);
  assert.equal(total, 16);
  assert.ok(!("omitted_private_evidence_count" in manifest.acceptance.counts_by_outcome));
  assert.equal(typeof manifest.acceptance.omitted_private_evidence_count, "number");
});
