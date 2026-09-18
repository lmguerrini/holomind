"""Pure corpus derivative assembly, content-addressed persistence, and quote-lint read-back.

The JSONL is deliberately clock-free; persistence is the only layer that adds a
server-recorded time to append-only artifact rows.  CAP-004 ``quote_lint`` is a
tolerant reading aid, not the exactness guard: ``read_back`` always performs
the byte-exact check as well.

In-memory ``derive_corpus`` output is not an authority artifact.  Only
ledger-bound ``persist_corpus_derivatives`` and persistence-bound
``passage_citation`` confer canonical-registry facts.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..domain.derived import DerivedArtifact
from ..domain.documentary import Citation
from ..domain.identity import derivation_key
from ..persistence.database import Database
from ..persistence.repositories import DerivedArtifactRepository
from ..provenance.blob import STORAGE_URI_PATTERN, BlobOffline, BlobReader
from ..provenance.quote_lint import QuoteLintResult, quote_lint
from .figures import FigureDerivative, figures
from .normalise import NormalisationConfig, NormalisedMaster, normalise_master, require_semver
from .persistence import ManifestationRegistryRepository, SourceRegistryRepository
from .registry import CanonicalRegistry, ManifestationRecord, SourceRecord
from .segment import (
    PassageDerivative,
    SegmentationRule,
    _refuse_path_shaped,
    declared_language,
    segment,
)
from .storage import DerivedStore, StorageUri


def _line(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode(
        "ascii"
    )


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
    tool_version: str = "1.0.0",
) -> CorpusDerivatives:
    """Build every derivative as a function only of bytes and stated configuration."""
    if not isinstance(source, SourceRecord) or not isinstance(manifestation, ManifestationRecord):
        raise TypeError("derive_corpus requires SourceRecord and ManifestationRecord")
    if not isinstance(config, NormalisationConfig):
        raise TypeError("derive_corpus requires a NormalisationConfig")
    _refuse_path_shaped(source.source_id, "source_id")
    _refuse_path_shaped(manifestation.manifestation_id, "manifestation_id")
    require_semver(config.version, "config.version")
    require_semver(tool_version)
    normalised = normalise_master(master_bytes, config)
    passages = segment(
        normalised,
        rule,
        source=source,
        manifestation=manifestation,
        tool_version=tool_version,
    )
    figure_rows = figures(manifestation)
    language = declared_language(source)
    page_range = passages[0].human_anchor.page if passages else None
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
        "page_range": page_range,
        "tool_version": tool_version,
        "language_fingerprint": language.fingerprint,
        "unidata_version": unicodedata.unidata_version,
        **authority_facts,
    }
    json_keys = {
        name: derivation_key(
            [normalised.source_sha256, normalised.normalised_sha256],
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
            "inputs": [normalised.source_sha256, normalised.normalised_sha256],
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
            "inputs": [normalised.source_sha256, normalised.normalised_sha256],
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
            "inputs": [normalised.source_sha256, normalised.normalised_sha256],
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


def _same_artifact(existing: DerivedArtifact, candidate: DerivedArtifact) -> bool:
    return all(
        getattr(existing, field) == getattr(candidate, field)
        for field in (
            "id",
            "parent_digests",
            "transform_kind",
            "transform_version",
            "derivation_key",
            "artifact_content_hash",
        )
    )


def _ledger_master(database: Database, source_id: str, manifestation_id: str) -> tuple[StorageUri, str]:
    with database.transaction() as cursor:
        cursor.execute(
            """
            select storage_uri, content_digest
            from distillation_event
            where source_id = %s
              and manifestation_id = %s
              and node_name = 'albedo_normalise'
              and kind = 'NODE_COMPLETED'
              and storage_uri is not null
            order by recorded_at desc, sequence desc, id desc
            limit 1
            """,
            (source_id, manifestation_id),
        )
        row = cursor.fetchone()
    if row is None or row[0] is None or row[1] is None:
        raise ValueError(f"no admitted normalised master is recorded for {source_id}/{manifestation_id}")
    return StorageUri.parse(str(row[0])), str(row[1])


def admitted_master(database: Database, source_id: str, manifestation_id: str) -> tuple[StorageUri, str]:
    """Public name for :func:`_ledger_master`: the ledger-bound normalised master's storage location and
    content digest, for callers outside this module that need to bind against the same lineage."""
    return _ledger_master(database, source_id, manifestation_id)


def persist_corpus_derivatives(
    *,
    database: Database,
    derived_store: DerivedStore,
    source_id: str,
    manifestation_id: str,
    config: NormalisationConfig,
    rule: SegmentationRule,
    tool_version: str = "1.0.0",
) -> PersistedCorpusDerivatives:
    """Re-derive from the ledger-bound normalised master, then persist atomically by key check."""
    if not isinstance(database, Database):
        raise TypeError("persist_corpus_derivatives requires a Database")
    registry = CanonicalRegistry(
        SourceRegistryRepository(database), ManifestationRegistryRepository(database)
    )
    repository = DerivedArtifactRepository(database)
    source, manifestation = registry.admission(source_id, manifestation_id)
    if manifestation.sha256 is None:
        raise ValueError("admitted manifestation requires a sha256 for derivative lineage")
    master_uri, ledger_digest = _ledger_master(database, source_id, manifestation_id)
    with derived_store.open(master_uri) as stream:
        master_bytes = stream.read()
    if hashlib.sha256(master_bytes).hexdigest() != ledger_digest:
        raise ValueError("ledger normalised master content_digest does not match stored bytes")
    derivatives = derive_corpus(
        master_bytes,
        source=source,
        manifestation=manifestation,
        config=config,
        rule=rule,
        tool_version=tool_version,
    )
    objects = (
        (
            "normalised-nfc.txt",
            derivatives.normalised.content,
            (manifestation.sha256, ledger_digest),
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
    candidates = tuple(
        (
            name,
            content,
            _artifact(
                content=content,
                parent_digests=parents,
                transform_kind=kind,
                version=derivatives.config_version,
                key=derivatives.derivation_keys[name],
            ),
        )
        for name, content, parents, kind in objects
    )
    existing_by_name: dict[str, DerivedArtifact | None] = {}
    for name, _, candidate in candidates:
        existing_rows = repository.rows_by_derivation_key(candidate.derivation_key)
        if len(existing_rows) > 1:
            raise ValueError(f"derivation key collision: {candidate.derivation_key}")
        existing = existing_rows[0] if existing_rows else None
        if existing is not None and not _same_artifact(existing, candidate):
            raise ValueError(f"derivation key collision: {candidate.derivation_key}")
        existing_by_name[name] = existing

    uris: dict[str, StorageUri] = {}
    records: list[DerivedArtifact] = []
    for name, content, candidate in candidates:
        uri = derived_store.put(content, name=name)
        uris[name] = uri
        existing = existing_by_name[name]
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
        if not 0 <= start < end:
            raise ValueError("MasterBlobReader requires 0 <= start < end")
        try:
            path = self._path(storage_uri)
            if end > path.stat().st_size:
                raise ValueError("MasterBlobReader end must not exceed the master length")
            with path.open("rb") as stream:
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


def read_back(passage: PassageDerivative, reader: BlobReader) -> QuoteLintResult:
    """Require both exact byte verification and CAP-004's tolerant reading check."""
    exact = verify_passage_bytes(passage, reader)
    if exact.status != "GREEN":
        return exact
    citation = Citation(
        id=hashlib.sha256(f"read-back:{passage.id}".encode()).hexdigest(),
        manifestation_id=passage.manifestation_id,
        content_digest=passage.content_digest,
        start_byte=passage.start_byte,
        end_byte=passage.end_byte,
        human_anchor=passage.human_anchor,
        quoted_text=passage.text,
        language=passage.language.code,
        temporal_answer="undetermined",
        recorded_at="1970-01-01T00:00:00Z",
        work="read-back",
        edition="read-back",
    )
    tolerant = quote_lint(citation, reader)
    return tolerant if tolerant.status != "GREEN" else exact


def passage_citation(
    passage: PassageDerivative,
    *,
    database: Database,
    recorded_at: str,
) -> Citation:
    """Build the CAP-004 citation whose range quote-lint resolves through the master reader."""
    if not isinstance(passage, PassageDerivative):
        raise TypeError("passage must be a PassageDerivative")
    if not isinstance(database, Database):
        raise TypeError("passage_citation requires a Database")
    registry = CanonicalRegistry(
        SourceRegistryRepository(database), ManifestationRegistryRepository(database)
    )
    repository = DerivedArtifactRepository(database)
    source, manifestation = registry.admission(passage.source_id, passage.manifestation_id)
    if passage.source_id != source.source_id or passage.manifestation_id != manifestation.manifestation_id:
        raise ValueError("passage ids do not match the canonical admission")
    if hashlib.sha256(passage.master).hexdigest() != passage.content_digest:
        raise ValueError("passage content_digest does not match the canonical admission")
    if manifestation.sha256 is None:
        raise ValueError("admitted manifestation requires a sha256 for citation provenance")
    _master_uri, ledger_digest = _ledger_master(database, passage.source_id, passage.manifestation_id)
    matching_artifacts = repository.find_by_content_hash("normalisation", passage.content_digest)
    if not any(
        artifact.parent_digests == (manifestation.sha256, ledger_digest) for artifact in matching_artifacts
    ):
        raise ValueError("passage master is not a persisted derivative of the admitted manifestation")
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
        licence_id=manifestation.licence_id,
        rights_statement=manifestation.rights_statement,
        rights_evidence=manifestation.rights_evidence,
    )
