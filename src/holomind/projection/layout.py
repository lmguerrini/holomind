"""A deterministic, seeded layout: node positions and camera presets that depend on nothing but the
sorted node ids and the caller's own ``layout_seed`` -- never on wall-clock time, hash randomisation or
insertion order, so two runs over the same ids and seed place every node at the identical integer
coordinate, in any process, under any hash seed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence

_COORDINATE_SPAN = 4096  # coordinates land in [-2048, 2048); ample spread for a small representative graph.


def _coordinate(node_id: str, layout_seed: int, axis: int) -> int:
    """One coordinate of ``node_id``'s position: a slice of the sha256 digest of the seed, the node id
    and the axis index, read as a big-endian integer and folded into a bounded, symmetric integer range.
    Every input is textual and explicit -- never Python's own randomised ``hash()`` -- so the same three
    values always fold to the same integer, in any process, under any ``PYTHONHASHSEED``."""
    digest = hashlib.sha256(f"{layout_seed}:{node_id}:{axis}".encode()).digest()
    magnitude = int.from_bytes(digest[:8], "big")
    return magnitude % _COORDINATE_SPAN - _COORDINATE_SPAN // 2


def seeded_positions(node_ids: Sequence[str], layout_seed: int) -> dict[str, tuple[int, int, int]]:
    """One ``(x, y, z)`` integer triple per id in ``node_ids``, a pure function of the sorted ids and
    ``layout_seed`` alone. Refuses outright, rather than silently colliding, on the astronomically
    unlikely event that two distinct ids fold to the same triple -- a caller must never render two nodes
    on top of each other without knowing it."""
    positions: dict[str, tuple[int, int, int]] = {}
    seen: dict[tuple[int, int, int], str] = {}
    for node_id in sorted(set(node_ids)):
        position = (
            _coordinate(node_id, layout_seed, 0),
            _coordinate(node_id, layout_seed, 1),
            _coordinate(node_id, layout_seed, 2),
        )
        collision = seen.get(position)
        if collision is not None:
            raise ValueError(
                f"layout seed {layout_seed} folds {node_id!r} and {collision!r} to the same position "
                f"{position}; refusing to render two nodes at one point"
            )
        seen[position] = node_id
        positions[node_id] = position
    return positions


def overview_camera(positions: Mapping[str, tuple[int, int, int]]) -> dict[str, object]:
    """One deterministic "overview" camera preset: its target is the integer centroid of every
    position, and it sits offset from that centroid by a fixed multiple of the layout's own bounding
    radius, so the whole representative graph stays in view whatever its actual extent turns out to be."""
    if not positions:
        return {"id": "overview", "position": [0, 0, 0], "target": [0, 0, 0], "label": "Overview"}
    xs = [position[0] for position in positions.values()]
    ys = [position[1] for position in positions.values()]
    zs = [position[2] for position in positions.values()]
    target = (
        sum(xs) // len(xs),
        sum(ys) // len(ys),
        sum(zs) // len(zs),
    )
    radius = max(
        max((abs(x - target[0]) for x in xs), default=0),
        max((abs(y - target[1]) for y in ys), default=0),
        max((abs(z - target[2]) for z in zs), default=0),
        1,
    )
    offset = radius * 2 + 8
    return {
        "id": "overview",
        "position": [target[0] + offset, target[1] + offset, target[2] + offset],
        "target": list(target),
        "label": "Overview",
    }
