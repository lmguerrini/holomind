"""The identity-operator vocabulary and its normalisation, shared by the epistemic bridge rules and the lens runtime."""

from __future__ import annotations

import re
import unicodedata

IDENTITY_OPERATORS: frozenset[str] = frozenset(
    {
        "identity",
        "identity_with",
        "identity_to",
        "identical",
        "identical_to",
        "identical_with",
        "is_identical_to",
        "is_identical_with",
        "same_as",
        "is_same_as",
        "the_same_as",
        "one_and_the_same",
        "equals",
        "equal",
        "is",
        "same",
        "is_same",
        "identified_with",
        "is_identified_with",
        "identifies_with",
        "coincides",
        "coincides_with",
        "equal_to",
        "is_equal_to",
        "equivalent",
        "equivalent_to",
        "equivalent_with",
        "is_equivalent_to",
        "is_equivalent_with",
        "is_one_with",
        "coextensive_with",
        "=",
        "==",
    }
)


def _normalise_operator(value: object) -> str:
    """NFKC folds compatibility variants (fullwidth letters, NBSP and ideographic space) to their plain
    ASCII forms; it does not, and cannot, fold a genuine Cyrillic or Greek letter to its Latin lookalike --
    those are distinct code points, not compatibility variants of one another."""
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    return re.sub(r"[\s\-]+", "_", text.strip())
