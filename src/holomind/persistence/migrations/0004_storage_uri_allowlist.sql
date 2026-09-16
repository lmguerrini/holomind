-- the storage_uri denylist (0001) named a few forbidden shapes; an allowlist names the one shape that is
-- ever valid instead, so every other shape a producer might supply -- not just the ones anticipated at
-- the time -- is refused by the database itself.
alter table digital_manifestation drop constraint if exists digital_manifestation_storage_uri_check;
alter table digital_manifestation add constraint digital_manifestation_storage_uri_check
  check (storage_uri ~ '^holomind://[a-z][a-z0-9_-]*/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$');

-- recorded_at is server time, not a value a caller -- including raw SQL -- can ever supply: this trigger
-- replaces whatever the incoming row carries with clock_timestamp(), the instant the insert statement
-- itself runs, on every canonical table and on job/job_event.
create or replace function stamp_recorded_at() returns trigger as $$
begin
  new.recorded_at := clock_timestamp();
  return new;
end;
$$ language plpgsql;

-- truncate bypasses row-level triggers entirely, so refuse_canonical_mutation (which only fires on
-- update or delete) never sees it; a before-truncate statement trigger closes that gap the same way,
-- on the same tables.
drop trigger if exists stamp_recorded_at on work;
create trigger stamp_recorded_at before insert on work
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on work;
create trigger refuse_truncate before truncate on work
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on author;
create trigger stamp_recorded_at before insert on author
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on author;
create trigger refuse_truncate before truncate on author
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on tradition;
create trigger stamp_recorded_at before insert on tradition
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on tradition;
create trigger refuse_truncate before truncate on tradition
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on edition;
create trigger stamp_recorded_at before insert on edition
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on edition;
create trigger refuse_truncate before truncate on edition
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on digital_manifestation;
create trigger stamp_recorded_at before insert on digital_manifestation
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on digital_manifestation;
create trigger refuse_truncate before truncate on digital_manifestation
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on passage_revision;
create trigger stamp_recorded_at before insert on passage_revision
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on passage_revision;
create trigger refuse_truncate before truncate on passage_revision
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on translation_segment_revision;
create trigger stamp_recorded_at before insert on translation_segment_revision
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on translation_segment_revision;
create trigger refuse_truncate before truncate on translation_segment_revision
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on citation;
create trigger stamp_recorded_at before insert on citation
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on citation;
create trigger refuse_truncate before truncate on citation
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on assertion;
create trigger stamp_recorded_at before insert on assertion
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on assertion;
create trigger refuse_truncate before truncate on assertion
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on configuration;
create trigger stamp_recorded_at before insert on configuration
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on configuration;
create trigger refuse_truncate before truncate on configuration
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on review_decision;
create trigger stamp_recorded_at before insert on review_decision
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on review_decision;
create trigger refuse_truncate before truncate on review_decision
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on specification_record;
create trigger stamp_recorded_at before insert on specification_record
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on specification_record;
create trigger refuse_truncate before truncate on specification_record
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on corpus_revision;
create trigger stamp_recorded_at before insert on corpus_revision
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on corpus_revision;
create trigger refuse_truncate before truncate on corpus_revision
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on distillation_run;
create trigger stamp_recorded_at before insert on distillation_run
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on distillation_run;
create trigger refuse_truncate before truncate on distillation_run
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on derived_artifact;
create trigger stamp_recorded_at before insert on derived_artifact
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on derived_artifact;
create trigger refuse_truncate before truncate on derived_artifact
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on projection_event;
create trigger stamp_recorded_at before insert on projection_event
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on projection_event;
create trigger refuse_truncate before truncate on projection_event
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on projection_event_consumption;
create trigger stamp_recorded_at before insert on projection_event_consumption
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on projection_event_consumption;
create trigger refuse_truncate before truncate on projection_event_consumption
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on job;
create trigger stamp_recorded_at before insert on job
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on job;
create trigger refuse_truncate before truncate on job
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists stamp_recorded_at on job_event;
create trigger stamp_recorded_at before insert on job_event
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on job_event;
create trigger refuse_truncate before truncate on job_event
  for each statement execute function refuse_canonical_mutation();

-- valid_from/valid_to are persisted twice: verbatim, in these _text columns (the record itself, so a
-- caller's "2026", "2026-05" or a BCE year such as "-0300" round-trips unchanged), and as the existing
-- timestamptz columns, a derived value widened for range queries only, NULL whenever the domain value has
-- no real calendar instant to widen to (a BCE year).
alter table citation add column if not exists valid_from_text text;
alter table citation add column if not exists valid_to_text text;
alter table assertion add column if not exists valid_from_text text;
alter table assertion add column if not exists valid_to_text text;
alter table configuration add column if not exists valid_from_text text;
alter table configuration add column if not exists valid_to_text text;
alter table review_decision add column if not exists valid_from_text text;
alter table review_decision add column if not exists valid_to_text text;

-- at most one 'claimed' event per job: the authority that decides between two concurrent claimers of the
-- same row under plain read-committed, so PostgresJobQueue.claim() no longer needs serializable isolation
-- to stay correct -- a losing claimer's insert raises a UniqueViolation instead, and is retried.
create unique index if not exists job_single_claim on job_event (job_id) where event_type = 'claimed';
