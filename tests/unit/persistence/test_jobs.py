"""The job queue: concurrent claimers never receive the same job, and every state transition is its own
insert-only row in job_event rather than an update of the job."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import psycopg
import pytest
from psycopg import sql

from holomind.persistence.database import Database, resolve_env
from holomind.persistence.jobs import PostgresJobQueue


class _RaisingCursor:
    def execute(self, *_args: object, **_kwargs: object) -> None:
        raise psycopg.errors.UniqueViolation("synthetic claim conflict")


class _AlwaysConflictingDatabase:
    """A ``Database`` double whose every claim attempt loses the race, standing in for a real
    ``job_single_claim`` conflict that never resolves within the retry budget."""

    @contextmanager
    def transaction(self) -> Iterator[_RaisingCursor]:
        yield _RaisingCursor()


@contextmanager
def _peer_connection(database: Database) -> Iterator[Database]:
    """A second, independent connection pinned to the same per-session test schema, so two claimers can
    genuinely race against each other rather than serialising through one shared connection."""
    with database.transaction() as cursor:
        cursor.execute("select current_schema()")
        schema = cursor.fetchone()[0]
    dsn = resolve_env("HOLOMIND_TEST_DSN")
    if not dsn:
        pytest.fail("HOLOMIND_TEST_DSN is unset; configure the dedicated test database")
    with Database(dsn) as peer:
        with peer.transaction() as cursor:
            cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(schema)))
        yield peer


def test_enqueue_claim_complete(database: Database) -> None:
    queue = PostgresJobQueue(database)
    job_id = queue.enqueue("synthetic_kind", {"work": "one"})

    claimed = queue.claim("synthetic_kind", worker="worker-a")
    assert claimed is not None
    assert claimed.id == job_id
    assert claimed.payload == {"work": "one"}

    assert queue.claim("synthetic_kind", worker="worker-b") is None
    queue.complete(job_id)

    with database.transaction() as cursor:
        cursor.execute(
            "select event_type, worker from job_event where job_id = %s order by recorded_at",
            (job_id,),
        )
        events = cursor.fetchall()
    assert [event[0] for event in events] == ["claimed", "completed"]
    assert events[0][1] == "worker-a"


def test_fail_records_the_reason(database: Database) -> None:
    queue = PostgresJobQueue(database)
    job_id = queue.enqueue("synthetic_kind", {"work": "two"})
    queue.claim("synthetic_kind", worker="worker-a")
    queue.fail(job_id, "synthetic failure for testing")

    with database.transaction() as cursor:
        cursor.execute(
            "select event_type, reason from job_event where job_id = %s order by recorded_at",
            (job_id,),
        )
        events = cursor.fetchall()
    assert events[-1] == ("failed", "synthetic failure for testing")


def test_concurrent_claimers_never_receive_the_same_job(database: Database) -> None:
    queue_a = PostgresJobQueue(database)
    with _peer_connection(database) as peer:
        queue_b = PostgresJobQueue(peer)
        for index in range(2):
            queue_a.enqueue("race_kind", {"index": index})

        with ThreadPoolExecutor(max_workers=2) as pool:
            future_a = pool.submit(queue_a.claim, "race_kind", "worker-a")
            future_b = pool.submit(queue_b.claim, "race_kind", "worker-b")
            result_a, result_b = future_a.result(), future_b.result()

    assert result_a is not None
    assert result_b is not None
    assert result_a.id != result_b.id


def test_claim_returns_none_when_nothing_is_queued(database: Database) -> None:
    queue = PostgresJobQueue(database)
    assert queue.claim("kind_with_no_jobs_queued", worker="worker-a") is None


def test_claim_raises_after_exhausting_its_retry_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("holomind.persistence.jobs.time.sleep", lambda _seconds: None)
    queue = PostgresJobQueue(_AlwaysConflictingDatabase())
    with pytest.raises(RuntimeError, match="could not resolve a claim conflict"):
        queue.claim("synthetic_kind", worker="worker-a")


def test_four_workers_on_separate_connections_drain_forty_jobs_exactly_once_across_three_rounds(
    database: Database,
) -> None:
    """job_single_claim, not serializable isolation, is what keeps two concurrent claimers off the same
    row: four workers, each on its own connection, race to drain the same forty-job batch, three times
    over, and every job is claimed by exactly one of them every time."""
    with (
        _peer_connection(database) as peer_b,
        _peer_connection(database) as peer_c,
        _peer_connection(database) as peer_d,
    ):
        queues = [
            PostgresJobQueue(database),
            PostgresJobQueue(peer_b),
            PostgresJobQueue(peer_c),
            PostgresJobQueue(peer_d),
        ]

        def _drain(queue: PostgresJobQueue, worker: str) -> list[str]:
            claimed_ids: list[str] = []
            while True:
                claimed = queue.claim("liveness_kind", worker=worker)
                if claimed is None:
                    return claimed_ids
                claimed_ids.append(claimed.id)

        for round_index in range(3):
            enqueue_queue = queues[0]
            job_ids = {
                enqueue_queue.enqueue("liveness_kind", {"round": round_index, "index": index})
                for index in range(40)
            }

            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [
                    pool.submit(_drain, queue, f"worker-{round_index}-{worker_index}")
                    for worker_index, queue in enumerate(queues)
                ]
                results = [future.result() for future in futures]

            all_claimed = [claimed_id for result in results for claimed_id in result]
            assert set(all_claimed) == job_ids
            assert len(all_claimed) == len(job_ids)  # every job claimed exactly once, no duplicates

            with database.transaction() as cursor:
                cursor.execute(
                    """
                    select job_id from job_event
                    where event_type = 'claimed' and job_id = any(%s)
                    group by job_id
                    having count(*) > 1
                    """,
                    (list(job_ids),),
                )
                assert cursor.fetchall() == []
