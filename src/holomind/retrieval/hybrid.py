"""SQL-filtered lexical/vector retrieval and measured approximate-vector recall.

The lexical channel (``PostgresLexicalIndex``) is an exact GIN scan under the fixed ``simple``
text-search configuration. The vector channel (``PostgresVectorIndex``) is a post-filtered HNSW
candidate scan: it takes the ``hnsw.ef_search`` nearest rows overall, then applies the SQL filters
and re-limits to ``k`` -- so under a restrictive filter it may contribute fewer than ``k`` hits.
``search()`` composes both real ports over one database; ``search_with_ports`` is the same
composition over any ``LexicalIndexPort``/``VectorIndexPort``, the seam a fake port can stand in
for without a database.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping

from psycopg import Cursor
from pydantic import BaseModel, ConfigDict, Field

from ..persistence.database import Database
from .embeddings import EmbeddingBackend
from .index import _vector_literal
from .ports import LexicalIndexPort, RetrievalFilters, SeedHit, VectorIndexPort

_RRF_K = 60
_HNSW_EF_SEARCH = 100
_HNSW_INDEX_NAME = "passage_index_embedding_hnsw_idx"
_CANDIDATE_COLUMNS = (
    "passage_id, manifestation_id, source_id, content_digest, start_byte, end_byte, derivation_key, "
    "index_fingerprint, language, tier, rights_class, public_export_allowed"
)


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


def _validated_query(query: str) -> str:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be non-empty text")
    return query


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


def _vector_candidate_sql(columns: str, where: str) -> str:
    """The vector channel's post-filtered HNSW candidate scan, shared by ``search()`` and
    ``recall_at_k``'s approximate branch: the ``hnsw.ef_search`` nearest rows overall, materialized
    once, then filtered and re-limited to ``k``."""
    return f"""
    with candidates as materialized (
      select {columns}, embedding OPERATOR(public.<=>) %s::public.vector as distance
      from passage_index
      order by embedding OPERATOR(public.<=>) %s::public.vector asc, passage_id asc
      limit %s
    )
    select {columns}, distance from candidates where {where}
    order by distance asc, passage_id asc limit %s
    """


def _exact_vector_sql(columns: str, where: str) -> str:
    """The exact-scan counterpart to :func:`_vector_candidate_sql`, used only by ``recall_at_k``
    under ``enable_indexscan``/``enable_bitmapscan`` off."""
    return f"""
    select {columns}, embedding OPERATOR(public.<=>) %s::public.vector as distance
    from passage_index where {where}
    order by distance asc, passage_id asc limit %s
    """


def _candidate_hit(
    row: tuple[object, ...], *, lexical_rank: float | None, vector_rank: float | None
) -> SeedHit:
    score = sum(1.0 / (_RRF_K + rank) for rank in (lexical_rank, vector_rank) if rank is not None)
    return SeedHit(
        passage_id=str(row[0]),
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


class PostgresLexicalIndex:
    """The real ``LexicalIndexPort`` seam: an exact GIN scan over the shared SQL filters."""

    def __init__(self, database: Database, backend: EmbeddingBackend) -> None:
        self._database = database
        self._backend = backend

    def index(self, passages: tuple[Mapping[str, object], ...]) -> None:
        raise NotImplementedError("indexing is build_index's ledger-bound responsibility, not this port's")

    def search(self, query: str, filters: RetrievalFilters | None, k: int) -> tuple[SeedHit, ...]:
        _validated_k(k)
        _validated_query(query)
        where, values = _where(filters, self._backend.fingerprint)
        with self._database.transaction() as cursor:
            cursor.execute(
                f"""
                select {_CANDIDATE_COLUMNS}, ts_rank_cd(tsv, plainto_tsquery('simple', %s)) as score
                from passage_index where {where} and tsv @@ plainto_tsquery('simple', %s)
                order by score desc, passage_id asc limit %s
                """,
                [query, *values, query, k],
            )
            rows = cursor.fetchall()
        return tuple(
            _candidate_hit(row, lexical_rank=float(rank), vector_rank=None) for rank, row in enumerate(rows, start=1)
        )


class PostgresVectorIndex:
    """The real ``VectorIndexPort`` seam: a post-filtered HNSW candidate scan over the shared SQL."""

    def __init__(self, database: Database, backend: EmbeddingBackend) -> None:
        self._database = database
        self._backend = backend

    def index(self, passages: tuple[Mapping[str, object], ...]) -> None:
        raise NotImplementedError("indexing is build_index's ledger-bound responsibility, not this port's")

    def search(self, query: str, filters: RetrievalFilters | None, k: int) -> tuple[SeedHit, ...]:
        _validated_k(k)
        _validated_query(query)
        (vector,) = self._backend.embed((query,))
        if len(vector) != self._backend.dimension:
            raise ValueError("embedding backend returned a vector outside its declared dimension")
        where, values = _where(filters, self._backend.fingerprint)
        vector_literal = _vector_literal(vector)
        with self._database.transaction() as cursor:
            cursor.execute(f"set local hnsw.ef_search = {_HNSW_EF_SEARCH}")
            cursor.execute("set local enable_seqscan = off")
            cursor.execute(
                _vector_candidate_sql(_CANDIDATE_COLUMNS, where),
                [vector_literal, vector_literal, _HNSW_EF_SEARCH, *values, k],
            )
            rows = cursor.fetchall()
        return tuple(
            _candidate_hit(row, lexical_rank=None, vector_rank=float(rank)) for rank, row in enumerate(rows, start=1)
        )


def _fuse(lexical_hits: tuple[SeedHit, ...], vector_hits: tuple[SeedHit, ...], k: int) -> tuple[SeedHit, ...]:
    """Reciprocal-rank-fuse two already-ranked channels, keyed by ``derivation_key`` (unique per
    row per fingerprint, unlike ``passage_id`` which two rows can share) -- ties broken by
    ``passage_id`` then ``derivation_key``."""
    ranks: dict[str, list[float | None]] = {}
    rows: dict[str, SeedHit] = {}
    for hit in lexical_hits:
        rows[hit.derivation_key] = hit
        ranks.setdefault(hit.derivation_key, [None, None])[0] = hit.lexical_rank
    for hit in vector_hits:
        rows[hit.derivation_key] = hit
        ranks.setdefault(hit.derivation_key, [None, None])[1] = hit.vector_rank
    fused: list[SeedHit] = []
    for key, (lexical_rank, vector_rank) in ranks.items():
        score = sum(1.0 / (_RRF_K + rank) for rank in (lexical_rank, vector_rank) if rank is not None)
        fused.append(
            rows[key].model_copy(update={"lexical_rank": lexical_rank, "vector_rank": vector_rank, "fused_score": score})
        )
    return tuple(sorted(fused, key=lambda hit: (-hit.fused_score, hit.passage_id, hit.derivation_key))[:k])


def search_with_ports(
    lexical_port: LexicalIndexPort,
    vector_port: VectorIndexPort,
    query: str,
    filters: RetrievalFilters | None,
    k: int,
) -> tuple[SeedHit, ...]:
    """Compose any lexical and vector port by reciprocal-rank fusion -- the seam a fake port
    proves without a database."""
    _validated_k(k)
    _validated_query(query)
    return _fuse(lexical_port.search(query, filters, k), vector_port.search(query, filters, k), k)


def search(
    database: Database,
    query: str,
    *,
    backend: EmbeddingBackend,
    filters: RetrievalFilters | None = None,
    k: int = 10,
) -> tuple[SeedHit, ...]:
    """Fuse SQL-filtered lexical and HNSW candidates using deterministic reciprocal-rank fusion."""
    return search_with_ports(
        PostgresLexicalIndex(database, backend), PostgresVectorIndex(database, backend), query, filters, k
    )


def _plan_nodes(node: Mapping[str, object]) -> Iterator[Mapping[str, object]]:
    yield node
    for child in node.get("Plans") or ():
        yield from _plan_nodes(child)


def _table_scan_node(nodes: Iterable[Mapping[str, object]]) -> Mapping[str, object] | None:
    for node in nodes:
        if node.get("Relation Name") == "passage_index":
            return node
    return None


def _hnsw_reloptions(cursor: Cursor) -> dict[str, str]:
    cursor.execute("select reloptions from pg_class where relname = %s", (_HNSW_INDEX_NAME,))
    row = cursor.fetchone()
    if row is None or row[0] is None:
        raise ValueError("recall measurement invalid: no reloptions are recorded for the HNSW index")
    return dict(option.split("=", 1) for option in row[0])


def _verify_approximate_plan(cursor: Cursor, statement: str, params: list[object]) -> dict[str, object]:
    cursor.execute("explain (format json) " + statement, params)
    (plan,) = cursor.fetchone()
    nodes = tuple(_plan_nodes(plan[0]["Plan"]))
    if any(node.get("Node Type") == "Seq Scan" for node in nodes):
        raise ValueError("recall measurement invalid: the approximate plan used a sequential scan")
    scan = _table_scan_node(nodes)
    if scan is None or scan.get("Node Type") != "Index Scan" or scan.get("Index Name") != _HNSW_INDEX_NAME:
        raise ValueError("recall measurement invalid: the approximate plan did not use the HNSW index")
    return {
        "node": scan["Node Type"],
        "index": scan["Index Name"],
        "candidates": _HNSW_EF_SEARCH,
        "enable_seqscan": False,
    }


def _verify_exact_plan(cursor: Cursor, statement: str, params: list[object]) -> dict[str, object]:
    cursor.execute("explain (format json) " + statement, params)
    (plan,) = cursor.fetchone()
    nodes = tuple(_plan_nodes(plan[0]["Plan"]))
    if any(
        node.get("Node Type") in ("Index Scan", "Index Only Scan", "Bitmap Heap Scan", "Bitmap Index Scan")
        for node in nodes
    ):
        raise ValueError("recall measurement invalid: the exact plan used an index or bitmap scan")
    scan = _table_scan_node(nodes)
    if scan is None:
        raise ValueError("recall measurement invalid: the exact plan never scanned passage_index")
    return {"node": scan["Node Type"], "enable_indexscan": False, "enable_bitmapscan": False}


def recall_at_k(
    database: Database,
    queries: Iterable[str],
    *,
    backend: EmbeddingBackend,
    k: int = 10,
) -> RecallRecord:
    """Measure HNSW vector recall against an exact scan; no quality floor is inferred.

    Both branches run the same statements ``search()``'s vector channel and the exact scan use, and
    each run's ``explain (format json)`` plan is checked before the measurement is trusted: the
    approximate plan must show an Index Scan on ``passage_index_embedding_hnsw_idx`` and no
    sequential scan; the exact plan must show no index or bitmap scan. Either violation raises
    rather than reporting an exact-vs-exact comparison as HNSW-vs-exact.
    """
    _validated_k(k)
    where, values = _where(None, backend.fingerprint)
    approximate_sql = _vector_candidate_sql(_CANDIDATE_COLUMNS, where)
    exact_sql = _exact_vector_sql(_CANDIDATE_COLUMNS, where)
    measurements: list[RecallQuery] = []
    approximate_conditions: dict[str, object] = {}
    exact_conditions: dict[str, object] = {}
    for query in queries:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("recall queries must be non-empty text")
        (vector,) = backend.embed((query,))
        vector_literal = _vector_literal(vector)
        with database.transaction() as cursor:
            cursor.execute(f"set local hnsw.ef_search = {_HNSW_EF_SEARCH}")
            cursor.execute("set local enable_seqscan = off")
            approximate_params = [vector_literal, vector_literal, _HNSW_EF_SEARCH, *values, k]
            approximate_conditions = _verify_approximate_plan(cursor, approximate_sql, approximate_params)
            cursor.execute(approximate_sql, approximate_params)
            approximate = tuple(str(row[0]) for row in cursor.fetchall())
        with database.transaction() as cursor:
            cursor.execute("set local enable_indexscan = off")
            cursor.execute("set local enable_bitmapscan = off")
            exact_params = [vector_literal, *values, k]
            exact_conditions = _verify_exact_plan(cursor, exact_sql, exact_params)
            cursor.execute(exact_sql, exact_params)
            exact = tuple(str(row[0]) for row in cursor.fetchall())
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
        reloptions = _hnsw_reloptions(cursor)
    return RecallRecord(
        mean_recall=mean,
        per_query=tuple(measurements),
        conditions={
            "k": k,
            "hnsw.ef_search": _HNSW_EF_SEARCH,
            "hnsw.m": int(reloptions["m"]),
            "hnsw.ef_construction": int(reloptions["ef_construction"]),
            "rows": int(rows),
            "dimension": backend.dimension,
            "index_fingerprint": backend.fingerprint,
            "approximate": approximate_conditions,
            "exact": exact_conditions,
        },
    )
