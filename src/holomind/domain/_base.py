"""Shared immutable model settings used by canonical records."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class CanonicalRecord(BaseModel):
    """An immutable, storage-independent record with a closed public shape."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")
