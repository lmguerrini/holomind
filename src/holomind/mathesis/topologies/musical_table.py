"""Rows by columns of ratios; every cell must already be a reduced, positive ratio."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from math import gcd
from typing import ClassVar

from pydantic import Field, model_validator

from .base import (
    BoundedInt,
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
class MusicalTable(Topology):
    kind: ClassVar[str] = "musical_table"
    SUPPORTED_CHECKS: ClassVar[dict[str, str]] = {
        "rectangular": (
            "The table carries one cell row per declared row and one cell per declared column in every row."
        ),
        "reduced_cells": "Every cell is a strictly positive ratio already reduced to lowest terms.",
        "dimensions": "The table carries exactly the declared number of rows and columns.",
    }

    class Parameters(TopologyParameters):
        rows: tuple[Identifier, ...] = Field(min_length=1)
        columns: tuple[Identifier, ...] = Field(min_length=1)
        # cells[row_index][column_index] = (numerator, denominator)
        cells: tuple[tuple[tuple[NonNegativeInt, NonNegativeInt], ...], ...] = Field(min_length=1)
        dimensions: tuple[BoundedInt, BoundedInt] | None = None

        @model_validator(mode="after")
        def _refuse_repeated_headers(self) -> MusicalTable.Parameters:
            require_distinct("musical_table", "rows", self.rows)
            require_distinct("musical_table", "columns", self.columns)
            return self

    rows: tuple[str, ...] = field(default=())
    columns: tuple[str, ...] = field(default=())
    cells: tuple[tuple[tuple[int, int], ...], ...] = field(default=())
    dimensions: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "rows", deep_tuple(self.rows))
        object.__setattr__(self, "columns", deep_tuple(self.columns))
        object.__setattr__(self, "cells", deep_tuple(self.cells))
        object.__setattr__(self, "dimensions", deep_tuple(self.dimensions))

    @classmethod
    def check_invariants(cls, instance: MusicalTable, checks: tuple[str, ...] | None = None) -> None:
        run_declared_checks(cls, instance, checks)

    @classmethod
    def _check_table(cls) -> dict[str, Callable[[MusicalTable], None]]:
        return {
            "rectangular": cls._check_rectangular,
            "reduced_cells": cls._check_reduced_cells,
            "dimensions": cls._check_dimensions,
        }

    @staticmethod
    def _check_rectangular(instance: MusicalTable) -> None:
        for header, declared in (("rows", instance.rows), ("columns", instance.columns)):
            repeated = first_repeated(declared)
            if repeated is not None:
                raise TopologyInvariantError(
                    f"musical_table.rectangular: the declared {header} repeat {repeated!r}"
                )
        if len(instance.cells) != len(instance.rows):
            raise TopologyInvariantError("musical_table.rectangular: must have one cell row per declared row")
        for cell_row in instance.cells:
            if len(cell_row) != len(instance.columns):
                raise TopologyInvariantError(
                    "musical_table.rectangular: every row must have one cell per declared column"
                )

    @staticmethod
    def _check_reduced_cells(instance: MusicalTable) -> None:
        for cell_row in instance.cells:
            for numerator, denominator in cell_row:
                if numerator <= 0 or denominator <= 0:
                    raise TopologyInvariantError(
                        "musical_table.reduced_cells: cells must be strictly positive ratios"
                    )
                if gcd(numerator, denominator) != 1:
                    raise TopologyInvariantError("musical_table.reduced_cells: cells must already be reduced")

    @staticmethod
    def _check_dimensions(instance: MusicalTable) -> None:
        for header, declared in (("rows", instance.rows), ("columns", instance.columns)):
            repeated = first_repeated(declared)
            if repeated is not None:
                raise TopologyInvariantError(
                    f"musical_table.dimensions: the declared {header} repeat {repeated!r}"
                )
        actual = (len(instance.rows), len(instance.columns))
        if instance.dimensions is None or actual != tuple(instance.dimensions):
            raise TopologyInvariantError(
                f"musical_table.dimensions: expected {instance.dimensions}, found {actual}"
            )
