-- the job queue: enqueue writes one job row that is never touched again; claim, complete and fail are all
-- expressed as insert-only rows in job_event, so a job's current state is always a read over its events.
create table if not exists job (
  id uuid primary key,
  kind text not null,
  payload jsonb not null,
  recorded_at timestamptz not null default now()
);

create table if not exists job_event (
  id uuid primary key,
  job_id uuid not null references job(id),
  event_type text not null check (event_type in ('claimed', 'completed', 'failed')),
  worker text null,
  reason text null,
  recorded_at timestamptz not null default now()
);
create index if not exists job_event_job_id_idx on job_event (job_id);

drop trigger if exists refuse_mutation on job;
create trigger refuse_mutation before update or delete on job
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on job_event;
create trigger refuse_mutation before update or delete on job_event
  for each row execute function refuse_canonical_mutation();
