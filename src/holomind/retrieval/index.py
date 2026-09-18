"""Build the append-only hybrid index from ledger-bound passage derivatives."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from ..corpus.derivatives import admitted_master, verify_passage_bytes
from ..corpus.persistence import ManifestationRegistryRepository, SourceRegistryRepository
from ..corpus.registry import CanonicalRegistry, ManifestationRecord, SourceRecord
from ..corpus.segment import PassageDerivative
from ..corpus.storage import DerivedStore, StorageUri
from ..persistence.database import Database
from ..persistence.repositories import DerivedArtifactRepository
from ..provenance.blob import BlobReader
from .embeddings import EmbeddingBackend

_BATCH_SIZE = 64
_HNSW_PARAMETERS = {"m": 16, "ef_construction": 64, "distance": "cosine"}


class IndexBuild(BaseModel):
    """One immutable index-build ledger entry for a backend and corpus revision."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: str
    index_fingerprint: str
    corpus_revision_digest: str
    row_count: int = Field(ge=0)
    parameters: dict[str, object]
    recorded_at: str


def _vector_literal(vector: tuple[float, ...]) -> str:
    return "[" + ",".join(format(value, ".17g") for value in vector) + "]"


def _build_id(fingerprint: str, revision: str) -> str:
    return hashlib.sha256(f"index-build|{fingerprint}|{revision}".encode("ascii")).hexdigest()


def _row_id(derivation_key: str, fingerprint: str) -> str:
    return hashlib.sha256(f"passage-index|{derivation_key}|{fingerprint}".encode("ascii")).hexdigest()


def _revision_digest(keys: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(sorted(keys)).encode("ascii")).hexdigest()


def _recorded_at(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class PassageIndexRepository:
    """Persistence adapter for append-only index rows; retrieval depends on persistence, never reverse."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def insert(
        self,
        *,
        passage: Mapping[str, object],
        tier: str,
        rights_class: str,
        public_export_allowed: bool,
        fingerprint: str,
        embedding: tuple[float, ...],
    ) -> bool:
        derivation_key = str(passage["derivation_key"])
        record = {
            "human_anchor": passage.get("human_anchor"),
            "extraction_revision": passage.get("extraction_revision"),
        }
        with self._database.transaction() as cursor:
            cursor.execute(
                """
                insert into passage_index (
                  id, passage_id, derivation_key, manifestation_id, source_id, content_digest,
                  start_byte, end_byte, language, tier, rights_class, public_export_allowed,
                  tsv, embedding, index_fingerprint, record
                ) values (
                  %(id)s, %(passage_id)s, %(derivation_key)s, %(manifestation_id)s, %(source_id)s,
                  %(content_digest)s, %(start_byte)s, %(end_byte)s, %(language)s, %(tier)s,
                  %(rights_class)s, %(public_export_allowed)s, to_tsvector('simple', %(text)s),
                  %(embedding)s::public.vector, %(index_fingerprint)s, %(record)s
                ) on conflict (derivation_key, index_fingerprint) do nothing
                """,
                {
                    "id": _row_id(derivation_key, fingerprint),
                    "passage_id": str(passage["id"]),
                    "derivation_key": derivation_key,
                    "manifestation_id": str(passage["manifestation_id"]),
                    "source_id": str(passage["source_id"]),
                    "content_digest": str(passage["content_digest"]),
                    "start_byte": int(passage["start_byte"]),
                    "end_byte": int(passage["end_byte"]),
                    "language": str(_language_code(passage["language"])),
                    "tier": tier,
                    "rights_class": rights_class,
                    "public_export_allowed": public_export_allowed,
                    "text": str(passage["text"]),
                    "embedding": _vector_literal(embedding),
                    "index_fingerprint": fingerprint,
                    "record": Jsonb(record),
                },
            )
            return cursor.rowcount == 1


class IndexBuildRepository:
    """Append-only build ledger with idempotent lookup by backend and corpus digest."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def get(self, fingerprint: str, revision: str) -> IndexBuild | None:
        with self._database.transaction() as cursor:
            cursor.execute(
                """
                select id, index_fingerprint, corpus_revision_digest, row_count, parameters, recorded_at
                from index_build where index_fingerprint = %s and corpus_revision_digest = %s
                """,
                (fingerprint, revision),
            )
            row = cursor.fetchone()
        return _build_from_row(row) if row is not None else None

    def insert_or_get(self, fingerprint: str, revision: str, row_count: int, parameters: dict[str, object]) -> IndexBuild:
        existing = self.get(fingerprint, revision)
        if existing is not None:
            return existing
        payload = {"index_fingerprint": fingerprint, "corpus_revision_digest": revision, "row_count": row_count}
        with self._database.transaction() as cursor:
            cursor.execute(
                """
                insert into index_build (
                  id, index_fingerprint, corpus_revision_digest, row_count, parameters, record
                ) values (%s, %s, %s, %s, %s, %s)
                on conflict (index_fingerprint, corpus_revision_digest) do nothing
                returning id, index_fingerprint, corpus_revision_digest, row_count, parameters, recorded_at
                """,
                (_build_id(fingerprint, revision), fingerprint, revision, row_count, Jsonb(parameters), Jsonb(payload)),
            )
            row = cursor.fetchone()
        if row is not None:
            return _build_from_row(row)
        concurrent = self.get(fingerprint, revision)
        if concurrent is None:  # pragma: no cover - the unique conflict guarantees a committed row.
            raise RuntimeError("index build conflict did not yield a ledger row")
        return concurrent


def _build_from_row(row: tuple[object, ...]) -> IndexBuild:
    return IndexBuild.model_validate(
        {
            "id": str(row[0]),
            "index_fingerprint": str(row[1]),
            "corpus_revision_digest": str(row[2]),
            "row_count": int(row[3]),
            "parameters": dict(row[4]),
            "recorded_at": _recorded_at(row[5]),
        }
    )


def _language_code(value: object) -> str:
    if not isinstance(value, Mapping):
        raise TypeError("passage language must be a persisted language record")
    code = value.get("code")
    if not isinstance(code, str):
        raise TypeError("passage language record has no code")
    return code


_PASSAGE_FIELDS = frozenset(
    (
        "id",
        "source_id",
        "manifestation_id",
        "extraction_revision",
        "content_digest",
        "start_byte",
        "end_byte",
        "human_anchor",
        "language",
        "text",
        "derivation_key",
    )
)


def _verify_admitted_bytes(passage: Mapping[str, object], reader: BlobReader) -> None:
    """Independently prove the persisted row still reproduces the admitted master bytes.

    ``PassageDerivative.model_construct`` shapes the persisted row into the type
    ``verify_passage_bytes`` requires without re-deriving trust from the row's own
    fields (there is no ``master`` to validate against here); the reader alone,
    resolving the manifestation's admitted content_digest, decides GREEN or RED.
    """
    derivative = PassageDerivative.model_construct(
        id=str(passage["id"]),
        source_id=str(passage["source_id"]),
        manifestation_id=str(passage["manifestation_id"]),
        extraction_revision=str(passage["extraction_revision"]),
        content_digest=str(passage["content_digest"]),
        start_byte=int(passage["start_byte"]),
        end_byte=int(passage["end_byte"]),
        human_anchor=passage.get("human_anchor"),
        language=passage["language"],
        aliases=tuple(passage.get("aliases", ())),
        text=str(passage["text"]),
        derivation_key=str(passage["derivation_key"]),
        master=b"",
    )
    result = verify_passage_bytes(derivative, reader)
    if result.status != "GREEN":
        raise ValueError(
            f"passage {derivative.id} failed byte verification: {result.status} ({result.detail})"
        )


def _normalised_digest(
    repository: DerivedArtifactRepository,
    *,
    source_id: str,
    manifestation_id: str,
    manifestation_sha256: str,
    ledger_digest: str,
) -> str:
    """Resolve the normalised content digest the admission's normalisation artifact records.

    The normalisation artifact is the one written by ``persist_corpus_derivatives`` with parent
    digests ``(manifestation.sha256, ledger_digest)``; its own content hash, not the ledger digest,
    is what the segmentation artifact was actually persisted against. Two admissions with
    byte-identical masters carry the same parent digests (their own derivation keys still differ, since
    those fold in each admission's own source and manifestation id, so both are genuinely persisted),
    so more than one row can legitimately match the same pair; only distinct content hashes among the
    matches are a genuine ambiguity.
    """
    parents = (manifestation_sha256, ledger_digest)
    matches = tuple(
        artifact
        for artifact in repository.normalisation_artifacts()
        if artifact.parent_digests == parents
    )
    distinct_digests = {artifact.artifact_content_hash for artifact in matches}
    if len(distinct_digests) > 1:
        raise ValueError(f"multiple normalisation artifacts match {source_id}/{manifestation_id}")
    if not distinct_digests:
        raise ValueError(f"no normalisation artifact is recorded for {source_id}/{manifestation_id}")
    (digest,) = distinct_digests
    return digest


def _passages_for_admission(
    repository: DerivedArtifactRepository,
    derived_store: DerivedStore,
    *,
    source_id: str,
    manifestation_id: str,
    master_digest: str,
) -> tuple[Mapping[str, object], ...]:
    """Find one persisted passages artifact by its admitted JSONL provenance, not a disk path.

    ``master_digest`` names the digest a segmentation artifact's ``parent_digests`` must equal --
    the caller resolves which digest that is (the normalised digest of the admission's bound
    normalisation artifact), this function only matches against it.
    """
    matches: list[tuple[Mapping[str, object], ...]] = []
    for artifact in repository.segmentation_artifacts():
        if artifact.parent_digests != (master_digest,):
            continue
        uri = StorageUri.format("derived", artifact.artifact_content_hash, "passages.jsonl")
        try:
            with derived_store.open(uri) as stream:
                rows = tuple(json.loads(line) for line in stream.read().splitlines() if line)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            raise ValueError(
                f"a segmentation artifact for {source_id}/{manifestation_id} could not be read or parsed: {error}"
            ) from error
        if not rows or not all(isinstance(row, Mapping) and _PASSAGE_FIELDS <= set(row) for row in rows):
            continue
        if all(
            row["source_id"] == source_id
            and row["manifestation_id"] == manifestation_id
            and row["content_digest"] == master_digest
            for row in rows
        ):
            matches.append(rows)
    if len(matches) > 1:
        raise ValueError(f"multiple persisted passages artifacts match {source_id}/{manifestation_id}")
    if not matches:
        raise ValueError(f"no persisted passages artifact is recorded for {source_id}/{manifestation_id}")
    return matches[0]


def _admitted_passages(
    repository: DerivedArtifactRepository,
    derived_store: DerivedStore,
    database: Database,
    *,
    source: SourceRecord,
    manifestation: ManifestationRecord,
) -> tuple[Mapping[str, object], ...]:
    """Resolve one admission's persisted passages through its full normalisation lineage.

    The one path every caller must share: an admitted sha256, the ledger master digest, the
    normalisation artifact bound to both, and the segmentation artifact persisted against that
    normalisation artifact's own content digest -- never the ledger digest directly.
    """
    if manifestation.sha256 is None:
        raise ValueError("admitted manifestation requires a sha256 for derivative lineage")
    _uri, ledger_digest = admitted_master(database, source.source_id, manifestation.manifestation_id)
    normalised_digest = _normalised_digest(
        repository,
        source_id=source.source_id,
        manifestation_id=manifestation.manifestation_id,
        manifestation_sha256=manifestation.sha256,
        ledger_digest=ledger_digest,
    )
    return _passages_for_admission(
        repository,
        derived_store,
        source_id=source.source_id,
        manifestation_id=manifestation.manifestation_id,
        master_digest=normalised_digest,
    )


def build_index(
    database: Database,
    derived_store: DerivedStore,
    backend: EmbeddingBackend,
    *,
    manifestation_ids: tuple[str, ...],
    reader: BlobReader,
) -> IndexBuild:
    """Append admitted passages for ``backend`` and return its idempotent build ledger row.

    ``reader`` resolves the admitted master bytes independently of the persisted passages
    artifact: every selected passage must reproduce its byte range there (GREEN) before it is
    ever embedded or inserted, so a shifted or otherwise wrong locator refuses the whole build.
    """
    if backend.dimension != 384:
        raise ValueError("the passage index requires 384-dimensional embeddings")
    sources = SourceRegistryRepository(database)
    manifestations = ManifestationRegistryRepository(database)
    registry = CanonicalRegistry(sources, manifestations)
    artifacts = DerivedArtifactRepository(database)
    selected: list[tuple[Mapping[str, object], str, str, bool]] = []
    for manifestation_id in sorted(set(manifestation_ids)):
        stored = manifestations.get(manifestation_id)
        if stored is None:
            raise ValueError(f"manifestation is not admitted in the canonical registry: {manifestation_id}")
        source, manifestation = registry.admission(stored.source_id, manifestation_id)
        for passage in _admitted_passages(
            artifacts, derived_store, database, source=source, manifestation=manifestation
        ):
            _verify_admitted_bytes(passage, reader)
            selected.append((passage, source.tier, manifestation.rights_class, manifestation.public_export_allowed))
    selected.sort(key=lambda item: str(item[0]["derivation_key"]))
    passage_repository = PassageIndexRepository(database)
    inserted = 0
    for offset in range(0, len(selected), _BATCH_SIZE):
        batch = selected[offset : offset + _BATCH_SIZE]
        vectors = backend.embed(tuple(str(item[0]["text"]) for item in batch))
        if len(vectors) != len(batch) or any(len(vector) != backend.dimension for vector in vectors):
            raise ValueError("embedding backend returned a vector count or dimension outside its contract")
        for (passage, tier, rights_class, export_allowed), vector in zip(batch, vectors, strict=True):
            inserted += passage_repository.insert(
                passage=passage,
                tier=tier,
                rights_class=rights_class,
                public_export_allowed=export_allowed,
                fingerprint=backend.fingerprint,
                embedding=vector,
            )
    revision = _revision_digest(str(item[0]["derivation_key"]) for item in selected)
    parameters: dict[str, object] = {
        "backend_fingerprint": backend.fingerprint,
        "dimension": backend.dimension,
        "batch_size": _BATCH_SIZE,
        "hnsw": _HNSW_PARAMETERS,
        "selected_passages": len(selected),
        "inserted_rows": inserted,
    }
    return IndexBuildRepository(database).insert_or_get(backend.fingerprint, revision, len(selected), parameters)
