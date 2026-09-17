"""Pure corpus derivative assembly, content-addressed persistence, and quote-lint read-back.

The JSONL is deliberately clock-free; persistence is the only layer that adds a
server-recorded time to append-only artifact rows.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..domain.derived import DerivedArtifact
from ..domain.documentary import Citation
from ..domain.identity import derivation_key
from ..persistence.repositories import DerivedArtifactRepository
from ..provenance.blob import STORAGE_URI_PATTERN, BlobOffline, BlobReader
from ..provenance.quote_lint import QuoteLintResult
from .figures import FigureDerivative, figures
from .normalise import NormalisationConfig, NormalisedMaster, normalise_master
from .registry import CanonicalRegistry, ManifestationRecord, SourceRecord
from .segment import PassageDerivative, SegmentationRule, declared_language, segment
from .storage import DerivedStore, StorageUri


def _line(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode(
        "ascii"
    )


_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _require_logical_identifier(value: str, field: str) -> None:
    if (
        not value
        or value.startswith(("/", "~", "\\"))
        or "/" in value
        or "\\" in value
        or value.lower().startswith("file:")
    ):
        raise ValueError(f"{field} must not be path-shaped")


def _require_tool_version(value: str) -> None:
    if not isinstance(value, str) or _SEMVER.fullmatch(value) is None:
        raise ValueError("tool_version must match major.minor.patch")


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
    tool_version: str
    source_id: str
    manifestation_id: str
    rights_class: str
    public_export_allowed: bool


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
    _require_logical_identifier(source.source_id, "source_id")
    _require_logical_identifier(manifestation.manifestation_id, "manifestation_id")
    _require_tool_version(tool_version)
    normalised = normalise_master(master_bytes, config)
    passages = segment(
        normalised,
        rule,
        source=source,
        manifestation=manifestation,
        page_range=page_range,
        tool_version=tool_version,
    )
    figure_rows = figures(manifestation)
    language = declared_language(source)
    admitted_page_range = (
        f"{manifestation.page_anchor_start}..{manifestation.page_anchor_end}"
        if rule == "page_anchored_blocks_v1"
        and manifestation.page_anchor_start
        and manifestation.page_anchor_end
        else page_range
    )
    authority_facts = {
        "source_id": source.source_id,
        "manifestation_id": manifestation.manifestation_id,
        "rights_class": manifestation.rights_class,
        "public_export_allowed": manifestation.public_export_allowed,
    }
    master_key = derivation_key(
        [normalised.source_sha256],
        "normalisation",
        tool_version,
        {
            **config.model_dump(mode="python"),
            **authority_facts,
            "tool_version": tool_version,
            "unidata_version": unicodedata.unidata_version,
        },
    )
    segmentation_parameters = {
        **config.model_dump(mode="python"),
        "config_fingerprint": config.fingerprint,
        "rule": rule,
        "page_range": admitted_page_range,
        "tool_version": tool_version,
        "language_fingerprint": language.fingerprint,
        **authority_facts,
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
            "transforms": list(normalised.transforms),
            "unidata_version": unicodedata.unidata_version,
            "parameters": {
                **config.model_dump(mode="json"),
                "transforms": list(normalised.transforms),
                "unidata_version": unicodedata.unidata_version,
            },
            **authority_facts,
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
            **authority_facts,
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
            **authority_facts,
        },
        {
            "derivation_key": json_keys["provenance.jsonl"],
            "inputs": [normalised.normalised_sha256],
            "output": None,
            "self_describing": True,
            "name": "provenance.jsonl",
            "transform_kind": "segmentation",
            "transform_version": config.version,
            "tool_version": tool_version,
            "parameters": segmentation_parameters,
            **authority_facts,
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
        tool_version=tool_version,
        source_id=source.source_id,
        manifestation_id=manifestation.manifestation_id,
        rights_class=manifestation.rights_class,
        public_export_allowed=manifestation.public_export_allowed,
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
    registry: CanonicalRegistry,
    derived_store: DerivedStore,
    repository: DerivedArtifactRepository,
) -> PersistedCorpusDerivatives:
    """Write immutable objects and insert each artifact only when its key is new."""
    if not isinstance(derivatives, CorpusDerivatives):
        raise TypeError("derivatives must be a CorpusDerivatives")
    if not isinstance(registry, CanonicalRegistry):
        raise TypeError("persist_corpus_derivatives requires a CanonicalRegistry")
    source, manifestation = registry.admission(derivatives.source_id, derivatives.manifestation_id)
    if (
        derivatives.source_id != source.source_id
        or derivatives.manifestation_id != manifestation.manifestation_id
        or derivatives.rights_class != manifestation.rights_class
        or derivatives.public_export_allowed != manifestation.public_export_allowed
    ):
        raise ValueError("derivatives identity or rights facts differ from canonical admission")
    if manifestation.sha256 is None:
        raise ValueError("admitted manifestation requires a sha256 for derivative lineage")
    objects = (
        (
            "normalised-nfc.txt",
            derivatives.normalised.content,
            (manifestation.sha256, derivatives.normalised.source_sha256),
            "normalisation",
        ),
        (
            "passages.jsonl",
            derivatives.passages_jsonl,
            (derivatives.normalised.normalised_sha256,),
            "segmentation",
        ),
        (
            "figures.jsonl",
            derivatives.figures_jsonl,
            (derivatives.normalised.normalised_sha256,),
            "segmentation",
        ),
        (
            "provenance.jsonl",
            derivatives.provenance_jsonl,
            (derivatives.normalised.normalised_sha256,),
            "segmentation",
        ),
    )
    uris: dict[str, StorageUri] = {}
    records: list[DerivedArtifact] = []
    for name, content, parents, kind in objects:
        candidate = _artifact(
            content=content,
            parent_digests=parents,
            transform_kind=kind,
            version=derivatives.config_version,
            key=derivatives.derivation_keys[name],
        )
        existing = repository.find_by_derivation_key(candidate.derivation_key)
        if existing is not None and existing.artifact_content_hash != candidate.artifact_content_hash:
            raise ValueError(f"derivation key collision: {candidate.derivation_key}")
        uri = derived_store.put(content, name=name)
        uris[name] = uri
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
        try:
            root = self._root.resolve()
        except OSError as error:
            reason = error.strerror or type(error).__name__
            raise BlobOffline(f"could not resolve {storage_uri!r}: {reason}") from None
        for storage_class in ("derived", "raw"):
            candidate = self._root / storage_class / digest
            try:
                resolved = candidate.resolve()
                if not resolved.is_relative_to(root):
                    raise ValueError(f"refusing a blob path that escapes the data root: {storage_uri!r}")
                if resolved.is_file():
                    return resolved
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


def verify_passage_bytes(passage: PassageDerivative, reader: BlobReader) -> QuoteLintResult:
    """Verify the quoted range byte-for-byte, without quote-lint's tolerant normalisation."""
    if not isinstance(passage, PassageDerivative):
        raise TypeError("passage must be a PassageDerivative")
    storage_uri = f"holomind://manifestation/{passage.content_digest}"
    try:
        actual_digest = reader.digest(storage_uri)
    except BlobOffline as error:
        return QuoteLintResult(status="SOURCE_BLOB_OFFLINE", detail=str(error))
    if actual_digest != passage.content_digest:
        return QuoteLintResult(status="RED", detail="stored digest does not match passage content_digest")
    try:
        actual = reader.read(storage_uri, passage.start_byte, passage.end_byte)
    except BlobOffline as error:
        return QuoteLintResult(status="SOURCE_BLOB_OFFLINE", detail=str(error))
    if actual != passage.text.encode("utf-8"):
        return QuoteLintResult(status="RED", detail="cited bytes do not exactly match passage text")
    return QuoteLintResult(status="GREEN", detail="digest and exact passage bytes match")


def passage_citation(
    passage: PassageDerivative,
    *,
    source: SourceRecord,
    manifestation: ManifestationRecord,
    recorded_at: str,
) -> Citation:
    """Build the CAP-004 citation whose range quote-lint resolves through the master reader."""
    if not isinstance(passage, PassageDerivative):
        raise TypeError("passage must be a PassageDerivative")
    if not isinstance(source, SourceRecord) or not isinstance(manifestation, ManifestationRecord):
        raise TypeError("passage_citation requires SourceRecord and ManifestationRecord")
    if passage.manifestation_id != manifestation.manifestation_id:
        raise ValueError("passage manifestation_id does not match the citation manifestation")
    if source.work is None or source.edition is None:
        raise ValueError("citation requires source work and edition")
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
        work=source.work,
        edition=source.edition,
        rights_class=manifestation.rights_class,
        public_export_allowed=manifestation.public_export_allowed,
    )
