"""Distiller: the workflow runtime port, Athanor bootstrap and the Knowledge-Distiller pipeline.

The package resolves its names lazily: importing one leaf module of this package (the policy validator
the epistemic bridge rules read, most concretely) must never execute the pipeline modules, which in turn
read the retrieval and epistemic packages -- an eager package import would close that ring on itself.
"""

from __future__ import annotations

import importlib
from typing import Any

_EXPORTS: dict[str, tuple[str, str | None]] = {
    "AssertionCandidate": (".candidates", "AssertionCandidate"),
    "AssertionCandidateRepository": (".ledger", "AssertionCandidateRepository"),
    "CandidateEventRepository": (".ledger", "CandidateEventRepository"),
    "CandidateRefused": (".candidates", "CandidateRefused"),
    "DistillationReport": (".citrinitas", "DistillationReport"),
    "InterruptReason": (".interrupts", "InterruptReason"),
    "LangGraphAdapter": (".langgraph_adapter", "LangGraphAdapter"),
    "LocalWorkflowAdapter": (".runtime", "LocalWorkflowAdapter"),
    "PostgresCheckpoints": (".persistence", "PostgresCheckpoints"),
    "PostgresWorkflowLedger": (".persistence", "PostgresWorkflowLedger"),
    "Proposer": (".candidates", "Proposer"),
    "RatioTableExtractor": (".candidates", "RatioTableExtractor"),
    "Refusal": (".candidates", "Refusal"),
    "UnsupportedAthanorNode": (".runtime", "UnsupportedAthanorNode"),
    "citation_admission": (".review", "citation_admission"),
    "citation_status": (".policy_validator", "citation_status"),
    "citrinitas": (".citrinitas", None),
    "interrupt_reason": (".interrupts", "interrupt_reason"),
    "provenance_jsonl": (".provenance", "provenance_jsonl"),
    "rubedo": (".rubedo", None),
    "validate": (".policy_validator", "validate"),
}

__all__ = tuple(sorted(_EXPORTS))


def __getattr__(name: str) -> Any:
    try:
        module_name, attribute = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    module = importlib.import_module(module_name, __name__)
    value = module if attribute is None else getattr(module, attribute)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
