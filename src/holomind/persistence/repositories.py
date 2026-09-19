"""Repositories mapping ``holomind.domain`` records to append-only rows and back.

Every canonical row carries its own ``supersedes`` column; ``insert`` writes a fresh lineage and
``supersede`` writes a new row pointing at the one it corrects, so ``history`` can always answer with the
whole lineage without the old row ever having been touched. From any entry id, ``history`` walks up to
the lineage's root and then collects every row descending from that root -- not only the ones descending
from the entry id itself -- so a branched lineage answers the same rows from any entry point, in
breadth-first order from the root: the root, then each of its direct successors ordered by
``recorded_at, id``, then their successors, level by level. Both walks stop on a cycle and report it
rather than looping.

A reference a repository writes without a foreign key behind it -- an assertion's evidence citation ids
and its provenance's distillation run, a citation's manifestation and translation segment, a
manifestation's edition, an outbox event's source record -- is checked inside the writing transaction,
before the insert, against the rows the store holds, and refused by name when any is absent
(``_refuse_absent``). Storage is append-only, so a row that exists at write time exists for ever: the
check inside the transaction is the whole guarantee, and a reader never meets a reference the writer
did not see stored.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from psycopg import Cursor
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from ..domain._base import CanonicalRecord
from ..domain.derived import DerivedArtifact, ProjectionEvent
from ..domain.documentary import Citation, DigitalManifestation
from ..domain.epistemic import Assertion, Configuration, ReviewDecision
from ..domain.identity import mint_id
from .database import Database

# CYCLE ... USING path stops each recursive walk the first time it revisits an id and flags that row, so
# a lineage that loops (two rows naming each other, which the foreign key alone admits when both arrive
# in one multi-row insert) terminates and is reported instead of recursing without end.
_LINEAGE_SQL = """
with recursive up(id, supersedes) as (
  select id, supersedes from {table} where id = %(id)s
  union all
  select t.id, t.supersedes from {table} t join up on t.id = up.supersedes
) cycle id set is_cycle using path,
down(id, depth) as (
  select id, 0 from up where supersedes is null
  union all
  select t.id, down.depth + 1 from {table} t join down on t.supersedes = down.id
) cycle id set is_cycle using path
select id, null::int as depth, is_cycle, 'up' as walk from up
union all
select id, depth, is_cycle, 'down' as walk from down
"""

_LINEAGE_ROWS_SQL = """
select t.* from {table} t
join unnest(%(ids)s::text[], %(depths)s::int[]) as lineage(id, depth) on lineage.id = t.id
order by lineage.depth asc, t.recorded_at asc, t.id asc
"""


def _instant(value: str) -> datetime | None:
    """Parse a domain ``IsoDateOrDatetime`` string into an aware instant for the derived timestamptz
    column, or ``None`` when the value has no real calendar instant to widen to (a BCE calendar value).
    The verbatim domain string is never lost when this returns ``None``: it is what the repository's own
    ``_text`` column persists, and what a read-back reconstructs the record from -- this instant is only
    ever a derived value for range queries, not the record."""
    if value.startswith(("-", "0000")):
        # Astronomical year numbering: "0000" (and "0000-01", "0000-...") is 1 BCE, the same as the
        # leading-"-" case above -- and datetime.MINYEAR is 1, so Python cannot represent it at all.
        return None
    if "T" in value:
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        return datetime.fromisoformat(candidate)
    if len(value) == 10:
        return datetime.fromisoformat(value + "T00:00:00+00:00")
    if len(value) == 7:
        return datetime.fromisoformat(value + "-01T00:00:00+00:00")
    if len(value) == 4:
        return datetime.fromisoformat(value + "-01-01T00:00:00+00:00")
    raise ValueError(f"{value!r} is not a supported iso date or datetime for persistence")


def _rfc3339(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _refuse_nul(record: CanonicalRecord) -> None:
    """A text column cannot hold U+0000: PostgreSQL refuses it with a bare DataError at write time, while
    the domain's identifier pattern admits it (nothing in the pinned contracts excludes it). Refuse it here,
    by name, before any SQL, wherever it sits in the record."""

    def _walk(value: object, path: str) -> None:
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError(
                    f"{path} carries a NUL character (U+0000), which the store cannot hold in text"
                )
        elif isinstance(value, dict):
            for key, inner in value.items():
                _walk(inner, f"{path}.{key}")
        elif isinstance(value, (list, tuple)):
            for index, inner in enumerate(value):
                _walk(inner, f"{path}[{index}]")

    _walk(record.model_dump(mode="json"), type(record).__name__)


# Every table of the superseding record set — the tables an outbox event's source_id may name, since the
# event carries no table of its own (it records the projection of "the record named by source_id"); the
# outbox is a member too, so a projection may be derived from an earlier projection event.
_CANONICAL_RECORD_TABLES: tuple[str, ...] = (
    "work",
    "author",
    "tradition",
    "edition",
    "digital_manifestation",
    "passage_revision",
    "translation_segment_revision",
    "citation",
    "assertion",
    "configuration",
    "review_decision",
    "specification_record",
    "corpus_revision",
    "distillation_run",
    "derived_artifact",
    "projection_event",
    "source_record",
    "manifestation_record",
)


def _refuse_absent(
    cursor: Cursor,
    referrer: str,
    referrer_id: str,
    tables: Sequence[str],
    ids: Sequence[str],
    verb: str,
    noun: str,
) -> None:
    """Refuse, by name, every id in ``ids`` that no row of ``tables`` carries -- run on the writing
    transaction's own cursor, before the referrer's insert. The rows are append-only, so a reference
    stored now is stored for ever; nothing after this check can remove what it saw."""
    if not ids:
        return
    lookup = " union ".join(f"select id from {table} where id = any(%(ids)s)" for table in tables)
    cursor.execute(lookup, {"ids": list(ids)})
    stored = {row[0] for row in cursor.fetchall()}
    absent = [id for id in ids if id not in stored]
    if absent:
        raise ValueError(
            f"{referrer} {referrer_id} {verb} {len(absent)} {noun}(s) absent from the store: "
            + ", ".join(absent)
        )


class _AppendOnlyRepository[T: CanonicalRecord]:
    table: str
    record_type: type[T]

    def __init__(self, db: Database) -> None:
        self._db = db

    def _build(self, record: T | None, fields: dict[str, object]) -> T:
        if record is None:
            fields.setdefault("id", mint_id())
            return self.record_type(**fields)
        if fields:
            raise TypeError("pass either a record or fields, not both")
        return record

    def insert(self, record: T | None = None, **fields: object) -> T:
        """Insert a new lineage. An absent ``id`` is minted fresh, never derived from content."""
        built = self._build(record, fields)
        _refuse_nul(built)
        if getattr(built, "supersedes", None) is not None:
            raise ValueError(
                "insert() cannot persist a record whose own supersedes field is set; use supersede()"
            )
        persisted_at = self._write(built, supersedes=None)
        return self._stamp(built, persisted_at)

    def supersede(self, old_id: str, record: T | None = None, **fields: object) -> T:
        """Insert a new row that corrects ``old_id``; the old row is never touched. A record whose own
        id is ``old_id`` is refused here, before any SQL: only a record type that carries ``supersedes``
        refuses that shape in the domain, and ``old_id`` is not visible to the domain at all."""
        built = self._build(record, fields)
        _refuse_nul(built)
        if "\x00" in old_id:
            raise ValueError("old_id carries a NUL character (U+0000), which the store cannot hold in text")
        if old_id == built.id:
            raise ValueError(f"a record cannot supersede itself: {built.id}")
        domain_supersedes = getattr(built, "supersedes", None)
        if domain_supersedes is not None and domain_supersedes != old_id:
            raise ValueError("record.supersedes does not match old_id passed to supersede()")
        persisted_at = self._write(built, supersedes=old_id)
        return self._stamp(built, persisted_at, supersedes=old_id)

    def _stamp(self, record: T, persisted_at: datetime, supersedes: str | None = None) -> T:
        """A row's ``recorded_at`` is the store's own clock at the insert, not the caller's value, and
        its ``supersedes`` column is the one ``supersede()`` was called with; a record type that carries
        either field is stamped with the value the insert actually produced, the same way an absent
        ``id`` is minted rather than accepted from the caller."""
        fields = type(record).model_fields
        update: dict[str, object] = {}
        if "recorded_at" in fields:
            update["recorded_at"] = _rfc3339(persisted_at)
        if supersedes is not None and "supersedes" in fields:
            update["supersedes"] = supersedes
        return record.model_copy(update=update) if update else record

    def get(self, id: str) -> T | None:
        with self._db.transaction() as cursor:
            cursor.execute(f"select * from {self.table} where id = %s", (id,))
            row = cursor.fetchone()
            if row is None:
                return None
            columns = [column.name for column in cursor.description]
        return self._from_row(dict(zip(columns, row, strict=True)))

    def history(self, id: str) -> tuple[T, ...]:
        """The whole lineage containing ``id`` in breadth-first order from its root: the root, then
        every direct successor of the root ordered by ``recorded_at, id``, then their successors, level
        by level -- so an unbranched chain reads oldest first. Within a level ``recorded_at`` orders the
        rows and ``id`` breaks a tie (two rows stamped the same ``clock_timestamp()``) deterministically,
        not by insertion order: a UUIDv7 id is time-ordered at millisecond granularity only. Empty when
        no row carries ``id``. ``ValueError`` when the lineage contains a cycle."""
        with self._db.transaction() as cursor:
            cursor.execute(_LINEAGE_SQL.format(table=self.table), {"id": id})
            walk = cursor.fetchall()
            if any(is_cycle for _id, _depth, is_cycle, _walk in walk):
                visited = [row_id for row_id, _depth, _is_cycle, direction in walk if direction == "up"]
                raise ValueError(
                    f"supersession lineage contains a cycle: {self.table} rows {' -> '.join(visited)}"
                )
            levels = [(row_id, depth) for row_id, depth, _is_cycle, direction in walk if direction == "down"]
            if not levels:
                return ()
            cursor.execute(
                _LINEAGE_ROWS_SQL.format(table=self.table),
                {"ids": [row_id for row_id, _depth in levels], "depths": [depth for _id, depth in levels]},
            )
            columns = [column.name for column in cursor.description]
            rows = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        return tuple(self._from_row(row) for row in rows)

    def _write(self, record: T, supersedes: str | None) -> datetime:
        raise NotImplementedError

    def _from_row(self, row: Mapping[str, object]) -> T:
        raise NotImplementedError


class CitationRepository(_AppendOnlyRepository[Citation]):
    """A citation names a CDM digital manifestation or an admitted registry manifestation."""

    table = "citation"
    record_type = Citation

    def _write(self, record: Citation, supersedes: str | None) -> datetime:
        payload = record.model_dump(mode="json")
        with self._db.transaction() as cursor:
            _refuse_absent(
                cursor,
                "citation",
                record.id,
                ("digital_manifestation", "manifestation_record"),
                [record.manifestation_id],
                "names",
                "manifestation",
            )
            # A citation naming a registry manifestation (as opposed to a CDM digital_manifestation, whose
            # semantics are unchanged) is bound to that manifestation's own facts here, at the write
            # itself: an approval path that skipped this check could otherwise mint a citation with
            # invented public rights, or one still pointing at a manifestation a later admission retired.
            cursor.execute(
                "select record, source_id from manifestation_record where id = %s", (record.manifestation_id,)
            )
            manifestation_row = cursor.fetchone()
            if manifestation_row is not None:
                cursor.execute(
                    "select exists(select 1 from manifestation_record where supersedes = %s)",
                    (record.manifestation_id,),
                )
                if cursor.fetchone()[0]:
                    raise ValueError("citation names a retired manifestation")
                manifestation_record = manifestation_row[0]
                if not isinstance(manifestation_record, Mapping):
                    raise TypeError("manifestation_record row has no object record")
                for field in (
                    "rights_class",
                    "public_export_allowed",
                    "licence_id",
                    "rights_statement",
                    "rights_evidence",
                ):
                    if getattr(record, field) != manifestation_record.get(field):
                        raise ValueError(f"citation {field} differs from admitted manifestation")
                # ``work``/``edition`` name the owning source_record, not the manifestation itself: a
                # citation naming a registry manifestation is bound to its source's own bibliographic
                # facts the same way it is bound to the manifestation's rights facts above, so a false
                # attribution on otherwise genuine, admitted bytes cannot enter the store.
                cursor.execute("select record from source_record where id = %s", (manifestation_row[1],))
                source_row = cursor.fetchone()
                source_record = source_row[0] if source_row is not None else {}
                if not isinstance(source_record, Mapping):
                    raise TypeError("source_record row has no object record")
                for field in ("work", "edition"):
                    if getattr(record, field) != source_record.get(field):
                        raise ValueError(f"citation {field} differs from admitted source")
            if record.translation_segment_id is not None:
                _refuse_absent(
                    cursor,
                    "citation",
                    record.id,
                    ("translation_segment_revision",),
                    [record.translation_segment_id],
                    "names",
                    "translation segment",
                )
            cursor.execute(
                """
                insert into citation (
                  id, supersedes, valid_from, valid_to, valid_from_text, valid_to_text, temporal_answer,
                  manifestation_id, content_digest, start_byte, end_byte, human_anchor, quoted_text,
                  language, translation_segment_id, work, edition, rights_class, public_export_allowed,
                  licence_id, rights_statement, rights_evidence, aliases
                ) values (
                  %(id)s, %(supersedes)s, %(valid_from)s, %(valid_to)s, %(valid_from_text)s,
                  %(valid_to_text)s, %(temporal_answer)s, %(manifestation_id)s, %(content_digest)s,
                  %(start_byte)s, %(end_byte)s, %(human_anchor)s, %(quoted_text)s, %(language)s,
                  %(translation_segment_id)s, %(work)s, %(edition)s, %(rights_class)s,
                  %(public_export_allowed)s, %(licence_id)s, %(rights_statement)s, %(rights_evidence)s,
                  %(aliases)s
                )
                returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "valid_from": _instant(record.valid_from) if record.valid_from else None,
                    "valid_to": _instant(record.valid_to) if record.valid_to else None,
                    "valid_from_text": record.valid_from,
                    "valid_to_text": record.valid_to,
                    "temporal_answer": record.temporal_answer,
                    "manifestation_id": record.manifestation_id,
                    "content_digest": record.content_digest,
                    "start_byte": record.start_byte,
                    "end_byte": record.end_byte,
                    "human_anchor": Jsonb(payload["human_anchor"]) if record.human_anchor else None,
                    "quoted_text": record.quoted_text,
                    "language": record.language,
                    "translation_segment_id": record.translation_segment_id,
                    "work": record.work,
                    "edition": record.edition,
                    "rights_class": record.rights_class,
                    "public_export_allowed": record.public_export_allowed,
                    "licence_id": record.licence_id,
                    "rights_statement": record.rights_statement,
                    "rights_evidence": record.rights_evidence,
                    "aliases": Jsonb(list(record.aliases)),
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> Citation:
        # A JSON-shaped payload read back from storage is validated in JSON mode, the same rule ADR-001
        # states for any import boundary: a real array is accepted where a record declares a tuple, at
        # every nesting level, rather than requiring the caller to rebuild tuples and submodels by hand.
        return Citation.model_validate(
            {
                "id": str(row["id"]),
                "manifestation_id": str(row["manifestation_id"]),
                "content_digest": row["content_digest"],
                "start_byte": row["start_byte"],
                "end_byte": row["end_byte"],
                "human_anchor": row["human_anchor"],
                "quoted_text": row["quoted_text"],
                "language": row["language"],
                "translation_segment_id": (
                    str(row["translation_segment_id"]) if row["translation_segment_id"] else None
                ),
                "valid_from": row["valid_from_text"],
                "valid_to": row["valid_to_text"],
                "temporal_answer": row["temporal_answer"],
                "recorded_at": _rfc3339(row["recorded_at"]),
                "work": row["work"],
                "edition": row["edition"],
                "rights_class": row["rights_class"],
                "public_export_allowed": row["public_export_allowed"],
                "licence_id": row["licence_id"],
                "rights_statement": row["rights_statement"],
                "rights_evidence": row["rights_evidence"],
                "aliases": row["aliases"] or [],
            },
            strict=False,
        )


class DerivedArtifactRepository(_AppendOnlyRepository[DerivedArtifact]):
    """Append-only storage for reproducible derivative facts keyed by derivation key."""

    table = "derived_artifact"
    record_type = DerivedArtifact

    def _write(self, record: DerivedArtifact, supersedes: str | None) -> datetime:
        with self._db.transaction() as cursor:
            cursor.execute(
                """
                insert into derived_artifact (id, supersedes, record)
                values (%(id)s, %(supersedes)s, %(record)s)
                returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "record": Jsonb(record.model_dump(mode="json")),
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> DerivedArtifact:
        record = row["record"]
        if not isinstance(record, Mapping):
            raise TypeError("derived_artifact row has no object record")
        return DerivedArtifact.model_validate(record, strict=False)

    def find_by_derivation_key(self, key: str) -> DerivedArtifact | None:
        rows = self.rows_by_derivation_key(key)
        return rows[0] if rows else None

    def rows_by_derivation_key(self, key: str) -> tuple[DerivedArtifact, ...]:
        """Return every append-only row for ``key``, in deterministic row order."""
        with self._db.transaction() as cursor:
            cursor.execute(
                "select record from derived_artifact where record ->> 'derivation_key' = %s "
                "order by recorded_at asc, id asc",
                (key,),
            )
            rows = cursor.fetchall()
        artifacts: list[DerivedArtifact] = []
        for (record,) in rows:
            if not isinstance(record, Mapping):
                raise TypeError("derived_artifact row has no object record")
            artifacts.append(DerivedArtifact.model_validate(record, strict=False))
        return tuple(artifacts)

    def find_by_content_hash(self, transform_kind: str, content_hash: str) -> tuple[DerivedArtifact, ...]:
        """Return every persisted artifact of ``transform_kind`` with ``content_hash``."""
        with self._db.transaction() as cursor:
            cursor.execute(
                "select record from derived_artifact "
                "where record ->> 'transform_kind' = %s and record ->> 'artifact_content_hash' = %s "
                "order by recorded_at asc, id asc",
                (transform_kind, content_hash),
            )
            rows = cursor.fetchall()
        artifacts: list[DerivedArtifact] = []
        for (record,) in rows:
            if not isinstance(record, Mapping):
                raise TypeError("derived_artifact row has no object record")
            artifacts.append(DerivedArtifact.model_validate(record, strict=False))
        return tuple(artifacts)

    def segmentation_artifacts(self) -> tuple[DerivedArtifact, ...]:
        """Return persisted segmentation artifacts in ledger order.

        Hybrid retrieval indexing uses this bounded ledger view to locate a ``passages.jsonl``
        object by its embedded admitted provenance, never by a filesystem path.
        """
        with self._db.transaction() as cursor:
            cursor.execute(
                "select record from derived_artifact where record ->> 'transform_kind' = 'segmentation' "
                "order by recorded_at asc, id asc"
            )
            rows = cursor.fetchall()
        return tuple(
            DerivedArtifact.model_validate(record, strict=False)
            for (record,) in rows
            if isinstance(record, Mapping)
        )

    def normalisation_artifacts(self) -> tuple[DerivedArtifact, ...]:
        """Return persisted normalisation artifacts in ledger order.

        Hybrid retrieval indexing uses this bounded ledger view to locate the normalised master an
        admitted manifestation's segmentation artifact descends from, never by a filesystem path.
        """
        with self._db.transaction() as cursor:
            cursor.execute(
                "select record from derived_artifact where record ->> 'transform_kind' = 'normalisation' "
                "order by recorded_at asc, id asc"
            )
            rows = cursor.fetchall()
        return tuple(
            DerivedArtifact.model_validate(record, strict=False)
            for (record,) in rows
            if isinstance(record, Mapping)
        )


class ManifestationRepository(_AppendOnlyRepository[DigitalManifestation]):
    table = "digital_manifestation"
    record_type = DigitalManifestation

    def _write(self, record: DigitalManifestation, supersedes: str | None) -> datetime:
        with self._db.transaction() as cursor:
            _refuse_absent(
                cursor, "manifestation", record.id, ("edition",), [record.edition_id], "names", "edition"
            )
            cursor.execute(
                """
                insert into digital_manifestation (
                  id, supersedes, edition_id, sha256, storage_uri, availability, rights_statement,
                  rights_evidence, public_export_allowed, rights_class, licence_id, format, aliases
                ) values (
                  %(id)s, %(supersedes)s, %(edition_id)s, %(sha256)s, %(storage_uri)s,
                  %(availability)s, %(rights_statement)s, %(rights_evidence)s,
                  %(public_export_allowed)s, %(rights_class)s, %(licence_id)s, %(format)s, %(aliases)s
                )
                returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "edition_id": record.edition_id,
                    "sha256": record.sha256,
                    "storage_uri": record.storage_uri,
                    "availability": record.availability,
                    "rights_statement": record.rights_statement,
                    "rights_evidence": record.rights_evidence,
                    "public_export_allowed": record.public_export_allowed,
                    "rights_class": record.rights_class,
                    "licence_id": record.licence_id,
                    "format": record.format,
                    "aliases": Jsonb(list(record.aliases)),
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> DigitalManifestation:
        return DigitalManifestation.model_validate(
            {
                "id": str(row["id"]),
                "edition_id": str(row["edition_id"]),
                "sha256": row["sha256"],
                "storage_uri": row["storage_uri"],
                "availability": row["availability"],
                "rights_statement": row["rights_statement"],
                "rights_evidence": row["rights_evidence"],
                "public_export_allowed": row["public_export_allowed"],
                "rights_class": row["rights_class"],
                "licence_id": row["licence_id"],
                "format": row["format"],
                "aliases": row["aliases"] or [],
            },
            strict=False,
        )


class AssertionRepository(_AppendOnlyRepository[Assertion]):
    """An assertion's evidence is persisted by reference alone: ``evidence`` stores the array of citation
    ids a caller's ``Assertion`` carries, never a copy of the citation content itself. ``_write`` checks
    every id against the citations the store already holds before the insert, and ``_from_row`` reads
    each citation back from its own stored row -- the citation rows are the authoritative content, and a
    caller's embedded citation is never re-persisted alongside the assertion that cites it."""

    table = "assertion"
    record_type = Assertion

    def __init__(self, db: Database, citations: CitationRepository) -> None:
        super().__init__(db)
        self._citations = citations

    def _write(self, record: Assertion, supersedes: str | None) -> datetime:
        payload = record.model_dump(mode="json")
        evidence_ids = [citation["id"] for citation in payload["evidence"]]
        with self._db.transaction() as cursor:
            if record.status == "approved":
                reviewer = record.provenance.reviewer_id
                if reviewer is None:
                    raise ValueError("approved assertion requires an accepted review decision naming its candidate and reviewer")
                cursor.execute(
                    """select exists(select 1 from review_decision
                       where record->>'candidate_id' = %s
                         and record->>'decision' = 'accepted'
                         and record->>'reviewer_id' = %s)""",
                    (record.id, reviewer),
                )
                if not cursor.fetchone()[0]:
                    raise ValueError("approved assertion requires an accepted review decision naming its candidate and reviewer")
                # Only a transaction that has run every one of ``review.approve``'s own checks -- the sole
                # place that sets this transaction-local setting -- may write an approved row; a caller
                # composing repositories directly, or in a later transaction, finds it gone (it vanishes at
                # commit or rollback, and nothing else in the product sets it).
                cursor.execute("select current_setting('holomind.review_verified', true)")
                (context,) = cursor.fetchone()
                if context != record.id:
                    raise ValueError("approved assertion requires an active review approval")
                cursor.execute("select disposition, record from assertion_candidate where id = %s", (record.id,))
                candidate_row = cursor.fetchone()
                if candidate_row is None or not isinstance(candidate_row[1], Mapping):
                    raise ValueError("approved assertion must match its validated candidate")
                disposition, candidate_record = candidate_row
                # A refused, unproposed or later-altered candidate can then not be promoted by composing
                # repositories directly: the stored candidate's own validated shape must equal the
                # assertion being written, field for field, compared as JSON so a nested reordering does
                # not fool it -- every field the candidate declares, not only a subset of them.
                if disposition != "proposed" or candidate_record.get("refusals"):
                    raise ValueError("approved assertion must match its validated candidate")
                matched_fields = (
                    "statement", "predicate", "participants", "claim_type", "reading_layer",
                    "grounding_mode", "axes", "noetic_facet", "temporal", "interpretation_boundary",
                    "visibility", "rights_class", "public_export_allowed",
                )
                candidate_evidence = candidate_record.get("evidence")
                candidate_evidence_ids = (
                    [item.get("id") for item in candidate_evidence if isinstance(item, Mapping)]
                    if isinstance(candidate_evidence, list)
                    else None
                )
                candidate_evidence_by_id = (
                    {item.get("id"): item for item in candidate_evidence if isinstance(item, Mapping)}
                    if isinstance(candidate_evidence, list)
                    else {}
                )
                _excluded_citation_fields = {"recorded_at", "supersedes"}
                evidence_matches = json.dumps(candidate_evidence_ids) == json.dumps(evidence_ids) and all(
                    {key: value for key, value in citation.items() if key not in _excluded_citation_fields}
                    == {
                        key: value
                        for key, value in candidate_evidence_by_id.get(citation.get("id"), {}).items()
                        if key not in _excluded_citation_fields
                    }
                    for citation in payload["evidence"]
                )
                matches = evidence_matches and all(
                    json.dumps(candidate_record.get(field), sort_keys=True)
                    == json.dumps(payload.get(field), sort_keys=True)
                    for field in matched_fields
                )
                if not matches:
                    raise ValueError("approved assertion must match its validated candidate")
            # The evidence column is an array of citation ids with no foreign key behind it; the read
            # side (_from_row) refuses an id with no stored row, so the write side must never admit one.
            _refuse_absent(cursor, "assertion", record.id, ("citation",), evidence_ids, "cites", "citation")
            if record.provenance.distillation_run_id is not None:
                _refuse_absent(
                    cursor,
                    "assertion",
                    record.id,
                    ("distillation_run",),
                    [record.provenance.distillation_run_id],
                    "names",
                    "distillation run",
                )
            cursor.execute(
                """
                insert into assertion (
                  id, supersedes, valid_from, valid_to, valid_from_text, valid_to_text, temporal_answer,
                  statement, predicate, participants, claim_type, reading_layer, grounding_mode, axes,
                  noetic_facet, evidence, provenance, status, interpretation_boundary, visibility,
                  rights_class, public_export_allowed, aliases
                ) values (
                  %(id)s, %(supersedes)s, %(valid_from)s, %(valid_to)s, %(valid_from_text)s,
                  %(valid_to_text)s, %(temporal_answer)s, %(statement)s, %(predicate)s,
                  %(participants)s, %(claim_type)s, %(reading_layer)s, %(grounding_mode)s, %(axes)s,
                  %(noetic_facet)s, %(evidence)s, %(provenance)s, %(status)s,
                  %(interpretation_boundary)s, %(visibility)s, %(rights_class)s,
                  %(public_export_allowed)s, %(aliases)s
                )
                returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "valid_from": _instant(record.temporal.valid_from)
                    if record.temporal.valid_from
                    else None,
                    "valid_to": _instant(record.temporal.valid_to) if record.temporal.valid_to else None,
                    "valid_from_text": record.temporal.valid_from,
                    "valid_to_text": record.temporal.valid_to,
                    "temporal_answer": record.temporal.temporal_answer,
                    "statement": record.statement,
                    "predicate": Jsonb(payload["predicate"]),
                    "participants": Jsonb(payload["participants"]),
                    "claim_type": record.claim_type,
                    "reading_layer": record.reading_layer,
                    "grounding_mode": record.grounding_mode,
                    "axes": Jsonb(payload["axes"]),
                    "noetic_facet": record.noetic_facet,
                    "evidence": Jsonb(evidence_ids),
                    "provenance": Jsonb(payload["provenance"]),
                    "status": record.status,
                    "interpretation_boundary": record.interpretation_boundary,
                    "visibility": record.visibility,
                    "rights_class": record.rights_class,
                    "public_export_allowed": record.public_export_allowed,
                    "aliases": Jsonb(list(record.aliases)),
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> Assertion:
        evidence_ids = row["evidence"] or []
        evidence = [self._citations.get(citation_id) for citation_id in evidence_ids]
        if any(citation is None for citation in evidence):
            raise ValueError("assertion references a citation id with no stored row")
        # See CitationRepository._from_row: JSON-mode validation, the ADR-001 import-boundary rule.
        return Assertion.model_validate(
            {
                "id": str(row["id"]),
                "statement": row["statement"],
                "predicate": row["predicate"],
                "participants": row["participants"],
                "claim_type": row["claim_type"],
                "reading_layer": row["reading_layer"],
                "grounding_mode": row["grounding_mode"],
                "axes": row["axes"],
                "noetic_facet": row["noetic_facet"],
                "evidence": evidence,
                "provenance": row["provenance"],
                "temporal": {
                    "valid_from": row["valid_from_text"],
                    "valid_to": row["valid_to_text"],
                    "temporal_answer": row["temporal_answer"],
                },
                "recorded_at": _rfc3339(row["recorded_at"]),
                "status": row["status"],
                "interpretation_boundary": row["interpretation_boundary"],
                "visibility": row["visibility"],
                "rights_class": row["rights_class"],
                "public_export_allowed": row["public_export_allowed"],
                "aliases": row["aliases"] or [],
                "supersedes": str(row["supersedes"]) if row["supersedes"] else None,
            },
            strict=False,
        )


class ReviewDecisionRepository(_AppendOnlyRepository[ReviewDecision]):
    """Store human review records in the pre-existing canonical ``review_decision`` ledger."""

    table = "review_decision"
    record_type = ReviewDecision

    def _write(self, record: ReviewDecision, supersedes: str | None) -> datetime:
        with self._db.transaction() as cursor:
            _refuse_absent(
                cursor,
                "review decision",
                record.id,
                ("assertion_candidate",),
                [record.candidate_id],
                "names",
                "candidate",
            )
            cursor.execute(
                """
                insert into review_decision (
                  id, supersedes, valid_from, valid_to, valid_from_text, valid_to_text, temporal_answer, record
                ) values (
                  %(id)s, %(supersedes)s, %(valid_from)s, %(valid_to)s, %(valid_from_text)s,
                  %(valid_to_text)s, %(temporal_answer)s, %(record)s
                ) returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "valid_from": _instant(record.temporal.valid_from)
                    if record.temporal.valid_from
                    else None,
                    "valid_to": _instant(record.temporal.valid_to) if record.temporal.valid_to else None,
                    "valid_from_text": record.temporal.valid_from,
                    "valid_to_text": record.temporal.valid_to,
                    "temporal_answer": record.temporal.temporal_answer,
                    "record": Jsonb(record.model_dump(mode="json")),
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> ReviewDecision:
        record = row["record"]
        if not isinstance(record, Mapping):
            raise TypeError("review_decision row has no object record")
        payload = dict(record)
        payload["recorded_at"] = _rfc3339(row["recorded_at"])
        return ReviewDecision.model_validate(payload, strict=False)


class ConfigurationRepository(_AppendOnlyRepository[Configuration]):
    """Store ordered configurations in the canonical append-only ledger."""

    table = "configuration"
    record_type = Configuration

    def _write(self, record: Configuration, supersedes: str | None) -> datetime:
        with self._db.transaction() as cursor:
            _refuse_absent(
                cursor,
                "configuration",
                record.id,
                ("citation",),
                [citation.id for citation in record.evidence],
                "cites",
                "citation",
            )
            # A configuration embeds its own copy of each citation it cites; the store already refuses an
            # id no citation row holds (above), and here refuses one whose embedded content differs from
            # the row stored under that id -- a configuration can otherwise carry a different digest,
            # quote, range or rights fact under a citation id a reader would trust as the reviewed one.
            citations = CitationRepository(self._db)
            for citation in record.evidence:
                stored_citation = citations.get(citation.id)
                if stored_citation is not None and stored_citation.model_dump(
                    mode="json", exclude={"recorded_at", "supersedes"}
                ) != citation.model_dump(mode="json", exclude={"recorded_at", "supersedes"}):
                    raise ValueError("configuration citation differs from its stored row")
            cursor.execute(
                """
                insert into configuration (
                  id, supersedes, valid_from, valid_to, valid_from_text, valid_to_text, temporal_answer, record
                ) values (
                  %(id)s, %(supersedes)s, %(valid_from)s, %(valid_to)s, %(valid_from_text)s,
                  %(valid_to_text)s, %(temporal_answer)s, %(record)s
                ) returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "valid_from": _instant(record.temporal.valid_from)
                    if record.temporal.valid_from
                    else None,
                    "valid_to": _instant(record.temporal.valid_to) if record.temporal.valid_to else None,
                    "valid_from_text": record.temporal.valid_from,
                    "valid_to_text": record.temporal.valid_to,
                    "temporal_answer": record.temporal.temporal_answer,
                    "record": Jsonb(record.model_dump(mode="json")),
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> Configuration:
        record = row["record"]
        if not isinstance(record, Mapping):
            raise TypeError("configuration row has no object record")
        payload = dict(record)
        payload["recorded_at"] = _rfc3339(row["recorded_at"])
        return Configuration.model_validate(payload, strict=False)


class ProjectionEventRepository(_AppendOnlyRepository[ProjectionEvent]):
    """The projection outbox: append-only events mapping ``holomind.domain.derived.ProjectionEvent``, and
    append-only consumption records for them. ``kind``/``payload`` are pre-existing columns for a
    consumer's own data alongside the domain record, not part of it; the repository stamps ``kind`` with
    the domain's own ``projection_kind`` and leaves ``payload`` null."""

    table = "projection_event"
    record_type = ProjectionEvent

    def _write(self, record: ProjectionEvent, supersedes: str | None) -> datetime:
        with self._db.transaction() as cursor:
            _refuse_absent(
                cursor,
                "projection event",
                record.id,
                _CANONICAL_RECORD_TABLES,
                [record.source_id],
                "names",
                "source record",
            )
            cursor.execute(
                """
                insert into projection_event (
                  id, supersedes, source_id, projection_kind, derivation_key, kind
                ) values (
                  %(id)s, %(supersedes)s, %(source_id)s, %(projection_kind)s, %(derivation_key)s,
                  %(projection_kind)s
                )
                returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "source_id": record.source_id,
                    "projection_kind": record.projection_kind,
                    "derivation_key": record.derivation_key,
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> ProjectionEvent:
        return ProjectionEvent.model_validate(
            {
                "id": str(row["id"]),
                "source_id": str(row["source_id"]),
                "projection_kind": row["projection_kind"],
                "derivation_key": row["derivation_key"],
                "recorded_at": _rfc3339(row["recorded_at"]),
            },
            strict=False,
        )

    def pending(self, kind: str) -> tuple[dict[str, object], ...]:
        """Events of ``kind`` with no consumption row yet, oldest first by ``recorded_at``, with ``id``
        breaking a tie deterministically but not by insertion order (the same rule ``history`` uses)."""
        with self._db.transaction() as cursor:
            cursor.execute(
                """
                select e.id, e.kind, e.payload, e.recorded_at
                from projection_event e
                where e.kind = %(kind)s
                  and not exists (
                    select 1 from projection_event_consumption c where c.projection_event_id = e.id
                  )
                order by e.recorded_at asc, e.id asc
                """,
                {"kind": kind},
            )
            rows = cursor.fetchall()
        return tuple(
            {"id": str(row[0]), "kind": row[1], "payload": row[2], "recorded_at": row[3]} for row in rows
        )

    def mark_consumed(self, event_id: str) -> None:
        """Record a consumption; a second consumption of the same event is refused by a unique index on
        ``projection_event_id`` (``psycopg.errors.UniqueViolation``), not merely discouraged."""
        with self._db.transaction() as cursor:
            cursor.execute(
                "insert into projection_event_consumption (id, projection_event_id) values (%s, %s)",
                (mint_id(), event_id),
            )


class PointerRepository:
    """``operational_pointer``: the one table repointed in place instead of appended to."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, name: str) -> str | None:
        with self._db.transaction() as cursor:
            cursor.execute("select value from operational_pointer where name = %s", (name,))
            row = cursor.fetchone()
        if row is None or row[0] is None:
            return None
        return str(row[0])

    def set(self, name: str, value: str | None) -> None:
        with self._db.transaction() as cursor:
            cursor.execute(
                """
                insert into operational_pointer (name, value, updated_at) values (%s, %s, now())
                on conflict (name) do update set value = excluded.value, updated_at = excluded.updated_at
                """,
                (name, value),
            )


class ProjectionRecord(BaseModel):
    """One CAP-021 RUBEDO projection touch: derivation keys only, never projection content. The
    CAP-015 lens plan stays regenerable from the same approved canon; the CAP-016 facet bundle is
    recorded the same way once that capability is integrated, and ``bundle_status`` names why its key
    is absent otherwise -- never a fabricated key, never a crash."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: str
    run_id: str
    node_id: str
    mode: str
    plan_derivation_key: str
    bundle_derivation_key: str | None
    bundle_status: str
    recorded_at: str


def _projection_record_from_row(row: tuple[object, ...]) -> ProjectionRecord:
    return ProjectionRecord(
        id=str(row[0]),
        run_id=str(row[1]),
        node_id=str(row[2]),
        mode=str(row[3]),
        plan_derivation_key=str(row[4]),
        bundle_derivation_key=str(row[5]) if row[5] is not None else None,
        bundle_status=str(row[6]),
        recorded_at=_rfc3339(row[7]),
    )


_PROJECTION_RECORD_COLUMNS = (
    "id, run_id, node_id, mode, plan_derivation_key, bundle_derivation_key, bundle_status, recorded_at"
)


class ProjectionRecordRepository:
    """Append-only projection-key ledger backed by migration 0011; idempotent by derivation key: a
    second touch naming the same run, node, mode, plan key and bundle status returns the row already
    recorded rather than minting a duplicate -- a later touch under a different bundle status (the
    facet computation integrated since) records a new row."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def insert_or_get(self, record: ProjectionRecord) -> ProjectionRecord:
        fields = record.model_dump(mode="json", exclude={"recorded_at"})
        with self._db.transaction() as cursor:
            cursor.execute(
                f"""
                insert into projection_record (
                  id, run_id, node_id, mode, plan_derivation_key, bundle_derivation_key, bundle_status
                ) values (
                  %(id)s, %(run_id)s, %(node_id)s, %(mode)s, %(plan_derivation_key)s,
                  %(bundle_derivation_key)s, %(bundle_status)s
                )
                on conflict (run_id, node_id, mode, plan_derivation_key, bundle_status) do nothing
                returning {_PROJECTION_RECORD_COLUMNS}
                """,
                fields,
            )
            row = cursor.fetchone()
            if row is None:
                cursor.execute(
                    f"""
                    select {_PROJECTION_RECORD_COLUMNS} from projection_record
                    where run_id = %(run_id)s and node_id = %(node_id)s and mode = %(mode)s
                      and plan_derivation_key = %(plan_derivation_key)s and bundle_status = %(bundle_status)s
                    """,
                    fields,
                )
                row = cursor.fetchone()
        if row is None:  # pragma: no cover - the unique conflict guarantees a committed row.
            raise RuntimeError("projection record conflict did not yield a committed row")
        return _projection_record_from_row(row)

    def get(self, id: str) -> ProjectionRecord | None:
        with self._db.transaction() as cursor:
            cursor.execute(f"select {_PROJECTION_RECORD_COLUMNS} from projection_record where id = %s", (id,))
            row = cursor.fetchone()
        return _projection_record_from_row(row) if row is not None else None

    def for_run(self, run_id: str) -> tuple[ProjectionRecord, ...]:
        with self._db.transaction() as cursor:
            cursor.execute(
                f"select {_PROJECTION_RECORD_COLUMNS} from projection_record where run_id = %s order by recorded_at, id",
                (run_id,),
            )
            rows = cursor.fetchall()
        return tuple(_projection_record_from_row(row) for row in rows)
