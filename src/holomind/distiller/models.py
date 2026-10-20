"""Strict, public-safe runtime records for the Athanor bootstrap pipeline.

These are ledger/checkpoint shapes, not canonical-source records.  They carry
logical storage identifiers and byte facts, never a filesystem path or corpus
content.  The PostgreSQL repository serialises exactly these records as JSON.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal, get_args

from ..corpus.storage import StorageUri
from .path_markers import contains_path_marker

NodeName = Literal[
    "nigredo_acquire",
    "nigredo_verify",
    "albedo_extract",
    "albedo_normalise",
    "human_review_interrupt",
    "citrinitas",
    "rubedo",
]
RunState = Literal["RUNNING", "QUARANTINED", "REVIEW_REQUIRED", "COMPLETED", "HUMAN_DECISION_REQUIRED"]
EventKind = Literal[
    "RUN_STARTED", "NODE_COMPLETED", "QUARANTINED", "REVIEW_REQUIRED", "COMPLETED",
    "HUMAN_DECISION_REQUIRED", "HUMAN_DECISION_RECORDED",
]
AcquisitionMode = Literal["AUTOMATED", "MANUAL"]
AcquisitionState = Literal[
    "DISCOVERED", "RIGHTS_REVIEWED", "APPROVED_FOR_DOWNLOAD", "MANUAL_ACQUISITION_REQUIRED", "DOWNLOADING",
    "DOWNLOADED", "VERIFIED", "EXTRACTED", "NORMALIZED", "REVIEW_REQUIRED", "APPROVED", "INDEXED",
    "QUARANTINED", "FAILED",
]

_NODE_ORDER: tuple[NodeName, ...] = (
    "nigredo_acquire",
    "nigredo_verify",
    "albedo_extract",
    "albedo_normalise",
    "human_review_interrupt",
)
_RIGHTS = frozenset(
    (
        "ORIGINAL",
        "PUBLIC_DOMAIN",
        "LICENSED",
        "AI_ASSISTED",
        "PRIVATE_RESEARCH_ONLY",
        "RIGHTS_REVIEW_REQUIRED",
    )
)
_EVENT_KINDS = frozenset(get_args(EventKind))
_RUN_STATES = frozenset(get_args(RunState))
# A run only ever reaches state COMPLETED through its own COMPLETED event, and each of these kinds
# keeps to its own state; a pause carries its own paused state and a recorded resolution carries the
# run back to RUNNING -- it can never itself be a terminal state.
_KIND_REQUIRES_STATE: dict[str, str] = {
    "RUN_STARTED": "RUNNING",
    "NODE_COMPLETED": "RUNNING",
    "QUARANTINED": "QUARANTINED",
    "REVIEW_REQUIRED": "REVIEW_REQUIRED",
    "COMPLETED": "COMPLETED",
    "HUMAN_DECISION_REQUIRED": "HUMAN_DECISION_REQUIRED",
    "HUMAN_DECISION_RECORDED": "RUNNING",
}


def kind_state_is_coherent(kind: str, state: str) -> bool:
    """Whether a control-string ``kind``/``state`` pair is a coherent tuple -- the same rule both
    ledgers apply at append, so a record built outside ``WorkflowEvent``'s own construction is
    refused there as well."""
    if state == "COMPLETED" and kind != "COMPLETED":
        return False
    required = _KIND_REQUIRES_STATE.get(kind)
    return required is None or state == required


class AcquisitionQuarantined(RuntimeError):
    """Signals exhausted automatic retries with optional manifest-bound facts."""

    def __init__(self, message: str, *, context: AcquiredBytes | None = None) -> None:
        super().__init__(message)
        self.context = context


def _refuse_path(value: str, field: str) -> None:
    """Refuse a filesystem path or a path-shaped marker anywhere in ``value``, not only as its prefix --
    the same rule the candidate inbox applies to every free-text field."""
    if (
        value.startswith(("/", "~", "\\"))
        or value.lower().startswith("file:")
        or (len(value) > 1 and value[1] == ":")
        or contains_path_marker(value)
    ):
        raise ValueError(f"{field} must not carry a filesystem path")


def _require_identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not value or any(character.isspace() for character in value):
        raise ValueError(f"{field} must be a non-whitespace identifier")
    _refuse_path(value, field)


def _require_vocabulary(value: str, vocabulary: frozenset[str], field: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    _refuse_path(value, field)
    if value not in vocabulary:
        raise ValueError(f"{field} is not in the closed control vocabulary")


def _require_digest(value: str, field: str) -> None:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{field} must be a lowercase sha256 digest")


@dataclass(frozen=True, slots=True)
class AcquiredBytes:
    """A verified admission input; bytes remain process-local and are never serialised."""

    source_id: str
    manifestation_id: str
    expected_sha256: str
    rights_class: str
    mime_type: str
    content: bytes
    public_export_allowed: bool = False
    acquisition_mode: AcquisitionMode = "AUTOMATED"
    automated_download_allowed: bool = False
    extract_start_byte: int = 0
    extract_end_byte: int | None = None
    review_required: bool = False
    decision_reference: str | None = None
    page_anchor_start: str | None = None
    page_anchor_end: str | None = None

    def __post_init__(self) -> None:
        _require_identifier(self.source_id, "source_id")
        _require_identifier(self.manifestation_id, "manifestation_id")
        _require_digest(self.expected_sha256, "expected_sha256")
        if self.rights_class not in _RIGHTS:
            raise ValueError("rights_class is not in the closed rights vocabulary")
        if not isinstance(self.mime_type, str) or not self.mime_type or "/" not in self.mime_type:
            raise ValueError("mime_type must be a non-empty media type")
        _refuse_path(self.mime_type, "mime_type")
        if not isinstance(self.content, bytes):
            raise TypeError("content must be bytes")
        if not isinstance(self.public_export_allowed, bool):
            raise TypeError("public_export_allowed must be boolean")
        if self.acquisition_mode not in ("AUTOMATED", "MANUAL"):
            raise ValueError("acquisition_mode is not supported")
        if not isinstance(self.automated_download_allowed, bool):
            raise TypeError("automated_download_allowed must be boolean")
        if self.extract_start_byte < 0 or (self.content and self.extract_start_byte > len(self.content)):
            raise ValueError("extract_start_byte must be within acquired content")
        if self.extract_end_byte is not None and (
            self.extract_end_byte <= self.extract_start_byte or (self.content and self.extract_end_byte > len(self.content))
        ):
            raise ValueError("extract_end_byte must be after extract_start_byte within acquired content")
        if self.decision_reference is not None:
            _require_identifier(self.decision_reference, "decision_reference")
        if (self.page_anchor_start is None) != (self.page_anchor_end is None):
            raise ValueError("page anchors require both a start and an end")
        for field in ("page_anchor_start", "page_anchor_end"):
            value = getattr(self, field)
            if value is not None:
                _require_identifier(value, field)


@dataclass(frozen=True, slots=True)
class WorkflowEvent:
    event_id: str
    run_id: str
    sequence: int
    kind: EventKind
    node_name: NodeName | None
    state: RunState
    derivation_key: str
    rights_class: str
    source_id: str
    manifestation_id: str
    storage_uri: StorageUri | None = None
    content_digest: str | None = None
    expected_sha256: str | None = None
    byte_size: int | None = None
    mime_type: str | None = None
    public_export_allowed: bool = False
    acquisition_mode: AcquisitionMode = "AUTOMATED"
    automated_download_allowed: bool = False
    review_required: bool = False
    reason: str | None = None
    decision_reference: str | None = None
    extract_start_byte: int | None = None
    extract_end_byte: int | None = None
    acquisition_state: AcquisitionState = "DISCOVERED"
    page_anchor_start: str | None = None
    page_anchor_end: str | None = None
    recorded_ids: tuple[str, ...] = ()
    parent_run_id: str | None = None
    applied_decision_ids: tuple[str, ...] = ()
    reviewer_id: str | None = None
    rationale: str | None = None
    proposer_identity_fingerprints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field in ("event_id", "run_id", "source_id", "manifestation_id"):
            _require_identifier(getattr(self, field), field)
        _require_digest(self.derivation_key, "derivation_key")
        _require_vocabulary(self.kind, _EVENT_KINDS, "kind")
        _require_vocabulary(self.state, _RUN_STATES, "state")
        if not kind_state_is_coherent(self.kind, self.state):
            raise ValueError(f"kind {self.kind!r} and state {self.state!r} are not a coherent pair")
        if self.rights_class not in _RIGHTS:
            raise ValueError("rights_class is not in the closed rights vocabulary")
        if self.sequence < 0:
            raise ValueError("sequence must be non-negative")
        if self.content_digest is not None:
            _require_digest(self.content_digest, "content_digest")
        if self.expected_sha256 is not None:
            _require_digest(self.expected_sha256, "expected_sha256")
        if self.byte_size is not None and self.byte_size < 0:
            raise ValueError("byte_size must be non-negative")
        if not isinstance(self.public_export_allowed, bool):
            raise TypeError("public_export_allowed must be boolean")
        if self.acquisition_mode not in ("AUTOMATED", "MANUAL"):
            raise ValueError("acquisition_mode is not supported")
        if not isinstance(self.automated_download_allowed, bool):
            raise TypeError("automated_download_allowed must be boolean")
        if self.acquisition_state not in {
            "DISCOVERED", "RIGHTS_REVIEWED", "APPROVED_FOR_DOWNLOAD", "MANUAL_ACQUISITION_REQUIRED", "DOWNLOADING",
            "DOWNLOADED", "VERIFIED", "EXTRACTED", "NORMALIZED", "REVIEW_REQUIRED", "APPROVED", "INDEXED",
            "QUARANTINED", "FAILED",
        }:
            raise ValueError("acquisition_state is not in the closed lifecycle vocabulary")
        if self.node_name is not None:
            _require_identifier(self.node_name, "node_name")
        if self.mime_type is not None:
            _refuse_path(self.mime_type, "mime_type")
        if self.reason is not None:
            _refuse_path(self.reason, "reason")
        if self.extract_start_byte is not None and self.extract_start_byte < 0:
            raise ValueError("extract_start_byte must be non-negative")
        if self.extract_end_byte is not None and (
            self.extract_start_byte is None or self.extract_end_byte <= self.extract_start_byte
        ):
            raise ValueError("extract_end_byte must follow extract_start_byte")
        if self.storage_uri is not None and self.content_digest is not None and self.storage_uri.sha256 != self.content_digest:
            raise ValueError("storage_uri digest must equal content_digest")
        if self.decision_reference is not None:
            _require_identifier(self.decision_reference, "decision_reference")
        if (self.page_anchor_start is None) != (self.page_anchor_end is None):
            raise ValueError("page anchors require both a start and an end")
        for field in ("page_anchor_start", "page_anchor_end"):
            value = getattr(self, field)
            if value is not None:
                _require_identifier(value, field)
        for candidate_id in self.recorded_ids:
            _require_identifier(candidate_id, "recorded_ids")
        if self.parent_run_id is not None:
            _require_identifier(self.parent_run_id, "parent_run_id")
        for decision_id in self.applied_decision_ids:
            _require_identifier(decision_id, "applied_decision_ids")
        for fingerprint in self.proposer_identity_fingerprints:
            _require_digest(fingerprint, "proposer_identity_fingerprints")
        if self.reviewer_id is not None:
            _require_identifier(self.reviewer_id, "reviewer_id")
        if self.rationale is not None:
            if not self.rationale.strip():
                raise ValueError("rationale must not be blank")
            _refuse_path(self.rationale, "rationale")

    def jsonable(self) -> dict[str, object]:
        record = asdict(self)
        if self.storage_uri is not None:
            record["storage_uri"] = str(self.storage_uri)
        return record


@dataclass(frozen=True, slots=True)
class WorkflowCheckpoint:
    run_id: str
    node_name: NodeName
    state: RunState
    last_sequence: int
    derivation_key: str

    def __post_init__(self) -> None:
        _require_identifier(self.run_id, "run_id")
        _require_identifier(self.node_name, "node_name")
        _require_vocabulary(self.state, _RUN_STATES, "state")
        _require_digest(self.derivation_key, "derivation_key")
        if self.last_sequence < 0:
            raise ValueError("last_sequence must be non-negative")
