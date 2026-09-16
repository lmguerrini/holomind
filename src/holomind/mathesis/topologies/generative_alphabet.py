"""A finite alphabet plus production rules whose symbols all belong to that alphabet."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

from pydantic import model_validator

from .base import (
    Identifier,
    Topology,
    TopologyInvariantError,
    TopologyParameters,
    deep_tuple,
    require_distinct,
    run_declared_checks,
)


@dataclass(frozen=True)
class GenerativeAlphabet(Topology):
    kind: ClassVar[str] = "generative_alphabet"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "non_empty_alphabet": "The alphabet carries at least one symbol.",
        "unique_symbols": "Every symbol of the alphabet is unique.",
        "rules_within_alphabet": "Every rule source and every rule product belongs to the alphabet.",
    }

    class Parameters(TopologyParameters):
        alphabet: tuple[Identifier, ...] = ()
        # Each rule is (source_symbol, produced_symbols).
        rules: tuple[tuple[Identifier, tuple[Identifier, ...]], ...] = ()

        @model_validator(mode="after")
        def _refuse_repeated_symbols(self) -> GenerativeAlphabet.Parameters:
            require_distinct("generative_alphabet", "alphabet", self.alphabet)
            return self

    alphabet: tuple[str, ...] = field(default=())
    rules: tuple[tuple[str, tuple[str, ...]], ...] = field(default=())

    def __post_init__(self) -> None:
        object.__setattr__(self, "alphabet", deep_tuple(self.alphabet))
        object.__setattr__(self, "rules", deep_tuple(self.rules))

    @classmethod
    def check_invariants(cls, instance: GenerativeAlphabet, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[GenerativeAlphabet], None]]:
        return {
            "non_empty_alphabet": cls._check_non_empty_alphabet,
            "unique_symbols": cls._check_unique_symbols,
            "rules_within_alphabet": cls._check_rules_within_alphabet,
        }

    @staticmethod
    def _check_non_empty_alphabet(instance: GenerativeAlphabet) -> None:
        if not instance.alphabet:
            raise TopologyInvariantError(
                "generative_alphabet.non_empty_alphabet: requires a non-empty alphabet"
            )

    @staticmethod
    def _check_unique_symbols(instance: GenerativeAlphabet) -> None:
        if len(set(instance.alphabet)) != len(instance.alphabet):
            raise TopologyInvariantError("generative_alphabet.unique_symbols: symbols must be unique")

    @staticmethod
    def _check_rules_within_alphabet(instance: GenerativeAlphabet) -> None:
        alphabet = set(instance.alphabet)
        for source, produced in instance.rules:
            if source not in alphabet:
                raise TopologyInvariantError(
                    "generative_alphabet.rules_within_alphabet: rule source must be in the alphabet"
                )
            for symbol in produced:
                if symbol not in alphabet:
                    raise TopologyInvariantError(
                        "generative_alphabet.rules_within_alphabet: rule product must be in the alphabet"
                    )
