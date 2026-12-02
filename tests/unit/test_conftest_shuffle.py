from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

_TEST_NAMES = [f"test_{number:02d}" for number in range(1, 13)]
_CONFTEST_PATH = Path(__file__).resolve().parents[1] / "conftest.py"
_SEED_MESSAGE = "--shuffle-seed must be a non-negative integer or 'random'"


def _write_project(project: Path, *, failing: bool = False) -> None:
    project.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_CONFTEST_PATH, project / "conftest.py")
    if failing:
        source = "def test_failure():\n    assert False\n"
    else:
        source = "".join(f"def test_{number:02d}():\n    assert True\n\n\n" for number in range(1, 13))
    (project / "test_sample.py").write_text(source, encoding="utf-8")


def _run_project(project: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-v", *options],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


def _executed_order(output: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"test_sample\.py::(test_\d\d)", output)))


def test_default_order_is_file_order(tmp_path: Path) -> None:
    _write_project(tmp_path)
    result = _run_project(tmp_path)
    output = _output(result)

    assert result.returncode == 0
    assert _executed_order(output) == _TEST_NAMES
    assert "shuffle seed" not in output


def test_same_seed_gives_the_same_permutation(tmp_path: Path) -> None:
    _write_project(tmp_path)
    first = _run_project(tmp_path, "--shuffle-seed=7")
    second = _run_project(tmp_path, "--shuffle-seed=7")
    first_order = _executed_order(_output(first))
    second_order = _executed_order(_output(second))

    assert first.returncode == second.returncode == 0
    assert first_order == second_order
    assert sorted(first_order) == _TEST_NAMES


def test_seeds_change_the_order(tmp_path: Path) -> None:
    _write_project(tmp_path)
    orders = []
    for seed in range(1, 7):
        result = _run_project(tmp_path, f"--shuffle-seed={seed}")
        assert result.returncode == 0
        orders.append(_executed_order(_output(result)))

    assert len({tuple(order) for order in orders}) > 1
    assert any(order != _TEST_NAMES for order in orders)


def test_random_seed_is_printed_and_replayable(tmp_path: Path) -> None:
    _write_project(tmp_path)
    random_result = _run_project(tmp_path, "--shuffle-seed=random")
    random_output = _output(random_result)
    match = re.search(r"shuffle seed=(\d+)", random_output)

    assert random_result.returncode == 0
    assert match is not None
    replay = _run_project(tmp_path, f"--shuffle-seed={match.group(1)}")
    assert replay.returncode == 0
    assert _executed_order(_output(replay)) == _executed_order(random_output)


def test_invalid_seed_is_a_usage_error(tmp_path: Path) -> None:
    _write_project(tmp_path)

    for seed in ("abc", "-1"):
        result = _run_project(tmp_path, f"--shuffle-seed={seed}")
        assert result.returncode == 4
        assert _SEED_MESSAGE in _output(result)


def test_failing_shuffled_run_prints_the_reproduction_option(tmp_path: Path) -> None:
    failing_project = tmp_path / "failing"
    _write_project(failing_project, failing=True)
    shuffled = _run_project(failing_project, "--shuffle-seed=3")
    assert shuffled.returncode != 0
    assert "--shuffle-seed=3" in _output(shuffled)

    baseline = _run_project(failing_project)
    assert baseline.returncode != 0
    assert "reproduce this order" not in _output(baseline)
