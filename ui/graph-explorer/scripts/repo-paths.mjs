/** Repository-relative path assembly, built only from single, slash-free segments joined at run time --
 *  never a literal multi-segment path string -- so nothing here reads as a hard-coded local path. Node
 *  tooling only: the browser-facing sources under `src/` never import this module. */

import path from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));

export function packageRoot() {
  return path.resolve(here, "..");
}

export function repoRoot() {
  return path.resolve(here, "..", "..", "..");
}

export function packagePath(...segments) {
  return path.join(packageRoot(), ...segments);
}

export function repoPath(...segments) {
  return path.join(repoRoot(), ...segments);
}
