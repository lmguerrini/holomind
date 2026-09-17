"""Pure corpus derivative assembly, content-addressed persistence, and quote-lint read-back.

The JSONL is deliberately clock-free; persistence is the only layer that adds a
server-recorded time to append-only artifact rows.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from ..domain.derived import DerivedArtifact
from ..domain.documentary import Citation
from ..domain.identity import derivation_key
from ..persistence.repositories import DerivedArtifactRepository
from ..provenance.blob import STORAGE_URI_PATTERN, BlobOffline, BlobReader
from .figures import FigureDerivative, figures
from .normalise import NormalisationConfig, NormalisedMaster, normalise_master
from .registry import ManifestationRecord, SourceRecord
from .segment import PassageDerivative, SegmentationRule, segment
from .storage import DerivedStore, StorageUri


def _line(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


def _passage_payload(passage: PassageDerivative) -> dict[str, object]:
    return passage.model_dump(mode="json", exclude={"master"})


def _figure_payload(figure: FigureDerivative) -> dict[str, object]:
    return figure.model_dump(mode="json")


@dataclass(frozen=True, slots=True)
class CorpusDerivatives:
    """The deterministic, in-memory output of one corpus derivation."""

    normalised: NormalisedMaster
    passages: tuple[PassageDerivative, ...]
    figures: tuple[FigureDerivative, ...]
    passages_jsonl: bytes
    figures_jsonl: bytes
    provenance_jsonl: bytes
    derivation_keys: dict[str, str]
    config_version: str


@dataclass(frozen=True, slots=True)
class PersistedCorpusDerivatives:
    """Logical locations and append-only records for persisted corpus outputs."""

    normalised_uri: StorageUri
    passages_uri: StorageUri
    figures_uri: StorageUri
    provenance_uri: StorageUri
    artifacts: tuple[DerivedArtifact, ...]


def derive_corpus(
    master_bytes: bytes,
    *,
    source: SourceRecord,
    manifestation: ManifestationRecord,
    config: NormalisationConfig,
    rule: SegmentationRule,
    page_range: str | None = None,
    tool_version: str = "1.0.0",
) -> CorpusDerivatives:
    """Build every derivative as a function only of bytes and stated configuration."""
    normalised = normalise_master(master_bytes, config)
    passages = segment(normalised, rule, source=source, manifestation=manifestation, page_range=page_range)
    figure_rows = figures(manifestation)
    master_key = derivation_key(
        [normalised.source_sha256], "normalisation", config.version, config.model_dump(mode="python")
    )
    segmentation_parameters = {
        **config.model_dump(mode="python"),
        "config_fingerprint": config.fingerprint,
        "rule": rule,
        "tool_version": tool_version,
    }
    json_keys = {
        name: derivation_key(
            [normalised.normalised_sha256],
            "segmentation",
            config.version,
            {**segmentation_parameters, "name": name},
        )
        for name in ("passages.jsonl", "figures.jsonl", "provenance.jsonl")
    }
    passages_jsonl = b"".join(_line(_passage_payload(item)) for item in passages)
    figures_jsonl = b"".join(_line(_figure_payload(item)) for item in figure_rows)
    keys = {
        "normalised-nfc.txt": master_key,
        **json_keys,
    }
    provenance_rows = (
        {
            "derivation_key": master_key,
            "inputs": [normalised.source_sha256],
            "output": normalised.normalised_sha256,
            "transform_kind": "normalisation",
            "transform_version": config.version,
            "tool_version": tool_version,
            "parameters": config.model_dump(mode="json"),
        },
        {
            "derivation_key": json_keys["passages.jsonl"],
            "inputs": [normalised.normalised_sha256],
            "output": hashlib.sha256(passages_jsonl).hexdigest(),
            "name": "passages.jsonl",
            "transform_kind": "segmentation",
            "transform_version": config.version,
            "tool_version": tool_version,
            "parameters": segmentation_parameters,
        },
        {
            "derivation_key": json_keys["figures.jsonl"],
            "inputs": [normalised.normalised_sha256],
            "output": hashlib.sha256(figures_jsonl).hexdigest(),
            "name": "figures.jsonl",
            "transform_kind": "segmentation",
            "transform_version": config.version,
            "tool_version": tool_version,
            "parameters": segmentation_parameters,
        },
        {
            "derivation_key": json_keys["provenance.jsonl"],
            "inputs": [normalised.normalised_sha256],
            "name": "provenance.jsonl",
            "transform_kind": "segmentation",
            "transform_version": config.version,
            "tool_version": tool_version,
            "parameters": segmentation_parameters,
        },
    )
    provenance_jsonl = b"".join(_line(row) for row in provenance_rows)
    return CorpusDerivatives(
        normalised=normalised,
        passages=passages,
        figures=figure_rows,
        passages_jsonl=passages_jsonl,
        figures_jsonl=figures_jsonl,
        provenance_jsonl=provenance_jsonl,
        derivation_keys=keys,
        config_version=config.version,
    )


def _artifact(
    *, content: bytes, parent_digests: tuple[str, ...], transform_kind: str, version: str, key: str
) -> DerivedArtifact:
    return DerivedArtifact(
        id=hashlib.sha256(f"artifact:{key}".encode("ascii")).hexdigest(),
        parent_digests=parent_digests,
        transform_kind=transform_kind,  # type: ignore[arg-type]
        transform_version=version,
        derivation_key=key,
        artifact_content_hash=hashlib.sha256(content).hexdigest(),
    )


def persist_corpus_derivatives(
    derivatives: CorpusDerivatives,
    *,
    derived_store: DerivedStore,
    repository: DerivedArtifactRepository,
    manifestation_id: str,
) -> PersistedCorpusDerivatives:
    """Write immutable objects and insert each artifact only when its key is new."""
    if not isinstance(derivatives, CorpusDerivatives):
        raise TypeError("derivatives must be a CorpusDerivatives")
    if not manifestation_id or manifestation_id.startswith(("/", "~", "\\")):
        raise ValueError("manifestation_id must be a logical identifier")
    objects = (
        ("normalised-nfc.txt", derivatives.normalised.content, (derivatives.normalised.source_sha256,), "normalisation"),
        ("passages.jsonl", derivatives.passages_jsonl, (derivatives.normalised.normalised_sha256,), "segmentation"),
        ("figures.jsonl", derivatives.figures_jsonl, (derivatives.normalised.normalised_sha256,), "segmentation"),
        ("provenance.jsonl", derivatives.provenance_jsonl, (derivatives.normalised.normalised_sha256,), "segmentation"),
    )
    uris: dict[str, StorageUri] = {}
    records: list[DerivedArtifact] = []
    for name, content, parents, kind in objects:
        uri = derived_store.put(content, name=name)
        uris[name] = uri
        candidate = _artifact(
            content=content,
            parent_digests=parents,
            transform_kind=kind,
            version=derivatives.config_version,
            key=derivatives.derivation_keys[name],
        )
        existing = repository.find_by_derivation_key(candidate.derivation_key)
        records.append(existing if existing is not None else repository.insert(candidate))
    return PersistedCorpusDerivatives(
        normalised_uri=uris["normalised-nfc.txt"],
        passages_uri=uris["passages.jsonl"],
        figures_uri=uris["figures.jsonl"],
        provenance_uri=uris["provenance.jsonl"],
        artifacts=tuple(records),
    )


class MasterBlobReader(BlobReader):
    """Resolve manifestation-digest citations to CAP-007 derived bytes, then raw bytes."""

    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    def _path(self, storage_uri: str) -> Path:
        match = STORAGE_URI_PATTERN.fullmatch(storage_uri)
        if match is None or match["record_class"] != "manifestation":
            raise ValueError("MasterBlobReader requires holomind://manifestation/<digest>")
        digest = match["digest"]
        for storage_class in ("derived", "raw"):
            candidate = self._root / storage_class / digest
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
        raise BlobOffline(f"no blob is stored for {storage_uri!r}")

    def read(self, storage_uri: str, start: int, end: int) -> bytes:
        try:
            with self._path(storage_uri).open("rb") as stream:
                stream.seek(start)
                return stream.read(end - start)
        except BlobOffline:
            raise
        except OSError as error:
            reason = error.strerror or type(error).__name__
            raise BlobOffline(f"could not read {storage_uri!r}: {reason}") from None

    def digest(self, storage_uri: str) -> str:
        try:
            return hashlib.sha256(self._path(storage_uri).read_bytes()).hexdigest()
        except BlobOffline:
            raise
        except OSError as error:
            reason = error.strerror or type(error).__name__
            raise BlobOffline(f"could not read {storage_uri!r}: {reason}") from None


def passage_citation(
    passage: PassageDerivative,
    *,
    work: str,
    edition: str,
    rights_class: str,
    recorded_at: str,
) -> Citation:
    """Build the CAP-004 citation whose range quote-lint resolves through the master reader."""
    if not isinstance(passage, PassageDerivative):
        raise TypeError("passage must be a PassageDerivative")
    return Citation(
        id=hashlib.sha256(f"citation:{passage.id}".encode()).hexdigest(),
        manifestation_id=passage.manifestation_id,
        content_digest=passage.content_digest,
        start_byte=passage.start_byte,
        end_byte=passage.end_byte,
        human_anchor=passage.human_anchor,
        quoted_text=passage.text,
        language=passage.language.code,
        temporal_answer="undetermined",
        recorded_at=recorded_at,
        work=work,
        edition=edition,
        rights_class=rights_class,  # type: ignore[arg-type]
    )
