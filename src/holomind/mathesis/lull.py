"""Counting helpers for the Lullian population: pure arithmetic over declared parameters, never a
stored total."""

from __future__ import annotations

from math import comb


def count_chambers(letters: int, chamber_size: int, readings: int) -> tuple[int, int]:
    """``(triads, chambers)`` for ``letters`` letters combined ``chamber_size`` at a time, each chamber
    read in ``readings`` rotations: ``C(letters, chamber_size)`` and that count times ``readings``.

    Every argument must be a strictly positive integer and ``chamber_size`` may not exceed
    ``letters``; a boolean is refused as not an integer count.
    """
    for name, value in (("letters", letters), ("chamber_size", chamber_size), ("readings", readings)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"count_chambers: {name} must be an integer, got {value!r}")
        if value < 1:
            raise ValueError(f"count_chambers: {name} must be at least 1, got {value}")
    if chamber_size > letters:
        raise ValueError(
            f"count_chambers: chamber_size {chamber_size} exceeds the {letters} letter(s) available"
        )
    triads = comb(letters, chamber_size)
    return triads, triads * readings
