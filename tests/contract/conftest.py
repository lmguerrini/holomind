"""Shared contracts-checkout resolution for compatibility tests."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

# The suite never writes bytecode into the pinned checkout, whatever the caller's environment says.
sys.dont_write_bytecode = True

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PIN = {"version": "1.0.0", "revision": "7c6aee418b4a52500a90032a74704624b43d12ba"}

INLINE_COMMENT_PATTERN = re.compile(r"\s#")


def parse_env_value(raw: str) -> str:
    """Apply the same value rules as scripts/contracts_install.sh's .env reader."""
    comment = INLINE_COMMENT_PATTERN.search(raw)
    value = raw[: comment.start()] if comment else raw
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value.strip()


def configured_root() -> Path | None:
    configured = os.environ.get("HOLOCONTRACTS_ROOT")
    if configured:
        # A relative value resolves against the repository root, as the shell scripts resolve it.
        return REPOSITORY_ROOT / configured
    environment = REPOSITORY_ROOT / ".env"
    if not environment.is_file():
        return None
    for line in environment.read_text(encoding="utf-8").splitlines():
        if line.startswith("HOLOCONTRACTS_ROOT="):
            value = parse_env_value(line.partition("=")[2])
            return Path(value) if value else None
    return None


def checkout_cleanliness_message(root: Path) -> str | None:
    """Return a failure message if the git checkout at root is not clean, else None.

    Fails closed: if git status cannot be run at all (non-zero exit), the checkout is treated as
    not clean rather than silently passing on the resulting empty stdout.
    """
    status_run = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True, check=False
    )
    if status_run.returncode != 0:
        return "the checkout could not be inspected"
    if status_run.stdout.strip():
        return "HOLOCONTRACTS_ROOT checkout is not clean; the pinned checkout must have no local changes"
    return None


@pytest.fixture(scope="session", autouse=True)
def contracts_root() -> Path:
    """Session-wide and automatic: every contract test, whether or not it names the fixture, runs only
    against a checkout that is at the pinned revision and version and is clean."""
    root = configured_root()
    if root is None:
        pytest.fail("HOLOCONTRACTS_ROOT is unset; configure the pinned holo-contracts checkout")
    if not root.is_dir():
        pytest.fail("HOLOCONTRACTS_ROOT does not name a checkout")
    revision_run = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    # Return code first: a failed identity command is never trusted, whatever it printed.
    if revision_run.returncode != 0:
        pytest.fail("HOLOCONTRACTS_ROOT revision could not be inspected")
    if revision_run.stdout.strip() != PIN["revision"]:
        pytest.fail("HOLOCONTRACTS_ROOT is not at the pinned revision")
    try:
        version = (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        pytest.fail("HOLOCONTRACTS_ROOT version could not be read")
    if version != PIN["version"]:
        pytest.fail("HOLOCONTRACTS_ROOT does not have the pinned version")
    message = checkout_cleanliness_message(root)
    if message is not None:
        pytest.fail(message)
    return root.resolve()
