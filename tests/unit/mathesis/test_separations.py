"""The four separations: a historical diagram is not the abstract topology, which is not a lens,
which is not a visual layout. Checked as an absence of layout keys in tracked data and an absence of
runtime imports and runtime-shaped classes in the package."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

import holomind.mathesis
from holomind.mathesis.registry import LAYOUT_KEYS as REGISTRY_LAYOUT_KEYS

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
MATHESIS_ROOT = Path(holomind.mathesis.__file__).resolve().parent
SRC_ROOT = MATHESIS_ROOT.parent.parent
FIXTURES_ROOT = REPOSITORY_ROOT / "fixtures" / "mathesis"

LAYOUT_KEYS = frozenset(
    {
        "x",
        "y",
        "z",
        "position",
        "positions",
        "coordinates",
        "layout",
        "colour",
        "color",
        "radius",
        "angle",
        "size",
        "width",
        "height",
        "seed",
    }
)

FORBIDDEN_MODULES = {
    "holomind.retrieval",
    "holomind.projection",
    "holomind.api",
    "holomind.persistence",
    "holo_contracts",
    "psycopg",
    "sqlalchemy",
    "neo4j",
}

FORBIDDEN_CLASS_NAME_SUBSTRINGS = ("Runtime", "Executor", "Plan")

# The lens runtime is the one authorized runtime-shaped module inside mathesis. Every other file in
# the package still carries no such class.
AUTHORIZED_RUNTIME_MODULES = frozenset({MATHESIS_ROOT / "lens_runtime.py"})


def _find_layout_keys(value: object, found: set[str]) -> None:
    if isinstance(value, dict):
        for key, sub in value.items():
            if key in LAYOUT_KEYS:
                found.add(key)
            _find_layout_keys(sub, found)
    elif isinstance(value, list):
        for item in value:
            _find_layout_keys(item, found)


def test_own_layout_keys_equal_the_registry_layout_keys():
    """The copy this module scans tracked data with is exactly the set the registry refuses: a member
    dropped from either side fails here."""
    assert LAYOUT_KEYS == REGISTRY_LAYOUT_KEYS


def test_registry_json_files_carry_no_layout_keys():
    for path in sorted(FIXTURES_ROOT.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        found: set[str] = set()
        _find_layout_keys(payload, found)
        assert not found, (path.name, found)


def _resolve_relative_import(path: Path, node: ast.ImportFrom) -> str | None:
    """Resolve a relative ``from .. import`` (``node.level > 0``) to the absolute dotted module name
    it names, against the package ``path`` itself lives in — the same resolution Python's own import
    machinery performs, not a heuristic that only looks at absolute imports."""
    parts = list(path.relative_to(SRC_ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
        package_parts = parts
    else:
        package_parts = parts[:-1]
    cut = len(package_parts) - (node.level - 1)
    if cut < 0:
        return None
    base_parts = package_parts[:cut]
    if node.module:
        base_parts = [*base_parts, *node.module.split(".")]
    return ".".join(base_parts) if base_parts else None


def test_package_imports_nothing_from_runtime_or_storage_modules():
    for path in MATHESIS_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module)
                names.update(f"{node.module}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level > 0:
                resolved = _resolve_relative_import(path, node)
                if resolved is not None:
                    names.add(resolved)
                    names.update(f"{resolved}.{alias.name}" for alias in node.names)
        forbidden_hits = {
            name
            for name in names
            if any(name == banned or name.startswith(f"{banned}.") for banned in FORBIDDEN_MODULES)
        }
        assert not forbidden_hits, (path, forbidden_hits)


@pytest.mark.parametrize("forbidden_module", ["persistence", "retrieval", "projection", "api"])
def test_relative_import_resolution_refuses_a_forbidden_sibling_package(forbidden_module):
    """A relative ``from ..<forbidden> import x`` written inside ``holomind/mathesis/registry.py``
    resolves to the same absolute, forbidden module an equivalent absolute import would name."""
    path = MATHESIS_ROOT / "registry.py"
    tree = ast.parse(f"from ..{forbidden_module} import something\n")
    node = tree.body[0]
    resolved = _resolve_relative_import(path, node)
    assert resolved == f"holomind.{forbidden_module}"
    assert any(resolved == banned or resolved.startswith(f"{banned}.") for banned in FORBIDDEN_MODULES)


def test_relative_import_resolution_matches_a_real_import_in_the_package():
    """Sanity check against a real relative import already in the package: ``topologies/base.py``'s
    ``from ...domain.identity import SAFE_INTEGER_MAX`` resolves to ``holomind.domain.identity``."""
    path = MATHESIS_ROOT / "topologies" / "base.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    matches = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level > 0 and node.module == "domain.identity"
    ]
    assert matches, "expected topologies/base.py to still import ...domain.identity"
    assert _resolve_relative_import(path, matches[0]) == "holomind.domain.identity"


def test_package_declares_no_runtime_shaped_class():
    for path in MATHESIS_ROOT.rglob("*.py"):
        if path in AUTHORIZED_RUNTIME_MODULES:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                assert not any(substring in node.name for substring in FORBIDDEN_CLASS_NAME_SUBSTRINGS), (
                    path,
                    node.name,
                )


def test_the_only_authorized_runtime_module_is_the_lens_runtime():
    """The carve-out above is exactly one file, and that file is the reason it exists: it declares a
    class whose name would otherwise be refused (``LensExecutionPlan``, ``LensPlanner``)."""
    assert AUTHORIZED_RUNTIME_MODULES == {MATHESIS_ROOT / "lens_runtime.py"}
    (lens_runtime_path,) = AUTHORIZED_RUNTIME_MODULES
    tree = ast.parse(lens_runtime_path.read_text(encoding="utf-8"))
    names = {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    forbidden_names = {
        name for name in names if any(substring in name for substring in FORBIDDEN_CLASS_NAME_SUBSTRINGS)
    }
    assert forbidden_names == {"LensExecutionPlan", "LensPlanner"}


def test_lens_record_is_registry_only_and_carries_no_execution_plan_field():
    from holomind.mathesis.interfaces import LensRecord

    assert "execution_plan" not in LensRecord.model_fields
    assert "plan" not in LensRecord.model_fields
