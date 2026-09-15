from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import holomind.domain

FORBIDDEN_MODULES = {
    "psycopg",
    "sqlalchemy",
    "alembic",
    "neo4j",
    "pgvector",
    "holomind.persistence",
    "holo_contracts",
}

# The package actually on the import path, not a path hardcoded relative to this test file: with a
# different PYTHONPATH set, that other location is what gets scanned, not whatever checkout happens to
# sit next to this test.
DOMAIN_ROOT = Path(holomind.domain.__file__).resolve().parent


def _package_name(path: Path) -> str:
    """The package a relative import inside ``path`` resolves against: the enclosing directory's
    dotted name (which is ``path``'s own dotted name when ``path`` is an ``__init__.py``, since a
    package's ``__package__`` is itself)."""
    relative_parts = path.relative_to(DOMAIN_ROOT).with_suffix("").parts
    return ".".join(("holomind", "domain", *relative_parts[:-1]))


def _imported_names_and_dynamic_calls(tree: ast.AST, package_name: str) -> tuple[set[str], list[str]]:
    """Every fully qualified name ``tree`` imports (aliases resolved, relative imports resolved
    through ``importlib.util.resolve_name``), and any refused dynamic-import call it makes."""
    names: set[str] = set()
    dynamic_calls: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = importlib.util.resolve_name("." * node.level + (node.module or ""), package_name)
            else:
                base = node.module
            for alias in node.names:
                if base:
                    names.add(base)
                    names.add(f"{base}.{alias.name}")
                else:
                    names.add(alias.name)
        elif isinstance(node, ast.Call):
            target = node.func
            if isinstance(target, ast.Name) and target.id == "__import__":
                dynamic_calls.append("__import__")
            elif (
                isinstance(target, ast.Attribute)
                and target.attr == "import_module"
                and isinstance(target.value, ast.Name)
                and target.value.id == "importlib"
            ):
                dynamic_calls.append("importlib.import_module")
    return names, dynamic_calls


def _is_forbidden(name: str) -> bool:
    return any(name == banned or name.startswith(f"{banned}.") for banned in FORBIDDEN_MODULES)


def test_domain_has_no_storage_or_contract_runtime_imports():
    for path in DOMAIN_ROOT.rglob("*.py"):
        package_name = _package_name(path)
        tree = ast.parse(path.read_text())
        names, dynamic_calls = _imported_names_and_dynamic_calls(tree, package_name)
        assert not dynamic_calls, (path, dynamic_calls)
        assert not any(_is_forbidden(name) for name in names), (path, sorted(names))
