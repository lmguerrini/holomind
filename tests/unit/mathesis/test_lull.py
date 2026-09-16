"""``count_chambers``: pure counting over declared parameters, refusing every malformed argument."""

from __future__ import annotations

from itertools import combinations

import pytest

from holomind.mathesis import count_chambers as exported_count_chambers
from holomind.mathesis.lull import count_chambers


def test_count_chambers_is_exported_from_the_package():
    assert exported_count_chambers is count_chambers


@pytest.mark.parametrize(
    ("letters", "chamber_size", "readings"),
    [(9, 3, 3), (4, 2, 1), (5, 5, 2), (1, 1, 1), (6, 1, 4)],
)
def test_count_chambers_matches_an_enumeration(letters: int, chamber_size: int, readings: int):
    triads, chambers = count_chambers(letters, chamber_size, readings)
    subsets = list(combinations(range(letters), chamber_size))
    assert triads == len(subsets)
    assert chambers == len({(subset, reading) for subset in subsets for reading in range(readings)})


def test_count_chambers_returns_a_pair_of_integers():
    result = count_chambers(9, 3, 3)
    assert isinstance(result, tuple) and len(result) == 2
    assert all(type(value) is int for value in result)


@pytest.mark.parametrize("name", ["letters", "chamber_size", "readings"])
@pytest.mark.parametrize("value", [0, -1])
def test_count_chambers_refuses_a_non_positive_argument_by_name(name: str, value: int):
    arguments = {"letters": 9, "chamber_size": 3, "readings": 3, name: value}
    with pytest.raises(ValueError, match=f"count_chambers: {name} must be at least 1, got {value}"):
        count_chambers(**arguments)


@pytest.mark.parametrize("name", ["letters", "chamber_size", "readings"])
@pytest.mark.parametrize("value", [True, 3.0, "3"])
def test_count_chambers_refuses_a_non_integer_argument_by_name(name: str, value: object):
    arguments = {"letters": 9, "chamber_size": 3, "readings": 3, name: value}
    with pytest.raises(TypeError, match=f"count_chambers: {name} must be an integer"):
        count_chambers(**arguments)


def test_count_chambers_refuses_a_chamber_larger_than_the_alphabet():
    with pytest.raises(ValueError, match="chamber_size 4 exceeds the 3 letter\\(s\\) available"):
        count_chambers(3, 4, 1)
