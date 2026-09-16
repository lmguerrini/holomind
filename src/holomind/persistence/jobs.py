"""A PostgreSQL-backed job queue: enqueue writes one row, and every later state transition (claimed,
completed, failed) is its own insert-only row in ``job_event`` rather than an update of the job."""

from __future__ import annotations

import random
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import psycopg
from psycopg.types.json import Jsonb

from ..domain.identity import mint_id
from .database import Database

# The eligibility check (no claimed/completed/failed event yet) reads job_event, a table the lock on the
# candidate job row does not cover; under plain read-committed, two claimers can each pass that check
# against a snapshot taken before the other's claim commits, then both attempt to insert a 'claimed' row
# for the same job. job_single_claim -- a partial unique index on job_event(job_id) where event_type =
# 'claimed' -- is the authority that settles it: the loser's insert raises UniqueViolation, and claim()
# retries against a fresh selection rather than risking a double claim. That retry path is hot under
# contention, not exceptional -- a probe of six connections draining 300 jobs saw retries in the low hundreds -- and it
# is bounded by _MAX_CLAIM_ATTEMPTS, so the liveness margin is this constant, not a guarantee: a claimer
# that loses 32 races in a row raises instead of claiming.
_MAX_CLAIM_ATTEMPTS = 32
_RETRY_JITTER_SECONDS = 0.01

_CLAIM_SQL = """
with candidate as (
  select id
  from job
  where kind = %(kind)s
    and not exists (
      select 1 from job_event
      where job_event.job_id = job.id and job_event.event_type in ('claimed', 'completed', 'failed')
    )
  order by recorded_at asc
  for update skip locked
  limit 1
)
insert into job_event (id, job_id, event_type, worker)
select %(event_id)s, candidate.id, 'claimed', %(worker)s from candidate
returning job_id
"""


@dataclass(frozen=True)
class JobRecord:
    id: str
    kind: str
    payload: dict[str, object]
    recorded_at: datetime


class JobQueuePort(Protocol):
    def enqueue(self, kind: str, payload: Mapping[str, object]) -> str: ...

    def claim(self, kind: str, worker: str) -> JobRecord | None: ...

    def complete(self, id: str) -> None: ...

    def fail(self, id: str, reason: str) -> None: ...


class PostgresJobQueue:
    """``JobQueuePort`` over the ``job`` / ``job_event`` tables."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def enqueue(self, kind: str, payload: Mapping[str, object]) -> str:
        job_id = mint_id()
        with self._db.transaction() as cursor:
            cursor.execute(
                "insert into job (id, kind, payload) values (%s, %s, %s)",
                (job_id, kind, Jsonb(dict(payload))),
            )
        return job_id

    def claim(self, kind: str, worker: str) -> JobRecord | None:
        """Claim one unclaimed job of ``kind``, or ``None`` if none is available.

        Concurrent claimers never receive the same job: the claim runs at the database's default
        read-committed isolation, and a ``UniqueViolation`` on ``job_single_claim`` -- another claimer
        having won the same row -- is retried against a fresh selection rather than risking two workers
        on the same row.
        """
        for _attempt in range(_MAX_CLAIM_ATTEMPTS):
            event_id = mint_id()
            try:
                with self._db.transaction() as cursor:
                    cursor.execute(_CLAIM_SQL, {"kind": kind, "event_id": event_id, "worker": worker})
                    claimed = cursor.fetchone()
                    if claimed is None:
                        return None
                    job_id = str(claimed[0])
                    cursor.execute("select id, kind, payload, recorded_at from job where id = %s", (job_id,))
                    row = cursor.fetchone()
                return JobRecord(id=str(row[0]), kind=row[1], payload=row[2], recorded_at=row[3])
            except psycopg.errors.UniqueViolation:
                time.sleep(random.uniform(0, _RETRY_JITTER_SECONDS))
                continue
        raise RuntimeError(f"claim() could not resolve a claim conflict after {_MAX_CLAIM_ATTEMPTS} attempts")

    def complete(self, id: str) -> None:
        with self._db.transaction() as cursor:
            cursor.execute(
                "insert into job_event (id, job_id, event_type) values (%s, %s, 'completed')",
                (mint_id(), id),
            )

    def fail(self, id: str, reason: str) -> None:
        with self._db.transaction() as cursor:
            cursor.execute(
                "insert into job_event (id, job_id, event_type, reason) values (%s, %s, 'failed', %s)",
                (mint_id(), id, reason),
            )
