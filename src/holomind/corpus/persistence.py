"""Repositories mapping ``holomind.corpus.registry.{SourceRecord,ManifestationRecord}`` to append-only
``source_record``/``manifestation_record`` rows and back.

Both registry records are storage-independent (``holomind.corpus.registry``, task A): neither carries an
``id``, a ``supersedes`` or a ``recorded_at`` field of its own -- ``SourceRecord`` names itself
``source_id`` and ``ManifestationRecord`` names itself ``manifestation_id``, and neither names the source
it belongs to at all, since a manifestation is normally addressed as an entry of its own source's
``manifestations`` tuple. ``_AppendOnlyRepository`` -- NUL refusal, self-supersession refusal, the
breadth-first ``history()`` walk, ``get()`` -- assumes a record with an ``.id`` it reads directly, so
``_SourceRow``/``_ManifestationRow`` below alias the registry records' own identity fields as ``.id``
(a property, not a stored field) and ``_build`` is overridden on each repository to construct that alias
instead of minting a fresh id the way the base class does for a record whose identity is content the
application decides, not curated the way a source or manifestation id is. ``_stamp`` is left inherited:
neither alias declares ``recorded_at`` or ``supersedes`` as a field, so it stamps nothing, exactly as it
does for a domain record with no such field either (``DigitalManifestation``, among others).
"""

from __future__ import annotations

from collections.abc import Mapping

from psycopg.types.json import Jsonb
from pydantic import model_validator

from ..domain.identity import CanonicalId
from ..persistence.repositories import _AppendOnlyRepository, _refuse_absent
from .registry import (
    ManifestationRecord,
    SourceRecord,
    validate_constitutional_admission,
    validate_scoped_review_decision,
)


class _SourceRow(SourceRecord):
    """``SourceRecord`` plus the ``.id`` alias the shared repository machinery reads; carries no field of
    its own beyond what ``SourceRecord`` already declares."""

    @property
    def id(self) -> str:
        return self.source_id


class _ManifestationRow(ManifestationRecord):
    """``ManifestationRecord`` plus ``source_id`` (the source_record row this manifestation belongs to,
    a real field this subclass adds since the registry record itself carries none) and the ``.id`` alias
    the shared repository machinery reads."""

    source_id: CanonicalId

    @model_validator(mode="after")
    def bind_scoped_review_decisions(self) -> _ManifestationRow:
        validate_scoped_review_decision(self.source_id, self)
        return self

    @property
    def id(self) -> str:
        return self.manifestation_id


class SourceRegistryRepository(_AppendOnlyRepository[_SourceRow]):
    table = "source_record"
    record_type = _SourceRow

    def _build(self, record: SourceRecord | None, fields: dict[str, object]) -> _SourceRow:
        if record is None:
            return _SourceRow(**fields)
        if fields:
            raise TypeError("pass either a record or fields, not both")
        if isinstance(record, _SourceRow):
            # A Pydantic instance is untrusted input here: model_copy(), model_construct(), and object
            # construction before this boundary can all bypass the validators this repository relies on.
            # Rebuild from primitive data rather than calling model_validate(record), whose instance
            # revalidation behaviour is configuration-dependent.
            return _SourceRow.model_validate(record.model_dump(mode="python"))
        return _SourceRow(**record.model_dump())

    def _write(self, record: _SourceRow, supersedes: str | None):
        payload = record.model_dump(mode="json")
        with self._db.transaction() as cursor:
            cursor.execute(
                """
                insert into source_record (id, supersedes, record) values (%(id)s, %(supersedes)s, %(record)s)
                returning recorded_at
                """,
                {"id": record.id, "supersedes": supersedes, "record": Jsonb(payload)},
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> _SourceRow:
        return _SourceRow.model_validate(row["record"], strict=False)

    def is_superseded(self, id: str) -> bool:
        """Return whether a later append-only source row retires ``id`` as authority."""
        with self._db.transaction() as cursor:
            cursor.execute("select exists(select 1 from source_record where supersedes = %s)", (id,))
            return cursor.fetchone()[0]


class ManifestationRegistryRepository(_AppendOnlyRepository[_ManifestationRow]):
    table = "manifestation_record"
    record_type = _ManifestationRow

    def _build(self, record: ManifestationRecord | None, fields: dict[str, object]) -> _ManifestationRow:
        if record is None:
            built = _ManifestationRow(**fields)
        elif isinstance(record, _ManifestationRow):
            if fields:
                raise TypeError("pass either a record or fields, not both")
            # See SourceRegistryRepository._build: never make an isinstance shortcut a proof that the
            # D-012 source/repository/item/digest binding was validated on this ingress.
            built = _ManifestationRow.model_validate(record.model_dump(mode="python"))
        else:
            source_id = fields.pop("source_id", None)
            if fields:
                raise TypeError("pass either a record or fields, not both")
            if source_id is None:
                raise TypeError("a manifestation record requires source_id")
            built = _ManifestationRow(source_id=source_id, **record.model_dump())
        validate_constitutional_admission(built.source_id, built)
        return built

    def _write(self, record: _ManifestationRow, supersedes: str | None):
        payload = record.model_dump(mode="json", exclude={"source_id"})
        with self._db.transaction() as cursor:
            _refuse_absent(
                cursor,
                "manifestation",
                record.id,
                ("source_record",),
                [record.source_id],
                "names",
                "source record",
            )
            cursor.execute(
                """
                insert into manifestation_record (
                  id, supersedes, record, source_id, storage_uri, sha256
                ) values (
                  %(id)s, %(supersedes)s, %(record)s, %(source_id)s, %(storage_uri)s, %(sha256)s
                )
                returning recorded_at
                """,
                {
                    "id": record.id,
                    "supersedes": supersedes,
                    "record": Jsonb(payload),
                    "source_id": record.source_id,
                    "storage_uri": record.storage_uri,
                    "sha256": record.sha256,
                },
            )
            return cursor.fetchone()[0]

    def _from_row(self, row: Mapping[str, object]) -> _ManifestationRow:
        return _ManifestationRow.model_validate(
            {**row["record"], "source_id": row["source_id"]}, strict=False
        )

    def for_source(self, source_id: str) -> tuple[_ManifestationRow, ...]:
        """Read manifestations whose persisted source binding names ``source_id``.

        Contract projection never reuses a caller's nested manifestation tuple:
        it can be a schema-valid copied object with altered policy or rights.
        This query is the authoritative source/manifestation join.
        """
        with self._db.transaction() as cursor:
            cursor.execute(
                """
                select * from manifestation_record m
                where source_id = %s
                  and not exists (select 1 from manifestation_record s where s.supersedes = m.id)
                order by id
                """,
                (source_id,),
            )
            rows = cursor.fetchall()
            columns = [column.name for column in cursor.description]
        return tuple(self._from_row(dict(zip(columns, row, strict=True))) for row in rows)

    def is_superseded(self, id: str) -> bool:
        """Return whether a later append-only manifestation row retires ``id`` as authority."""
        with self._db.transaction() as cursor:
            cursor.execute("select exists(select 1 from manifestation_record where supersedes = %s)", (id,))
            return cursor.fetchone()[0]
