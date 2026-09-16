"""The projection outbox: ``ProjectionEventRepository`` maps ``holomind.domain.derived.ProjectionEvent``
the same append-only way every other canonical repository does (insert, supersede, get, history), plus
``pending(kind)`` -- events with no consumption row yet, oldest first -- and ``mark_consumed``, whose own
``consumed_at`` is server-stamped and whose unique index refuses a second consumption of the same event.
Every case below runs against the migrated session schema; none rewinds or copies the migrations."""

from __future__ import annotations

from datetime import datetime

import psycopg
import pytest

from holomind.persistence.database import Database
from holomind.persistence.repositories import ProjectionEventRepository


def _server_now(database: Database) -> datetime:
    """The server's own clock: the bounds around a server-stamped instant must come from the clock that
    stamps it, not from the client's, which may drift on a cluster hosted elsewhere."""
    with database.transaction() as cursor:
        cursor.execute("select clock_timestamp()")
        return cursor.fetchone()[0]


def _event_fields(source_id: str, **overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "source_id": source_id,
        "projection_kind": "graph_snapshot",
        "derivation_key": "0" * 64,
        "recorded_at": "2026-01-01T00:00:00Z",
    }
    fields.update(overrides)
    return fields


def test_insert_then_pending_then_mark_consumed_then_not_pending(
    database: Database, stored_edition_id: str
) -> None:
    events = ProjectionEventRepository(database)
    inserted = events.insert(**_event_fields(stored_edition_id))

    pending_ids = {item["id"] for item in events.pending("graph_snapshot")}
    assert inserted.id in pending_ids

    events.mark_consumed(inserted.id)

    pending_ids = {item["id"] for item in events.pending("graph_snapshot")}
    assert inserted.id not in pending_ids


def test_pending_is_scoped_to_its_own_kind(database: Database, stored_edition_id: str) -> None:
    events = ProjectionEventRepository(database)
    graph_event = events.insert(**_event_fields(stored_edition_id, projection_kind="graph_snapshot"))
    fts_event = events.insert(**_event_fields(stored_edition_id, projection_kind="fts_index"))

    graph_pending_ids = {item["id"] for item in events.pending("graph_snapshot")}

    assert graph_event.id in graph_pending_ids
    assert fts_event.id not in graph_pending_ids
    events.mark_consumed(graph_event.id)
    events.mark_consumed(fts_event.id)


def test_pending_orders_oldest_first(database: Database, stored_edition_id: str) -> None:
    events = ProjectionEventRepository(database)
    first = events.insert(**_event_fields(stored_edition_id))
    second = events.insert(**_event_fields(stored_edition_id))
    third = events.insert(**_event_fields(stored_edition_id))
    own_ids = {first.id, second.id, third.id}

    pending_ids = [item["id"] for item in events.pending("graph_snapshot") if item["id"] in own_ids]

    assert pending_ids == [first.id, second.id, third.id]
    for own_id in own_ids:
        events.mark_consumed(own_id)


def test_consumed_at_is_stamped_by_the_server(database: Database, stored_edition_id: str) -> None:
    events = ProjectionEventRepository(database)
    inserted = events.insert(**_event_fields(stored_edition_id))

    before = _server_now(database)
    events.mark_consumed(inserted.id)
    after = _server_now(database)

    with database.transaction() as cursor:
        cursor.execute(
            "select consumed_at from projection_event_consumption where projection_event_id = %s",
            (inserted.id,),
        )
        consumed_at = cursor.fetchone()[0]

    assert before <= consumed_at <= after


def test_a_second_consumption_of_the_same_event_is_refused(
    database: Database, stored_edition_id: str
) -> None:
    events = ProjectionEventRepository(database)
    inserted = events.insert(**_event_fields(stored_edition_id))
    events.mark_consumed(inserted.id)

    with pytest.raises(psycopg.errors.UniqueViolation):
        events.mark_consumed(inserted.id)


def test_history_of_a_superseded_event(database: Database, stored_edition_id: str) -> None:
    events = ProjectionEventRepository(database)
    original = events.insert(**_event_fields(stored_edition_id))
    corrected = events.supersede(original.id, **_event_fields(stored_edition_id))

    chain = events.history(original.id)

    assert [record.id for record in chain] == [original.id, corrected.id]
    with database.transaction() as cursor:
        cursor.execute("select supersedes from projection_event where id = %s", (corrected.id,))
        assert str(cursor.fetchone()[0]) == original.id
