#!/usr/bin/env node
/** Builds `dist/` deterministically (the ES modules copied as-is, a generated `index.html` that mounts
 *  the snapshot this page was pointed at, and two PNG stills for a human to actually look at; no
 *  minifier, no dependency, `dist/` itself untracked) and -- only when asked to record -- writes the
 *  tracked bundle record beside the golden snapshot: `BUNDLE_MANIFEST.json` (versions, digests, the
 *  sixteen acceptance outcomes with their own counts kept apart from the snapshot's own omitted-evidence
 *  count), two SVG stills -- text, not pixels, so every byte of a tracked still is as scannable as any
 *  other tracked file -- and the text equivalent. No network, no randomness: run twice, every tracked
 *  byte here comes out identical.
 *
 *  `npm run bundle` builds `dist/` and nothing else: it never writes under `golden/`. The tracked record
 *  moves only under `npm run record`, which is this same build with `{ record: true }` -- the one explicit
 *  switch that turns a fresh build into the record the viewer ships. */

const USAGE = "usage: node scripts/bundle.mjs [--record]";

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

/** The one page a build ships. It links the explorer's own stylesheet, names the snapshot it loads (the
 *  default path from the server root, or the `?snapshot=` value when that value passes the snapshot-path
 *  rule below, resolved against that same root), and wraps the whole start-up -- load then mount -- in one
 *  handler whose rejection path empties the mount container and then appends `.graph-explorer-error`
 *  carrying the failure's own message verbatim, and never rethrows. The rules that decide a query parameter are written
 *  here, in the page, because they are the page's own: the load itself stays in `data-source.mjs`. */
function renderIndexHtml(entryScriptPath, snapshotRootRelativePath) {
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>graph-explorer</title>
    <link rel="stylesheet" href="./src/explorer.css" />
  </head>
  <body>
    <div id="graph-explorer-root"></div>
    <script type="module">
      import { mount, StaticGraphDataSource } from "./${entryScriptPath}";

      const DEFAULT_SNAPSHOT_PATH = "${snapshotRootRelativePath}";
      const SNAPSHOT_QUERY_PARAMETER = "snapshot";

      /** The snapshot-path rule, stated once -- in \`ui/graph-explorer/README.md\` under "The snapshot-path
       *  rule", in \`scripts/serve_explorer.py\`, and enumerated for both halves of it in the table
       *  \`test/snapshot-path-vectors.json\` that this page's own suite and the launcher's Python test both
       *  drive. Verbatim:
       *  A ?snapshot= value is percent-decoded exactly once and then tested as it stands: it is accepted only when the decoded value carries no "%", no C0 control or DEL, no whitespace, no backslash, no colon, no "?" and no "#", does not begin with "/", has no empty segment and no segment beginning with ".", and what is left matches one allow-list -- segments of [A-Za-z0-9_-][A-Za-z0-9._-]* joined by "/" and ending in ".json"; the page fetches "/" + that tested value and nothing else, and a value that would need repair is refused, never repaired.
       *  The query string's own parse (\`URLSearchParams\`) is that one decode; a value that still carries
       *  a "%" afterwards was encoded twice, and the server the page fetches from would decode it again,
       *  so it is refused rather than repaired. The tested value is the value fetched: it is ASCII, it has
       *  no character the URL parser removes or re-reads, and it is resolved against the server root as
       *  "/" and that value and nothing else -- which is why no accepted value can leave this origin or
       *  reach a file outside the root. Anything else falls back to the default path at the same root,
       *  the file an unparameterised page has always loaded. */
      const FORBIDDEN_IN_SNAPSHOT_PATH = /[%\\\\:?#\\u0000-\\u001f\\u007f\\s]/;
      const ALLOWED_SNAPSHOT_PATH = /^[A-Za-z0-9_-][A-Za-z0-9._-]*(?:\\/[A-Za-z0-9_-][A-Za-z0-9._-]*)*\\.json$/;

      /** Whether \`value\` -- already decoded exactly once -- is a path this page may fetch from its own
       *  origin: no residual "%", no C0 control or DEL, no whitespace, no backslash, no colon, no "?" and
       *  no "#", no leading "/", no empty segment and no segment beginning with ".", and what is left
       *  matching the allow-list. Refusal, never silent stripping: a value that needed repair is refused. */
      function isAllowedSnapshotPath(value) {
        if (value === "") return false;
        if (FORBIDDEN_IN_SNAPSHOT_PATH.test(value)) return false;
        if (value.startsWith("/")) return false;
        if (value.split("/").some((segment) => segment === "" || segment.startsWith("."))) return false;
        return ALLOWED_SNAPSHOT_PATH.test(value);
      }

      /** The snapshot this page loads, as a path from the server root this page is served from: the tested
       *  value, fetched root-relative, or the default path when the parameter names nothing or names a
       *  value the rule refuses. */
      function snapshotPathFrom(search) {
        const requested = new URLSearchParams(search).get(SNAPSHOT_QUERY_PARAMETER);
        if (!requested) return DEFAULT_SNAPSHOT_PATH;
        if (!isAllowedSnapshotPath(requested)) return DEFAULT_SNAPSHOT_PATH;
        return "/" + requested;
      }

      /** Whether this page was asked for a \`?snapshot=\` value and the rule refused it -- the one case
       *  where the page loads the default document for a reason a reader has to be told, rather than
       *  because the parameter was absent. The value itself is never returned, never stored and never
       *  written into the page: the notice below carries one fixed sentence this page owns, so a refused
       *  value (which may be any bytes at all) is never echoed back into the DOM, not even escaped. */
      function snapshotValueWasRefused(search) {
        const requested = new URLSearchParams(search).get(SNAPSHOT_QUERY_PARAMETER);
        return Boolean(requested) && !isAllowedSnapshotPath(requested);
      }

      /** The one sentence a refused \`?snapshot=\` value is reported with: it names the refusal (the
       *  snapshot-path rule) and what the page did instead (loaded the default), and says nothing about
       *  the value. */
      const REFUSED_SNAPSHOT_SENTENCE =
        "the ?snapshot= value this page was asked for was refused by the snapshot-path rule, so the default snapshot was loaded instead";

      /** The handle \`mount\` returns, kept for as long as the page is up. It is not a convenience: it is
       *  the explorer the page is showing, and the page owns its teardown. The three control panels the
       *  reader actually presses -- compare, replay, expand -- are wired to the controller behind this same
       *  handle by \`mount\` itself, which is why the page needs no second surface to drive them; what the
       *  page keeps the handle for is the other half, the undoing: \`unmount\` below, and, for a host that
       *  drives the explorer itself, the same object's \`collapse\` and \`stopReplay\` beside \`expand\` and
       *  \`replay\`. */
      let explorer = null;

      /** One handler for the whole start-up: load the document, mount the explorer over it, and -- if
       *  either step rejects -- append \`.graph-explorer-error\` to the mount container with the failure's
       *  own message, verbatim, and the path this page tried, each in a block of its own so the sentence
       *  and the path never read as one run of text. Nothing is rethrown, so a failed load is a sentence
       *  on the page, never an unhandled rejection in the console. */
      async function start() {
        const container = document.getElementById("graph-explorer-root");
        const snapshotPath = snapshotPathFrom(window.location.search);
        // The same query string, asked the one other question this page has about it: not which path to
        // load, but whether the value it was handed was refused on the way to that path.
        const valueWasRefused = snapshotValueWasRefused(window.location.search);

        /** Puts the one refusal sentence on the page, wherever the start-up got to: at the head of the
         *  mounted explorer's panel deck when one was built -- the deck the page's own stylesheet gives the
         *  budgeted row below the views, so the notice is the first thing in it and never a row of the
         *  root's own -- and beside the failure sentence otherwise. The refused value is not passed in and
         *  cannot reach this text -- only the fixed sentence is written. */
        function showRefusedSnapshotNotice() {
          if (!valueWasRefused) return;
          const notice = document.createElement("div");
          notice.className = "graph-explorer-refused-snapshot";
          notice.textContent = REFUSED_SNAPSHOT_SENTENCE;
          const mounted = container.firstElementChild;
          const deck = mounted && typeof mounted.querySelector === "function"
            ? mounted.querySelector(".graph-explorer-panels")
            : null;
          if (deck) deck.prepend(notice);
          else container.appendChild(notice);
        }

        try {
          const dataSource = new StaticGraphDataSource({ url: snapshotPath });
          explorer = mount(container, { document: await dataSource.load() });
          showRefusedSnapshotNotice();
        } catch (error) {
          // A refusal is final: whatever the failed start-up left behind comes out first, so the sentence
          // stands alone at the top of the page instead of under a half-built explorer. \`mount\` guarantees
          // this itself -- it takes its own root back out on any failure -- and the page states it again
          // because the page is the surface a reader actually sees. The handle is the page's own half of
          // that: a mount that failed before it returned leaves the binding null and nothing to undo, and a
          // start-up that failed after one did (a refused snapshot notice that throws, say) hands the
          // explorer back through the same handle rather than leaving it wired to a container being emptied.
          if (explorer) {
            explorer.unmount();
            explorer = null;
          }
          container.textContent = "";
          const failure = document.createElement("div");
          failure.className = "graph-explorer-error";
          const sentence = document.createElement("p");
          sentence.className = "graph-explorer-error-sentence";
          sentence.textContent = error.message;
          const tried = document.createElement("p");
          tried.className = "graph-explorer-error-path";
          tried.textContent = "snapshot path tried: " + snapshotPath;
          failure.appendChild(sentence);
          failure.appendChild(tried);
          container.appendChild(failure);
          // A refused value is stated here too: a failed start-up has said what went wrong with the
          // document it did load, and still owes the reader the reason it was not the document asked for.
          showRefusedSnapshotNotice();
        }
      }

      start();
    </script>
  </body>
</html>
`;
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
  // The default snapshot, addressed the way an accepted `?snapshot=` value is: from the server root, never
  // from the page's own directory (the page is served from the repository root, and no `..` climb could say
  // where it lives). The leading empty segment is that one leading slash.
  const snapshotRootRelativePath = ["", "golden", "snapshot", "expected_document.json"].join("/");
  await writeFile(path.join(distRoot, "index.html"), renderIndexHtml(entryScriptPath, snapshotRootRelativePath));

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

/** Builds the bundle. With no options this is `npm run bundle`'s own effect, and it is deliberately the
 *  narrow one: `dist/` under the package root, and never a byte under `golden/`. The tracked record is
 *  written only under `options.record`, which is `npm run record`'s own effect -- the same build, the same
 *  exported function, with one explicit switch. `options.distRoot` and `options.viewerDir` redirect the
 *  two writes elsewhere entirely, so a caller building into a temporary directory (as `npm test` does) can
 *  never dirty the tracked record merely by running. */
async function main(options = {}) {
  const distRoot = options.distRoot ?? packagePath("dist");
  const viewerDir = options.viewerDir ?? repoPath("golden", "snapshot", "viewer");
  const record = options.record === true;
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
  if (record) {
    await mkdir(viewerDir, { recursive: true });
    await writeFile(path.join(viewerDir, "still-2d.svg"), still2DSvg);
    await writeFile(path.join(viewerDir, "still-3d.svg"), still3DSvg);
    await writeFile(path.join(viewerDir, "text-equivalent.txt"), textEquivalent);
    await writeFile(path.join(viewerDir, "BUNDLE_MANIFEST.json"), prettyStable(manifest));
  }

  return manifest;
}

const isMainModule = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMainModule) {
  const argv = process.argv.slice(2);
  if (argv.some((argument) => argument !== "--record")) {
    process.stderr.write(`${USAGE}\n`);
    process.exitCode = 2;
  } else {
    const record = argv.includes("--record");
    main({ record }).then((manifest) => {
      const summary = `snapshot ${manifest.snapshot_id}, ${JSON.stringify(manifest.acceptance.counts_by_outcome)}`;
      process.stdout.write(
        record
          ? `bundle recorded: ${summary}; the tracked record beside the golden snapshot is regenerated\n`
          : `bundle built: ${summary}; dist/ only, nothing under golden/ was written\n`,
      );
    });
  }
}

export { main as buildBundle };
