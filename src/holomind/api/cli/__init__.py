"""Read-only command-line entry points."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from holomind import SUBPACKAGES, __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="holomind")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version", help="Print the package version")
    commands.add_parser("layers", help="List architecture layers")
    for command in ("verify-spec", "verify-snapshot"):
        command_parser = commands.add_parser(command, help="Verify a JSON document")
        command_parser.add_argument("file", metavar="FILE")
    commands.add_parser("golden-gates", help="Evaluate recorded golden gates")
    commands.add_parser("snapshot-controls", help="Evaluate snapshot negative controls")
    return parser


def _verify(args: argparse.Namespace) -> int:
    try:
        document = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise ValueError("JSON document must be an object")
    except (OSError, ValueError) as error:
        message = " ".join(str(error).splitlines())
        print(f"holomind: cannot read {args.file}: {message}", file=sys.stderr)
        return 2

    try:
        if args.command == "verify-spec":
            from holomind.spec.verify import verify_specification

            report = verify_specification(document)
        else:
            from holomind.projection.verify import verify_snapshot

            report = verify_snapshot(document, store=None)
    except (ImportError, RuntimeError) as error:
        message = " ".join(str(error).splitlines())
        print(f"holomind: {message}", file=sys.stderr)
        return 2

    for finding in report.findings:
        print(f"{finding.kind}  {finding.path}  {finding.message}")
    print(f"verdict: {report.verdict} ({len(report.findings)} findings)")
    return 0 if report.verdict == "ACCEPTED" else 1


def _script_path(name: str) -> Path:
    # The api layer makes parents[3] the src directory.
    root = Path(__file__).resolve().parents[3].parent
    return root / "scripts" / name


def _run_script(name: str) -> int:
    path = _script_path(name)
    if not path.is_file():
        print(f"holomind: {name} is only available in a source checkout", file=sys.stderr)
        return 2

    module_name = f"_holomind_script_{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        print(f"holomind: cannot load {name}", file=sys.stderr)
        return 2
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return int(module.evaluate())


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        parser.print_help(file=sys.stderr)
        return 2
    args = parser.parse_args(arguments)

    if args.command == "version":
        print(__version__)
        return 0
    if args.command == "layers":
        for name in SUBPACKAGES:
            print(name)
        return 0
    if args.command in ("verify-spec", "verify-snapshot"):
        return _verify(args)
    if args.command == "golden-gates":
        return _run_script("golden_gates.py")
    return _run_script("verify_snapshot_negative_controls.py")
