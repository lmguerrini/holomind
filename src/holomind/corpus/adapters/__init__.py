"""Acquisition ports for synthetic and manifest-bound private inbox witnesses."""

from .gutenberg import GutenbergAcquisition
from .internet_archive import InternetArchiveAcquisition
from .manual_inbox import ManualInboxAcquisition
from .synthetic import SyntheticWitnessAcquisition

__all__ = ("GutenbergAcquisition", "InternetArchiveAcquisition", "ManualInboxAcquisition", "SyntheticWitnessAcquisition")
