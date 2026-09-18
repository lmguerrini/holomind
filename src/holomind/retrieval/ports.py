"""Closed records and narrow ports for derived passage retrieval.

Retrieval ranks byte-addressed passages.  A hit is never an assertion, evidence,
or a truth score; its scores only describe this reproducible index operation.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RetrievalFilters(BaseModel):
    """SQL-selectable corpus constraints; an empty tuple leaves that dimension open."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    source_id: tuple[str, ...] = ()
    manifestation_id: tuple[str, ...] = ()
    language: tuple[str, ...] = ()
    tier: tuple[str, ...] = ()
    rights_class: tuple[str, ...] = ()
    public_export_allowed: bool | None = None


class SeedHit(BaseModel):
    """A ranked passage locator, never an assertion or a statement of truth."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    passage_id: str
    manifestation_id: str
    source_id: str
    content_digest: str
    start_byte: int = Field(ge=0)
    end_byte: int = Field(gt=0)
    derivation_key: str
    lexical_rank: float | None = None
    vector_rank: float | None = None
    fused_score: float
    index_fingerprint: str

    @model_validator(mode="after")
    def has_an_ordered_locator(self) -> SeedHit:
        if self.start_byte >= self.end_byte:
            raise ValueError("start_byte must precede end_byte")
        return self


class LexicalIndexPort(Protocol):
    """The lexical half of a derived-passage index; ``index`` and ``search`` both act on the one
    shared passage index table, never a channel-specific copy."""

    def index(self, passages: tuple[Mapping[str, object], ...]) -> None: ...

    def search(
        self, query: str, filters: RetrievalFilters | None, k: int
    ) -> tuple[SeedHit, ...]: ...


class VectorIndexPort(Protocol):
    """The vector half of a derived-passage index; ``index`` and ``search`` both act on the one
    shared passage index table, never a channel-specific copy."""

    def index(self, passages: tuple[Mapping[str, object], ...]) -> None: ...

    def search(
        self, query: str, filters: RetrievalFilters | None, k: int
    ) -> tuple[SeedHit, ...]: ...
