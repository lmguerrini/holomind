import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { VIEWER_VERSION } from "graph-explorer";

const packageRoot = new URL("..", import.meta.url);

test("the scaffold declares one version, in package.json and in code", async () => {
  const pkg = JSON.parse(await readFile(new URL("package.json", packageRoot), "utf8"));
  assert.equal(pkg.name, "graph-explorer");
  assert.equal(pkg.version, VIEWER_VERSION);
});
