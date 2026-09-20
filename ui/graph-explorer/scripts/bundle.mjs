#!/usr/bin/env node
/** Builds `dist/` deterministically (the ES modules copied as-is, a generated `index.html` that mounts
 *  the golden snapshot, and two PNG stills for a human to actually look at; no minifier, no dependency,
 *  `dist/` itself untracked) and writes the tracked bundle record beside the golden snapshot:
 *  `BUNDLE_MANIFEST.json` (versions, digests, the sixteen acceptance outcomes with their own counts kept
 *  apart from the snapshot's own omitted-evidence count), two SVG stills -- text, not pixels, so every
 *  byte of a tracked still is as scannable as any other tracked file -- and the text equivalent. No
 *  network, no randomness: run twice, every tracked byte here comes out identical. */

import { mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";

import { packagePath, repoPath } from "./repo-paths.mjs";
import { encodePNG } from "./png.mjs";
import { renderSVG } from "./svg.mjs";
import { StaticGraphDataSource } from "graph-explorer/src/data-source.mjs";
import { deriveScene } from "graph-explorer/src/engine.mjs";
import { render } from "graph-explorer/src/raster.mjs";
import { runAcceptanceSuite, countByOutcome } from "graph-explorer/src/acceptance.mjs";

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function stableStringify(value) {
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(",")}]`;
  if (value && typeof value === "object") {
    const keys = Object.keys(value).sort();
    return `{${keys.map((key) => `${JSON.stringify(key)}:${stableStringify(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

function prettyStable(value) {
  // Re-parses the compact, key-sorted form so JSON.stringify's own indentation stays deterministic while
  // key order stays exactly what stableStringify chose.
  return JSON.stringify(JSON.parse(stableStringify(value)), null, 2) + "\n";
}

async function listFilesRecursively(root) {
  const entries = await readdir(root, { withFileTypes: true });
  const files = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    const fullPath = path.join(root, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await listFilesRecursively(fullPath)));
    } else if (entry.isFile()) {
      files.push(fullPath);
    }
  }
  return files;
}

async function buildDist(pngStillsByName, distRoot) {
  await rm(distRoot, { recursive: true, force: true });
  await mkdir(distRoot, { recursive: true });

  const srcRoot = packagePath("src");
  const distSrcRoot = path.join(distRoot, "src");
  await mkdir(distSrcRoot, { recursive: true });
  const sourceFiles = await listFilesRecursively(srcRoot);
  for (const sourceFile of sourceFiles) {
    const relativeSegments = path.relative(srcRoot, sourceFile).split(path.sep);
    const destination = path.join(distSrcRoot, ...relativeSegments);
    await mkdir(path.dirname(destination), { recursive: true });
    await writeFile(destination, await readFile(sourceFile));
  }

  const entryScriptPath = ["src", "index.mjs"].join("/");
  const snapshotRelativePath = ["..", "..", "..", "golden", "snapshot", "expected_document.json"].join("/");
  const indexHtml = `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>graph-explorer</title>
  </head>
  <body>
    <div id="graph-explorer-root"></div>
    <script type="module">
      import { mount, StaticGraphDataSource } from "./${entryScriptPath}";
      const dataSource = new StaticGraphDataSource({ url: "${snapshotRelativePath}" });
      const container = document.getElementById("graph-explorer-root");
      dataSource.load().then((document_) => mount(container, { document: document_ }));
    </script>
  </body>
</html>
`;
  await writeFile(path.join(distRoot, "index.html"), indexHtml);

  // The PNG stills are for a human looking at dist/ to actually view -- untracked, pixels, never scanned
  // as text; the tracked stills beside the golden snapshot are the SVG renderings instead.
  for (const [name, bytes] of Object.entries(pngStillsByName)) {
    await writeFile(path.join(distRoot, name), bytes);
  }

  const distFiles = await listFilesRecursively(distRoot);
  const bundledFiles = {};
  for (const filePath of distFiles) {
    const relativeSegments = path.relative(distRoot, filePath).split(path.sep);
    const manifestKey = relativeSegments.join("/");
    bundledFiles[manifestKey] = sha256(await readFile(filePath));
  }
  return bundledFiles;
}

/** Builds the bundle. With no options, this is `npm run bundle`'s own effect: `dist/` under the
 *  package root, the tracked record written beside the golden snapshot. `options.distRoot` and
 *  `options.viewerDir`, when given, redirect both writes elsewhere entirely -- the only way this
 *  function ever touches anything other than the tracked locations, so a caller building into a
 *  temporary directory (as `npm test` now does) can never dirty the tracked record merely by running. */
async function main(options = {}) {
  const distRoot = options.distRoot ?? packagePath("dist");
  const viewerDir = options.viewerDir ?? repoPath("golden", "snapshot", "viewer");
  const packageJson = JSON.parse(await readFile(packagePath("package.json"), "utf8"));
  const goldenDocumentPath = repoPath("golden", "snapshot", "expected_document.json");

  const dataSource = new StaticGraphDataSource({ filePath: goldenDocumentPath });
  const document_ = await dataSource.load();

  const outcomes = runAcceptanceSuite(document_);
  const counts = countByOutcome(outcomes.map((outcome) => outcome.outcome));

  const scene = deriveScene(document_);
  const view2D = { mode: "2d" };
  const view3D = { mode: "3d", projection: "perspective" };

  // The lit-pixel floor (A-10) and the human-viewable dist/ stills both come from this same reference
  // raster; the tracked stills below are an SVG rendering of the identical scene and views instead.
  const raster2D = render(scene, view2D);
  const raster3D = render(scene, view3D);
  const still2DPng = encodePNG(raster2D.viewport.width, raster2D.viewport.height, raster2D.pixels);
  const still3DPng = encodePNG(raster3D.viewport.width, raster3D.viewport.height, raster3D.pixels);

  const still2DSvg = renderSVG(scene, view2D);
  const still3DSvg = renderSVG(scene, view3D);

  const textEquivalent = [
    document_.accessibility.text_equivalent,
    "",
    "still-2d.svg: a top-down projection of every node and relation in this snapshot, drawn at its own recorded layout positions.",
    "still-3d.svg: the same nodes and relations viewed through this snapshot's own overview camera preset.",
  ].join("\n") + "\n";

  const bundledFiles = await buildDist({ "still-2d.png": still2DPng, "still-3d.png": still3DPng }, distRoot);

  await mkdir(viewerDir, { recursive: true });
  await writeFile(path.join(viewerDir, "still-2d.svg"), still2DSvg);
  await writeFile(path.join(viewerDir, "still-3d.svg"), still3DSvg);
  await writeFile(path.join(viewerDir, "text-equivalent.txt"), textEquivalent);

  const manifest = {
    bundle_version: packageJson.version,
    snapshot_id: document_.snapshot_id,
    snapshot_digest: document_.provenance.digest,
    generated_files: {
      "still-2d.svg": { sha256: sha256(Buffer.from(still2DSvg, "utf8")) },
      "still-3d.svg": { sha256: sha256(Buffer.from(still3DSvg, "utf8")) },
      "text-equivalent.txt": { sha256: sha256(Buffer.from(textEquivalent, "utf8")) },
    },
    bundled_files: bundledFiles,
    acceptance: {
      outcomes,
      counts_by_outcome: counts,
      omitted_private_evidence_count: document_.provenance.omitted_private_evidence_count,
    },
  };
  await writeFile(path.join(viewerDir, "BUNDLE_MANIFEST.json"), prettyStable(manifest));

  return manifest;
}

const isMainModule = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMainModule) {
  main().then((manifest) => {
    process.stdout.write(`bundle built: snapshot ${manifest.snapshot_id}, ${JSON.stringify(manifest.acceptance.counts_by_outcome)}\n`);
  });
}

export { main as buildBundle };
