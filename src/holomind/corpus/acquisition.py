"""Bounded, policy-gated acquisition mechanics for CAP-006 adapters."""

from __future__ import annotations

from collections.abc import Callable
from time import sleep as _sleep

from ..distiller.models import AcquiredBytes, AcquisitionQuarantined
from .registry import CanonicalRegistry, ManifestationRecord

RETRY_DELAYS_SECONDS: tuple[int, ...] = (5, 30, 120)


class ConsultationOnly(ValueError):
    """Raised before any automatic request for a consultation-only manifestation."""


def require_automated_download(manifestation: ManifestationRecord) -> None:
    if not manifestation.automated_download_allowed:
        raise ConsultationOnly("manifestation is consultation-only; manual acquisition is required")


def fetch_with_retry[T](
    source_id: str,
    manifestation_id: str,
    registry: CanonicalRegistry,
    fetch: Callable[[], T],
    *,
    sleep: Callable[[float], None] = _sleep,
) -> T:
    """Resolve canonical admission before one authorised fetch and its retry ladder."""
    if not isinstance(registry, CanonicalRegistry):
        raise TypeError("fetch_with_retry requires a CanonicalRegistry")
    _source, manifestation = registry.admission(source_id, manifestation_id)
    require_automated_download(manifestation)
    last_error: Exception | None = None
    for delay in (0, *RETRY_DELAYS_SECONDS):
        if delay:
            sleep(delay)
        try:
            return fetch()
        except OSError as error:  # The caller records the terminal quarantine event.
            last_error = error
    raise AcquisitionQuarantined("automatic acquisition retries exhausted") from last_error


def quarantined_context(
    manifestation: ManifestationRecord,
    source_id: str,
    *,
    mime_type: str,
    extract_start_byte: int = 0,
    extract_end_byte: int | None = None,
) -> AcquiredBytes:
    """Make the minimal, path-free ledger context for a failed remote fetch.

    The terminal retry has no bytes to store or verify.  It nevertheless needs
    a manifest-bound identity so the runtime can record a quarantined run
    rather than leaving a failed automatic request outside the state machine.
    """
    assert manifestation.sha256 is not None
    return AcquiredBytes(
        source_id=source_id,
        manifestation_id=manifestation.manifestation_id,
        expected_sha256=str(manifestation.sha256),
        rights_class=manifestation.rights_class,
        mime_type=mime_type,
        content=b"",
        public_export_allowed=manifestation.public_export_allowed,
        acquisition_mode="AUTOMATED",
        automated_download_allowed=manifestation.automated_download_allowed,
        extract_start_byte=extract_start_byte,
        extract_end_byte=extract_end_byte,
        review_required=manifestation.review_required,
        decision_reference=manifestation.review_decision_reference,
        page_anchor_start=manifestation.page_anchor_start,
        page_anchor_end=manifestation.page_anchor_end,
    )
