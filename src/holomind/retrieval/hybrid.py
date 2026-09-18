"""SQL-filtered lexical/vector retrieval and measured approximate-vector recall."""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, Field

from ..persistence.database import Database
from .embeddings import EmbeddingBackend
from .index import _vector_literal
from .ports import RetrievalFilters, SeedHit

_RRF_K = 60
_HNSW_EF_SEARCH = 100


class RecallQuery(BaseModel):
    """The measured overlap of one approximate vector result with its exact counterpart."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    query: str
    recall_at_k: float = Field(ge=0.0, le=1.0)
    approximate_passage_ids: tuple[str, ...]
    exact_passage_ids: tuple[str, ...]


class RecallRecord(BaseModel):
    """A recall measurement with the database conditions needed to interpret it."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    mean_recall: float = Field(ge=0.0, le=1.0)
    per_query: tuple[RecallQuery, ...]
    conditions: dict[str, object]


def _validated_k(k: int) -> int:
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= 100:
        raise ValueError("k must be an integer in [1, 100]")
    return k


def _where(filters: RetrievalFilters | None, fingerprint: str) -> tuple[str, list[object]]:
    clauses = ["index_fingerprint = %s"]
    values: list[object] = [fingerprint]
    if filters is None:
        return " and ".join(clauses), values
    for column, values_for_column in (
        ("source_id", filters.source_id),
        ("manifestation_id", filters.manifestation_id),
        ("language", filters.language),
        ("tier", filters.tier),
        ("rights_class", filters.rights_class),
    ):
        if values_for_column:
            clauses.append(f"{column} = any(%s)")
            values.append(list(values_for_column))
    if filters.public_export_allowed is not None:
        clauses.append("public_export_allowed = %s")
        values.append(filters.public_export_allowed)
    return " and ".join(clauses), values


def _candidates(
    database: Database,
    query: str,
    vector: tuple[float, ...],
    fingerprint: str,
    filters: RetrievalFilters | None,
    k: int,
) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    where, values = _where(filters, fingerprint)
    columns = (
        "passage_id, manifestation_id, source_id, content_digest, start_byte, end_byte, derivation_key, "
        "index_fingerprint"
    )
    with database.transaction() as cursor:
        cursor.execute(
            f"""
            select {columns}, ts_rank_cd(tsv, plainto_tsquery('simple', %s)) as score
            from passage_index where {where} and tsv @@ plainto_tsquery('simple', %s)
            order by score desc, passage_id asc limit %s
            """,
            [query, *values, query, k],
        )
        lexical = cursor.fetchall()
        cursor.execute(
            f"""
            select {columns}, embedding OPERATOR(public.<=>) %s::public.vector as distance
            from passage_index where {where}
            order by distance asc, passage_id asc limit %s
            """,
            [_vector_literal(vector), *values, k],
        )
        vector_rows = cursor.fetchall()
    return lexical, vector_rows


def search(
    database: Database,
    query: str,
    *,
    backend: EmbeddingBackend,
    filters: RetrievalFilters | None = None,
    k: int = 10,
) -> tuple[SeedHit, ...]:
    """Fuse SQL-filtered lexical and HNSW candidates using deterministic reciprocal-rank fusion."""
    _validated_k(k)
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be non-empty text")
    (vector,) = backend.embed((query,))
    if len(vector) != backend.dimension:
        raise ValueError("embedding backend returned a vector outside its declared dimension")
    lexical, vector_rows = _candidates(database, query, vector, backend.fingerprint, filters, k)
    rows: dict[str, tuple[object, ...]] = {}
    ranks: dict[str, list[float | None]] = {}
    for rank, row in enumerate(lexical, start=1):
        passage_id = str(row[0])
        rows[passage_id] = row
        ranks.setdefault(passage_id, [None, None])[0] = float(rank)
    for rank, row in enumerate(vector_rows, start=1):
        passage_id = str(row[0])
        rows[passage_id] = row
        ranks.setdefault(passage_id, [None, None])[1] = float(rank)
    fused: list[SeedHit] = []
    for passage_id, (lexical_rank, vector_rank) in ranks.items():
        row = rows[passage_id]
        score = sum(1.0 / (_RRF_K + rank) for rank in (lexical_rank, vector_rank) if rank is not None)
        fused.append(
            SeedHit(
                passage_id=passage_id,
                manifestation_id=str(row[1]),
                source_id=str(row[2]),
                content_digest=str(row[3]),
                start_byte=int(row[4]),
                end_byte=int(row[5]),
                derivation_key=str(row[6]),
                lexical_rank=lexical_rank,
                vector_rank=vector_rank,
                fused_score=score,
                index_fingerprint=str(row[7]),
            )
        )
    return tuple(sorted(fused, key=lambda hit: (-hit.fused_score, hit.passage_id))[:k])


def _vector_passages(
    database: Database,
    vector: tuple[float, ...],
    fingerprint: str,
    k: int,
    *,
    exact: bool,
) -> tuple[str, ...]:
    with database.transaction() as cursor:
        if exact:
            cursor.execute("set local enable_indexscan = off")
            cursor.execute("set local enable_bitmapscan = off")
        else:
            cursor.execute(f"set local hnsw.ef_search = {_HNSW_EF_SEARCH}")
        cursor.execute(
            """
            select passage_id from passage_index where index_fingerprint = %s
            order by embedding OPERATOR(public.<=>) %s::public.vector asc, passage_id asc limit %s
            """,
            (fingerprint, _vector_literal(vector), k),
        )
        return tuple(str(row[0]) for row in cursor.fetchall())


def recall_at_k(
    database: Database,
    queries: Iterable[str],
    *,
    backend: EmbeddingBackend,
    k: int = 10,
) -> RecallRecord:
    """Measure HNSW vector recall against an exact scan; no quality floor is inferred."""
    _validated_k(k)
    measurements: list[RecallQuery] = []
    for query in queries:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("recall queries must be non-empty text")
        (vector,) = backend.embed((query,))
        approximate = _vector_passages(database, vector, backend.fingerprint, k, exact=False)
        exact = _vector_passages(database, vector, backend.fingerprint, k, exact=True)
        recall = len(set(approximate) & set(exact)) / len(exact) if exact else 1.0
        measurements.append(
            RecallQuery(
                query=query,
                recall_at_k=recall,
                approximate_passage_ids=approximate,
                exact_passage_ids=exact,
            )
        )
    mean = sum(item.recall_at_k for item in measurements) / len(measurements) if measurements else 0.0
    with database.transaction() as cursor:
        cursor.execute("select count(*) from passage_index where index_fingerprint = %s", (backend.fingerprint,))
        (rows,) = cursor.fetchone()
    return RecallRecord(
        mean_recall=mean,
        per_query=tuple(measurements),
        conditions={
            "k": k,
            "hnsw.ef_search": _HNSW_EF_SEARCH,
            "hnsw.m": 16,
            "hnsw.ef_construction": 64,
            "rows": int(rows),
            "dimension": backend.dimension,
            "index_fingerprint": backend.fingerprint,
            "exact": {"enable_indexscan": False, "enable_bitmapscan": False},
        },
    )
