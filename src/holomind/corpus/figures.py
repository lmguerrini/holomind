"""Figure derivatives retain manifestation rights without inventing figure claims."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from .registry import ManifestationRecord


class FigureDerivative(BaseModel):
    """CDM Figure fields with the manifestation rights copied verbatim."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: str
    manifestation_id: str
    name: str
    aliases: tuple[str, ...] = ()
    description: str | None = None
    rights_class: str
    rights_statement: str | None = None
    rights_evidence: str | None = None
    public_export_allowed: bool
    licence_id: str | None = None


def figures(manifestation: ManifestationRecord) -> tuple[FigureDerivative, ...]:
    """Return no invented figures; text manifestations have an explicitly empty derivative."""
    if not isinstance(manifestation, ManifestationRecord):
        raise TypeError("manifestation must be a ManifestationRecord")
    return ()
