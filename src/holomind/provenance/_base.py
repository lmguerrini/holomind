"""Shared immutable model settings for provenance-layer value objects.

Deliberately not ``holomind.domain._base.CanonicalRecord``: a locator or a quote-lint result is not a
canonical record and must not register as one, since ``holomind.domain`` reflects over every subclass of
``CanonicalRecord`` to check its own closed-vocabulary and pattern manifests are complete.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ProvenanceValue(BaseModel):
    """An immutable, storage-independent value with a closed public shape."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, regex_engine="python-re")
