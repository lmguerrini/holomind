"""Acquisition ports for synthetic and manifest-bound private inbox witnesses."""

from .manual_inbox import ManualInboxAcquisition
from .synthetic import SyntheticWitnessAcquisition

__all__ = ("ManualInboxAcquisition", "SyntheticWitnessAcquisition")
