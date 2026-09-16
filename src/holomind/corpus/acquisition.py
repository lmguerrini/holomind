"""Bounded, policy-gated acquisition mechanics for CAP-006 adapters."""

from __future__ import annotations

from collections.abc import Callable
from time import sleep as _sleep

from .registry import ManifestationRecord

RETRY_DELAYS_SECONDS: tuple[int, ...] = (5, 30, 120)


class ConsultationOnly(ValueError):
    """Raised before any automatic request for a consultation-only manifestation."""


class AcquisitionQuarantined(RuntimeError):
    """Signals bounded transient retries were exhausted and the run must quarantine."""


def require_automated_download(manifestation: ManifestationRecord) -> None:
    if not manifestation.automated_download_allowed:
        raise ConsultationOnly("manifestation is consultation-only; manual acquisition is required")


def fetch_with_retry[T](
    manifestation: ManifestationRecord,
    fetch: Callable[[], T],
    *,
    sleep: Callable[[float], None] = _sleep,
) -> T:
    """Perform one authorised fetch plus the frozen 5/30/120-second retry ladder."""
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
