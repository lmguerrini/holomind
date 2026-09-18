"""The six-axis vocabulary remains ordinal only where it is known."""

import pytest

from holomind.epistemic.axes import AxisValue, compare


def test_known_axis_values_are_ordered_without_numeric_coercion() -> None:
    assert compare("HIGH", "MEDIUM") == 1
    assert compare("LOW", "HIGH") == -1
    assert compare("MEDIUM", "MEDIUM") == 0


def test_unknown_is_neither_comparable_nor_numeric() -> None:
    with pytest.raises(ValueError, match="not comparable"):
        compare("UNKNOWN", "HIGH")
    with pytest.raises(TypeError, match="do not support arithmetic"):
        AxisValue("HIGH") + AxisValue("LOW")
    with pytest.raises(TypeError, match="do not support arithmetic"):
        sum((AxisValue("HIGH"), AxisValue("LOW")))
