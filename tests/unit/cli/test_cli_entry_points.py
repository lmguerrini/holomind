from __future__ import annotations

import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from holomind import SUBPACKAGES, __version__
from holomind.api import cli


def _stub_verifier(
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    verifier: Callable[..., object],
) -> None:
    if command == "verify-spec":
        module_name = "holomind.spec.verify"
        function_name = "verify_specification"
    else:
        module_name = "holomind.projection.verify"
        function_name = "verify_snapshot"
    module = ModuleType(module_name)
    setattr(module, function_name, verifier)
    monkeypatch.setitem(sys.modules, module_name, module)


def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["--help"])
    assert caught.value.code == 0
    output = capsys.readouterr()
    assert output.err == ""
    for command in (
        "version",
        "layers",
        "verify-spec",
        "verify-snapshot",
        "golden-gates",
        "snapshot-controls",
    ):
        assert command in output.out


def test_missing_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "usage: holomind" in output.err


def test_unknown_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["unknown"])
    assert caught.value.code == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "invalid choice" in output.err


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["version"]) == 0
    output = capsys.readouterr()
    assert output.out == f"{__version__}\n"
    assert output.err == ""


def test_layers(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["layers"]) == 0
    output = capsys.readouterr()
    assert output.out == "".join(f"{name}\n" for name in SUBPACKAGES)
    assert output.err == ""


@pytest.mark.parametrize("command", ["verify-spec", "verify-snapshot"])
@pytest.mark.parametrize("contents", [None, "not json", "[]", "null", "42"])
def test_unreadable_or_invalid_document(
    command: str,
    contents: str | None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "input.json"
    if contents is not None:
        path.write_text(contents, encoding="utf-8")
    assert cli.main([command, str(path)]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith(f"holomind: cannot read {path}: ")
    assert len(output.err.splitlines()) == 1


@pytest.mark.parametrize("command", ["verify-spec", "verify-snapshot"])
@pytest.mark.parametrize("verdict,status", [("ACCEPTED", 0), ("REFUSED", 1)])
def test_verdict_output(
    command: str,
    verdict: str,
    status: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "input.json"
    path.write_text("{}", encoding="utf-8")

    def verify(document: object, **kwargs: object) -> SimpleNamespace:
        assert document == {}
        assert kwargs == ({"store": None} if command == "verify-snapshot" else {})
        finding = SimpleNamespace(kind="example", path="/item", message="example finding")
        return SimpleNamespace(verdict=verdict, findings=[finding])

    _stub_verifier(monkeypatch, command, verify)
    assert cli.main([command, str(path)]) == status
    output = capsys.readouterr()
    assert output.out == f"example  /item  example finding\nverdict: {verdict} (1 findings)\n"
    assert output.err == ""


@pytest.mark.parametrize(
    "command,error",
    [
        ("verify-spec", ImportError("holo_contracts unavailable")),
        ("verify-snapshot", ImportError("holo_contracts unavailable")),
        ("verify-snapshot", RuntimeError("HOLOCONTRACTS_ROOT is unset")),
    ],
)
def test_verifier_errors(
    command: str,
    error: Exception,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "input.json"
    path.write_text("{}", encoding="utf-8")

    def verify(document: object, **kwargs: object) -> object:
        raise error

    _stub_verifier(monkeypatch, command, verify)
    assert cli.main([command, str(path)]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"holomind: {error}\n"


def test_console_script_declaration() -> None:
    path = Path(__file__).resolve().parents[3] / "pyproject.toml"
    document = tomllib.loads(path.read_text(encoding="utf-8"))
    assert document["project"]["scripts"]["holomind"] == "holomind.api.cli:main"
    assert callable(cli.main)


@pytest.mark.parametrize(
    "command,name",
    [
        ("golden-gates", "golden_gates.py"),
        ("snapshot-controls", "verify_snapshot_negative_controls.py"),
    ],
)
def test_script_parser_and_root(command: str, name: str) -> None:
    arguments = cli.build_parser().parse_args([command])
    assert vars(arguments) == {"command": command}
    root = Path(__file__).resolve().parents[3]
    assert cli._script_path(name) == root / "scripts" / name
    with pytest.raises(SystemExit) as caught:
        cli.build_parser().parse_args([command, "extra"])
    assert caught.value.code == 2
