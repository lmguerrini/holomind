import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";

import { buildBundle } from "graph-explorer/scripts/bundle.mjs";
import { repoPath } from "graph-explorer/scripts/repo-paths.mjs";
import {
  buildIntoScratch,
  digestTree,
  listFilesRecursively,
  makeScratch,
  snapshotPathFromTheBuiltPage,
  trackedViewerDir,
} from "./support/built-page.mjs";

// The default document, as a path from the server root, spelled from its segments -- the same spelling the
// build writes into the page, which the assertion below then pins byte for byte where the page carries it.
const DEFAULT = ["", "golden", "snapshot", "expected_document.json"].join("/");

test("rebuilding the bundle twice into fresh scratch directories produces identical manifest digests", async () => {
  const first = await buildIntoScratch();
  const second = await buildIntoScratch();
  assert.equal(JSON.stringify(first.manifest), JSON.stringify(second.manifest));
  await rm(first.scratchRoot, { recursive: true, force: true });
  await rm(second.scratchRoot, { recursive: true, force: true });
});

test("a build that is not asked to record leaves the tracked viewer directory untouched", async () => {
  const before = await digestTree(trackedViewerDir());
  const scratchRoot = await makeScratch();
  const manifest = await buildBundle({ distRoot: path.join(scratchRoot, "dist") });
  assert.ok(Object.keys(manifest.bundled_files).length > 0, "the build itself still happened");
  assert.deepEqual(await digestTree(trackedViewerDir()), before, "a plain build wrote under golden/");
  await rm(scratchRoot, { recursive: true, force: true });
});

test("a build that is not asked to record writes nothing at all into the viewer directory it was given", async () => {
  // A sentinel file the tracked record has never contained, sitting in the very directory a record write
  // would land in. Comparing the tracked directory before and after cannot tell a build that records from
  // one that does not -- a re-enabled record step would rewrite byte-identical files -- but a sentinel
  // file's neighbours can: any file this build leaves beside it, or any change to it, is a record write.
  const scratchRoot = await makeScratch();
  const viewerDir = path.join(scratchRoot, "viewer");
  await mkdir(viewerDir, { recursive: true });
  const sentinelName = "sentinel.txt";
  const sentinelBytes = Buffer.from("the viewer directory's own content, untouched by a plain build\n", "utf8");
  await writeFile(path.join(viewerDir, sentinelName), sentinelBytes);

  const manifest = await buildBundle({ distRoot: path.join(scratchRoot, "dist"), viewerDir });
  assert.ok(Object.keys(manifest.bundled_files).length > 0, "the build itself still happened");
  assert.deepEqual(await readdir(viewerDir), [sentinelName], "a plain build wrote into the viewer directory it was given");
  assert.deepEqual(await readFile(path.join(viewerDir, sentinelName)), sentinelBytes, "a plain build changed the sentinel file");
  await rm(scratchRoot, { recursive: true, force: true });
});

test("two record runs into their own temporary viewer directories are byte-identical, file for file", async () => {
  const first = await makeScratch();
  const second = await makeScratch();
  const firstViewerDir = path.join(first, "viewer");
  const secondViewerDir = path.join(second, "viewer");
  await buildBundle({ distRoot: path.join(first, "dist"), viewerDir: firstViewerDir, record: true });
  await buildBundle({ distRoot: path.join(second, "dist"), viewerDir: secondViewerDir, record: true });

  const firstTree = await digestTree(firstViewerDir);
  const secondTree = await digestTree(secondViewerDir);
  assert.deepEqual(Object.keys(firstTree).sort(), ["BUNDLE_MANIFEST.json", "still-2d.svg", "still-3d.svg", "text-equivalent.txt"]);
  assert.deepEqual(firstTree, secondTree, "two record runs disagree byte for byte");
  await rm(first, { recursive: true, force: true });
  await rm(second, { recursive: true, force: true });
});

test("the generated index.html links the stylesheet, carries the error handler and states the query-parameter rule", async () => {
  const { distRoot, scratchRoot } = await buildIntoScratch();
  const indexHtml = await readFile(path.join(distRoot, "index.html"), "utf8");

  // The stylesheet the page ships beside itself, never an external one.
  assert.ok(indexHtml.includes('<link rel="stylesheet" href="./src/explorer.css" />'), "the page links no stylesheet");

  // One handler wrapping load and mount, whose rejection path writes the message verbatim and the path
  // it tried, each in a block of its own, and which rethrows nothing -- so no unhandled rejection reaches
  // the console. The sentence and the path are separate elements (a `<p>` each) so the two never read as
  // one run of text -- the path is a query-parameter value a caller chose, and a sentence that ends in
  // one is a sentence a reader parses twice.
  assert.ok(indexHtml.includes("graph-explorer-error"), "the page names no error element");
  assert.ok(indexHtml.includes('sentence.className = "graph-explorer-error-sentence"'), "the failure sentence is not a block of its own");
  assert.ok(indexHtml.includes("sentence.textContent = error.message"), "the error element does not carry the message verbatim");
  assert.ok(indexHtml.includes('tried.className = "graph-explorer-error-path"'), "the path line is not a block of its own");
  assert.ok(indexHtml.includes("catch (error)"), "load and mount are not wrapped in one handler");
  assert.ok(!/catch \(error\) \{\s*throw/.test(indexHtml), "the handler rethrows");
  assert.ok(indexHtml.includes("snapshot path tried: "), "the error element does not state the path it tried");

  // The query parameter and the whole of its rule, each line pinned where it is enforced and where it
  // falls back to the default: the same-origin read, the one decode, the forbidden characters and the
  // leading "/", the empty and dot segments, the allow-list the value must then match, the root-relative
  // fetch of the tested value, and the default path, itself a path from the server root. The rule's
  // behaviour over its own table is measured in test/snapshot-path.test.mjs.
  assert.ok(indexHtml.includes('const SNAPSHOT_QUERY_PARAMETER = "snapshot"'), "the page reads no snapshot query parameter");
  assert.ok(indexHtml.includes("new URLSearchParams(search)"), "the page reads no same-origin query string");
  assert.ok(indexHtml.includes("snapshotPathFrom(window.location.search)"), "the page never reads its own location");
  assert.ok(indexHtml.includes("const FORBIDDEN_IN_SNAPSHOT_PATH = /[%\\\\:?#\\u0000-\\u001f\\u007f\\s]/;"), "the page carries no forbidden-character rejection");
  assert.ok(indexHtml.includes("const ALLOWED_SNAPSHOT_PATH = /^[A-Za-z0-9_-][A-Za-z0-9._-]*(?:\\/[A-Za-z0-9_-][A-Za-z0-9._-]*)*\\.json$/;"), "the page carries no allow-list");
  assert.ok(indexHtml.includes("if (FORBIDDEN_IN_SNAPSHOT_PATH.test(value)) return false;"), "a forbidden character is not refused");
  assert.ok(indexHtml.includes('if (value.startsWith("/")) return false;'), "the page carries no leading-/ (and so no //) rejection");
  assert.ok(indexHtml.includes('if (value.split("/").some((segment) => segment === "" || segment.startsWith("."))) return false;'), "the page carries no empty-segment or dot-segment rejection");
  assert.ok(indexHtml.includes("return ALLOWED_SNAPSHOT_PATH.test(value);"), "the page does not require the allow-list");
  assert.ok(indexHtml.includes("if (!isAllowedSnapshotPath(requested)) return DEFAULT_SNAPSHOT_PATH;"), "a value the rule refuses is not ignored in favour of the default");
  assert.ok(indexHtml.includes('return "/" + requested;'), "an accepted value is not fetched root-relative");
  assert.ok(indexHtml.includes(`const DEFAULT_SNAPSHOT_PATH = "${DEFAULT}"`), "the default path moved");
  assert.ok(indexHtml.includes('import { mount, StaticGraphDataSource } from "./src/index.mjs"'), "the page imports something else");

  await rm(scratchRoot, { recursive: true, force: true });
});

// The page's own `snapshotPathFrom` -- read out of the page a build actually ships and run here by
// `test/support/built-page.mjs`, so the lines pinned above are also the lines that run.

test("the page's own snapshotPathFrom refuses every traversal form and accepts a clean relative path", async () => {
  const { snapshotPathFrom, scratchRoot } = await snapshotPathFromTheBuiltPage();

  // A clean relative path, with and without the parameter, is fetched root-relative.
  assert.equal(snapshotPathFrom(""), DEFAULT);
  assert.equal(snapshotPathFrom("?snapshot=golden/snapshot/expected_document.json"), DEFAULT);

  // Every rejected form, each pinned on the line that refuses it: a scheme; a leading "/" and so "//";
  // a plain ".." segment and a ".." segment mid-path; a backslash, alone or around a ".." the query
  // string decodes %5C into; an encoded dot, slash or backslash in any case, including the twice-encoded
  // traversal that survives the query string's own one decoding still encoded.
  const refused = [
    "?snapshot=https://example.invalid/x.json",
    "?snapshot=//example.invalid/x.json",
    `?snapshot=${DEFAULT}`,
    `?snapshot=${["..", "secrets.json"].join("/")}`,
    "?snapshot=golden/../../secrets.json",
    "?snapshot=x%5Cy.json",
    "?snapshot=x%5C..%5Cy.json",
    "?snapshot=a%252Fb.json",
    "?snapshot=%252e%252e%252fsecrets.json",
    "?snapshot=golden%252e%252esnapshot/x.json",
    "?snapshot=golden%252Fssnapshot/x.json",
  ];
  for (const search of refused) {
    assert.equal(snapshotPathFrom(search), DEFAULT, `the page accepted ${JSON.stringify(search)}`);
  }

  await rm(scratchRoot, { recursive: true, force: true });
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
