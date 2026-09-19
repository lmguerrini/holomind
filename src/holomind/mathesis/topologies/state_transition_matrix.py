"""A square matrix over a finite set of states, checked against one declared row rule."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

from pydantic import model_validator

from ..vocabularies import RowRule
from .base import (
    Identifier,
    NonNegativeInt,
    Topology,
    TopologyInvariantError,
    TopologyParameters,
    deep_tuple,
    first_repeated,
    require_distinct,
    run_declared_checks,
)


@dataclass(frozen=True)
class StateTransitionMatrix(Topology):
    kind: ClassVar[str] = "state_transition_matrix"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "non_empty_states": "The matrix carries at least one state.",
        "square_matrix": "The matrix carries one row per state and one column per state.",
        "row_rule_satisfied": "Every row satisfies the declared row rule.",
    }

    class Parameters(TopologyParameters):
        states: tuple[Identifier, ...] = ()
        matrix: tuple[tuple[NonNegativeInt, ...], ...] = ()
        row_rule: RowRule = "boolean"
        row_sum: NonNegativeInt | None = None

        @model_validator(mode="after")
        def _refuse_repeated_states(self) -> StateTransitionMatrix.Parameters:
            require_distinct("state_transition_matrix", "states", self.states)
            return self

    states: tuple[str, ...] = field(default=())
    matrix: tuple[tuple[int, ...], ...] = field(default=())
    row_rule: str = "boolean"
    row_sum: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "states", deep_tuple(self.states))
        object.__setattr__(self, "matrix", deep_tuple(self.matrix))

    @classmethod
    def check_invariants(cls, instance: StateTransitionMatrix, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[StateTransitionMatrix], None]]:
        return {
            "non_empty_states": cls._check_non_empty_states,
            "square_matrix": cls._check_square_matrix,
            "row_rule_satisfied": cls._check_row_rule_satisfied,
        }

    @staticmethod
    def _check_non_empty_states(instance: StateTransitionMatrix) -> None:
        if not instance.states:
            raise TopologyInvariantError(
                "state_transition_matrix.non_empty_states: requires at least one state"
            )

    @staticmethod
    def _check_square_matrix(instance: StateTransitionMatrix) -> None:
        repeated = first_repeated(instance.states)
        if repeated is not None:
            raise TopologyInvariantError(
                f"state_transition_matrix.square_matrix: the state set repeats {repeated!r}"
            )
        n = len(instance.states)
        if len(instance.matrix) != n:
            raise TopologyInvariantError("state_transition_matrix.square_matrix: must have one row per state")
        for row in instance.matrix:
            if len(row) != n:
                raise TopologyInvariantError("state_transition_matrix.square_matrix: must be square")

    @staticmethod
    def generate(lines: tuple[str, str], figure_length: int) -> tuple[str, ...]:
        """Every figure of ``figure_length`` positions, built by placing each of ``lines`` over every
        figure already generated -- the doubling construction itself (2, 4, 8, ... 2**figure_length),
        starting from the two Forms (``figure_length=1``) and never listing a figure by hand."""
        if len(lines) != 2 or lines[0] == lines[1]:
            raise TopologyInvariantError(
                "state_transition_matrix.generate: requires exactly two distinct lines"
            )
        if isinstance(figure_length, bool) or not isinstance(figure_length, int) or figure_length < 1:
            raise TopologyInvariantError(
                "state_transition_matrix.generate: figure_length must be a positive integer"
            )
        figures: tuple[str, ...] = lines
        for _ in range(figure_length - 1):
            figures = tuple(figure + line for figure in figures for line in lines)
        return figures

    @staticmethod
    def transition(lines: tuple[str, str], figure: str, position: int) -> str:
        """The figure obtained by changing the line at ``position`` (1-indexed, counted from the first
        character of ``figure``, the bottom line under the bottom-up symbol convention) to the other of
        ``lines``."""
        if len(lines) != 2 or lines[0] == lines[1]:
            raise TopologyInvariantError(
                "state_transition_matrix.transition: requires exactly two distinct lines"
            )
        if isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= len(figure):
            raise TopologyInvariantError(
                f"state_transition_matrix.transition: position {position!r} is out of range for "
                f"{figure!r}"
            )
        index = position - 1
        current = figure[index]
        if current not in lines:
            raise TopologyInvariantError(
                f"state_transition_matrix.transition: {current!r} is not one of {lines!r}"
            )
        other = lines[1] if current == lines[0] else lines[0]
        return figure[:index] + other + figure[index + 1 :]

    @staticmethod
    def _check_row_rule_satisfied(instance: StateTransitionMatrix) -> None:
        if instance.row_rule == "boolean":
            for row in instance.matrix:
                if any(cell not in (0, 1) for cell in row):
                    raise TopologyInvariantError(
                        "state_transition_matrix.row_rule_satisfied: boolean rule requires cells in {0, 1}"
                    )
        elif instance.row_rule == "rows_sum_to":
            if instance.row_sum is None:
                raise TopologyInvariantError(
                    "state_transition_matrix.row_rule_satisfied: rows_sum_to requires a row_sum"
                )
            for row in instance.matrix:
                if sum(row) != instance.row_sum:
                    raise TopologyInvariantError(
                        "state_transition_matrix.row_rule_satisfied: row does not sum to row_sum"
                    )
        else:
            raise TopologyInvariantError(
                "state_transition_matrix.row_rule_satisfied: row_rule must be 'boolean' or 'rows_sum_to'"
            )
