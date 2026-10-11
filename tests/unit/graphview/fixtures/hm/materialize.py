#!/usr/bin/env python3
"""Materialize the extended HM fixture dataset at a stable path (standard library only).

The pytest suite builds the same thing under its own temporary directories; this
script exists so the two acceptance checks can point at one fixed directory:

  python3 subject/tests/unit/graphview/fixtures/hm/materialize.py
  python3 subject/ui/graph-nousos/server/nousos_graph_server.py \
      --graph subject/tests/unit/graphview/fixtures/hm/extended-public --check
  python3 subject/scripts/serve_graph.py \
      --dataset subject/tests/unit/graphview/fixtures/hm/extended-public --check
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[4]
PACKAGE = REPO_ROOT / "ui" / "graph-nousos"
SRC = REPO_ROOT / "src"
TARGET = HERE / "extended-public"

sys.path.insert(0, str(SRC))
from holomind.projection.graphview.dataset_ext import apply_extension  # noqa: E402


def main() -> int:
    kb = HERE / "kb-public.json"
    ext = json.loads((HERE / "ext-public.json").read_bytes())
    with tempfile.TemporaryDirectory(prefix="hm-materialize-") as scratch:
        built = Path(scratch) / "dataset"
        result = subprocess.run(
            ["node", "--experimental-strip-types", str(PACKAGE / "adapter" / "src" / "cli.ts"),
             "build", "--kb", str(kb), "--out", str(built)],
            cwd=PACKAGE, capture_output=True, text=True)
        if result.returncode != 0:
            print(result.stdout + result.stderr, file=sys.stderr)
            return result.returncode
        if TARGET.exists():
            shutil.rmtree(TARGET)
        shutil.copytree(built, TARGET)
    summary = apply_extension(TARGET, ext)
    print(f"extended dataset written to {TARGET}")
    print(json.dumps({key: summary[key] for key in
                      ("digest", "nodes", "edges", "details_records", "details_created")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
