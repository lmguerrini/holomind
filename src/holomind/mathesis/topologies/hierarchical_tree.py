"""A single-root, single-parent, acyclic parent relation in which every declared node is reachable
from the root. ``parents`` is a relation, never collapsed into a dictionary: a child declared twice is
refused by ``single_parent``, not silently reduced to its last edge."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

from pydantic import Field, model_validator

from .base import (
    BoundedInt,
    Identifier,
    Topology,
    TopologyInvariantError,
    TopologyParameters,
    deep_tuple,
    require_distinct,
    run_declared_checks,
)


def _parents_of(instance: HierarchicalTree) -> dict[str, tuple[str, ...]]:
    """Every parent declared for every child, in declaration order, without collapsing duplicates."""
    parents_of: dict[str, list[str]] = {}
    for child, parent in instance.parents:
        parents_of.setdefault(child, []).append(parent)
    return {child: tuple(parents) for child, parents in parents_of.items()}


@dataclass(frozen=True)
class HierarchicalTree(Topology):
    kind: ClassVar[str] = "hierarchical_tree"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "single_root": "Exactly one node, the declared root, has no parent.",
        "single_parent": "Every child has exactly one parent.",
        "acyclic": "The parent relation is acyclic.",
        "all_reachable": "Every declared node is reachable from the root.",
        "level_count": "The deepest node lies exactly the declared number of levels below the root.",
    }

    class Parameters(TopologyParameters):
        nodes: tuple[Identifier, ...] = Field(min_length=1)
        root: Identifier
        # Each entry is (child, parent); the root carries no entry.
        parents: tuple[tuple[Identifier, Identifier], ...] = ()
        level_count: BoundedInt | None = None

        @model_validator(mode="after")
        def _refuse_malformed_tree(self) -> HierarchicalTree.Parameters:
            require_distinct("hierarchical_tree", "nodes", self.nodes)
            nodes = set(self.nodes)
            if self.root not in nodes:
                raise ValueError("hierarchical_tree root must be a declared node")
            for child, parent in self.parents:
                if child == self.root:
                    raise ValueError("hierarchical_tree root must have no parent")
                if child not in nodes or parent not in nodes:
                    raise ValueError("hierarchical_tree parent edges must reference declared nodes")
            return self

    nodes: tuple[str, ...] = field(default=())
    root: str = ""
    parents: tuple[tuple[str, str], ...] = field(default=())
    level_count: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", deep_tuple(self.nodes))
        object.__setattr__(self, "parents", deep_tuple(self.parents))

    @classmethod
    def check_invariants(cls, instance: HierarchicalTree, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[HierarchicalTree], None]]:
        return {
            "single_root": cls._check_single_root,
            "single_parent": cls._check_single_parent,
            "acyclic": cls._check_acyclic,
            "all_reachable": cls._check_all_reachable,
            "level_count": cls._check_level_count,
        }

    @staticmethod
    def _check_single_root(instance: HierarchicalTree) -> None:
        children = {child for child, _parent in instance.parents}
        nodes_without_parent = set(instance.nodes) - children
        if nodes_without_parent != {instance.root}:
            raise TopologyInvariantError(
                "hierarchical_tree.single_root: the tree must have exactly one root with no parent"
            )

    @staticmethod
    def _check_single_parent(instance: HierarchicalTree) -> None:
        for child, parents in _parents_of(instance).items():
            if len(parents) != 1:
                raise TopologyInvariantError(
                    f"hierarchical_tree.single_parent: node {child!r} has {len(parents)} parents, "
                    "expected exactly one"
                )

    @staticmethod
    def _check_acyclic(instance: HierarchicalTree) -> None:
        parents_of = _parents_of(instance)
        # Depth-first over every declared edge: a node met again while still on the walk's own
        # stack closes a cycle; a node already fully walked is skipped.
        on_stack: set[str] = set()
        finished: set[str] = set()
        for start in instance.nodes:
            if start in finished:
                continue
            on_stack.add(start)
            stack = [(start, iter(parents_of.get(start, ())))]
            while stack:
                node, parents = stack[-1]
                for parent in parents:
                    if parent in on_stack:
                        raise TopologyInvariantError(
                            "hierarchical_tree.acyclic: the parent relation must be acyclic"
                        )
                    if parent not in finished:
                        on_stack.add(parent)
                        stack.append((parent, iter(parents_of.get(parent, ()))))
                        break
                else:
                    on_stack.discard(node)
                    finished.add(node)
                    stack.pop()

    @staticmethod
    def _check_all_reachable(instance: HierarchicalTree) -> None:
        reachable = {instance.root}
        frontier = [instance.root]
        while frontier:
            current = frontier.pop()
            children = [child for child, parent in instance.parents if parent == current]
            for child in children:
                if child not in reachable:
                    reachable.add(child)
                    frontier.append(child)
        if reachable != set(instance.nodes):
            raise TopologyInvariantError(
                "hierarchical_tree.all_reachable: every node must be reachable from the root"
            )

    @staticmethod
    def _check_level_count(instance: HierarchicalTree) -> None:
        parents_of = _parents_of(instance)

        def depth(node: str) -> int:
            steps = 0
            current = node
            visited = {node}
            while current != instance.root:
                parents = parents_of.get(current, ())
                if not parents:
                    raise TopologyInvariantError(
                        "hierarchical_tree.level_count: a node without a path to the root has no level"
                    )
                if len(parents) != 1:
                    raise TopologyInvariantError(
                        "hierarchical_tree.level_count: a node with more than one parent has no level"
                    )
                (current,) = parents
                if current in visited:
                    raise TopologyInvariantError(
                        "hierarchical_tree.level_count: cannot compute the level of a cyclic node"
                    )
                visited.add(current)
                steps += 1
            return steps

        max_depth = max((depth(node) for node in instance.nodes), default=0)
        if instance.level_count is None or max_depth != instance.level_count:
            raise TopologyInvariantError(
                f"hierarchical_tree.level_count: expected {instance.level_count} level(s) below "
                f"the root, found {max_depth}"
            )
