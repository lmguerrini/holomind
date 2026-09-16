"""Locators: the byte-range address a citation resolves to, independent of any particular reader."""

from __future__ import annotations

from pydantic import model_validator

from ..domain.documentary import Citation, HumanAnchor
from ..domain.identity import CanonicalId, NonNegativeSafeInt, Sha256, derivation_key
from ._base import ProvenanceValue

__all__ = ("Locator", "derivation_key")


class Locator(ProvenanceValue):
    """A manifestation digest and byte range, with the human anchor carried alongside for reading aids."""

    manifestation_id: CanonicalId
    content_digest: Sha256
    start_byte: NonNegativeSafeInt
    end_byte: NonNegativeSafeInt
    human_anchor: HumanAnchor | None = None

    @model_validator(mode="after")
    def ordered_range(self) -> Locator:
        if self.start_byte >= self.end_byte:
            raise ValueError("start_byte must precede end_byte")
        return self

    @classmethod
    def from_citation(cls, citation: Citation) -> Locator:
        return cls(
            manifestation_id=citation.manifestation_id,
            content_digest=citation.content_digest,
            start_byte=citation.start_byte,
            end_byte=citation.end_byte,
            human_anchor=citation.human_anchor,
        )
