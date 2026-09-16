-- 0004 attached stamp_recorded_at (which sets NEW.recorded_at) to projection_event_consumption too, but
-- that table carries no recorded_at column, only consumed_at: the very first mark_consumed() insert would
-- raise on NEW.recorded_at. Consumption gets its own stamping trigger instead, on the column it actually
-- has; the pre-existing refuse_mutation and refuse_truncate triggers on this table (0001, 0004) already
-- keep it append-only, and are left untouched.
drop trigger if exists stamp_recorded_at on projection_event_consumption;

create or replace function stamp_consumed_at() returns trigger as $$
begin
  new.consumed_at := clock_timestamp();
  return new;
end;
$$ language plpgsql;

drop trigger if exists stamp_consumed_at on projection_event_consumption;
create trigger stamp_consumed_at before insert on projection_event_consumption
  for each row execute function stamp_consumed_at();

-- A second consumption of the same event is refused outright, not only discouraged by convention: the
-- plain index 0001 declared on projection_event_id becomes a unique one.
drop index if exists projection_event_consumption_event_id_idx;
create unique index if not exists projection_event_consumption_event_id_unique_idx
  on projection_event_consumption (projection_event_id);

-- A trailing name made only of dots (".", "..", "...", ...) has no meaning as a stored blob name; refuse
-- it at the database boundary too, matching provenance.blob._resolve's own refusal of the same shape.
alter table digital_manifestation drop constraint if exists digital_manifestation_storage_uri_check;
alter table digital_manifestation add constraint digital_manifestation_storage_uri_check
  check (
    storage_uri ~ '^holomind://[a-z][a-z0-9_-]*/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$'
    and storage_uri !~ '/\.+$'
  );

-- Every canonical id, supersedes and *_id column widens from uuid to a plain text identifier, matching
-- holomind.domain.identity.CanonicalId (a dotted-slug id such as "hm.assertion.light-projection", not
-- only a uuid); every contract fixture and every imported document carries an id in that shape, and
-- persisting one against a uuid column fails with an undocumented InvalidTextRepresentation. A check
-- constraint keeps the identifier shape the domain itself enforces (non-empty, no whitespace) at the
-- database boundary too. Every foreign key this touches is dropped, retyped on both sides with the rest
-- of its table, and recreated unchanged; the application still mints a UUIDv7 for a record built from
-- fields (holomind.domain.identity.mint_id), so a minted id remains exactly what it always was.
alter table work drop constraint work_supersedes_fkey;
alter table work alter column id type text using id::text;
alter table work alter column supersedes type text using supersedes::text;
alter table work add constraint work_supersedes_fkey
  foreign key (supersedes) references work(id);
alter table work add constraint work_id_identifier_check
  check (id ~ '^\S+$');
alter table work add constraint work_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table author drop constraint author_supersedes_fkey;
alter table author alter column id type text using id::text;
alter table author alter column supersedes type text using supersedes::text;
alter table author add constraint author_supersedes_fkey
  foreign key (supersedes) references author(id);
alter table author add constraint author_id_identifier_check
  check (id ~ '^\S+$');
alter table author add constraint author_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table tradition drop constraint tradition_supersedes_fkey;
alter table tradition alter column id type text using id::text;
alter table tradition alter column supersedes type text using supersedes::text;
alter table tradition add constraint tradition_supersedes_fkey
  foreign key (supersedes) references tradition(id);
alter table tradition add constraint tradition_id_identifier_check
  check (id ~ '^\S+$');
alter table tradition add constraint tradition_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table edition drop constraint edition_supersedes_fkey;
alter table edition alter column id type text using id::text;
alter table edition alter column supersedes type text using supersedes::text;
alter table edition add constraint edition_supersedes_fkey
  foreign key (supersedes) references edition(id);
alter table edition add constraint edition_id_identifier_check
  check (id ~ '^\S+$');
alter table edition add constraint edition_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table digital_manifestation drop constraint digital_manifestation_supersedes_fkey;
alter table digital_manifestation alter column id type text using id::text;
alter table digital_manifestation alter column supersedes type text using supersedes::text;
alter table digital_manifestation add constraint digital_manifestation_supersedes_fkey
  foreign key (supersedes) references digital_manifestation(id);
alter table digital_manifestation add constraint digital_manifestation_id_identifier_check
  check (id ~ '^\S+$');
alter table digital_manifestation add constraint digital_manifestation_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table passage_revision drop constraint passage_revision_supersedes_fkey;
alter table passage_revision alter column id type text using id::text;
alter table passage_revision alter column supersedes type text using supersedes::text;
alter table passage_revision add constraint passage_revision_supersedes_fkey
  foreign key (supersedes) references passage_revision(id);
alter table passage_revision add constraint passage_revision_id_identifier_check
  check (id ~ '^\S+$');
alter table passage_revision add constraint passage_revision_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table translation_segment_revision drop constraint translation_segment_revision_supersedes_fkey;
alter table translation_segment_revision alter column id type text using id::text;
alter table translation_segment_revision alter column supersedes type text using supersedes::text;
alter table translation_segment_revision add constraint translation_segment_revision_supersedes_fkey
  foreign key (supersedes) references translation_segment_revision(id);
alter table translation_segment_revision add constraint translation_segment_revision_id_identifier_check
  check (id ~ '^\S+$');
alter table translation_segment_revision
  add constraint translation_segment_revision_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table citation drop constraint citation_supersedes_fkey;
alter table citation alter column id type text using id::text;
alter table citation alter column supersedes type text using supersedes::text;
alter table citation add constraint citation_supersedes_fkey
  foreign key (supersedes) references citation(id);
alter table citation add constraint citation_id_identifier_check
  check (id ~ '^\S+$');
alter table citation add constraint citation_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table assertion drop constraint assertion_supersedes_fkey;
alter table assertion alter column id type text using id::text;
alter table assertion alter column supersedes type text using supersedes::text;
alter table assertion add constraint assertion_supersedes_fkey
  foreign key (supersedes) references assertion(id);
alter table assertion add constraint assertion_id_identifier_check
  check (id ~ '^\S+$');
alter table assertion add constraint assertion_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table configuration drop constraint configuration_supersedes_fkey;
alter table configuration alter column id type text using id::text;
alter table configuration alter column supersedes type text using supersedes::text;
alter table configuration add constraint configuration_supersedes_fkey
  foreign key (supersedes) references configuration(id);
alter table configuration add constraint configuration_id_identifier_check
  check (id ~ '^\S+$');
alter table configuration add constraint configuration_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table review_decision drop constraint review_decision_supersedes_fkey;
alter table review_decision alter column id type text using id::text;
alter table review_decision alter column supersedes type text using supersedes::text;
alter table review_decision add constraint review_decision_supersedes_fkey
  foreign key (supersedes) references review_decision(id);
alter table review_decision add constraint review_decision_id_identifier_check
  check (id ~ '^\S+$');
alter table review_decision add constraint review_decision_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table specification_record drop constraint specification_record_supersedes_fkey;
alter table specification_record alter column id type text using id::text;
alter table specification_record alter column supersedes type text using supersedes::text;
alter table specification_record add constraint specification_record_supersedes_fkey
  foreign key (supersedes) references specification_record(id);
alter table specification_record add constraint specification_record_id_identifier_check
  check (id ~ '^\S+$');
alter table specification_record add constraint specification_record_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table corpus_revision drop constraint corpus_revision_supersedes_fkey;
alter table corpus_revision alter column id type text using id::text;
alter table corpus_revision alter column supersedes type text using supersedes::text;
alter table corpus_revision add constraint corpus_revision_supersedes_fkey
  foreign key (supersedes) references corpus_revision(id);
alter table corpus_revision add constraint corpus_revision_id_identifier_check
  check (id ~ '^\S+$');
alter table corpus_revision add constraint corpus_revision_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table distillation_run drop constraint distillation_run_supersedes_fkey;
alter table distillation_run alter column id type text using id::text;
alter table distillation_run alter column supersedes type text using supersedes::text;
alter table distillation_run add constraint distillation_run_supersedes_fkey
  foreign key (supersedes) references distillation_run(id);
alter table distillation_run add constraint distillation_run_id_identifier_check
  check (id ~ '^\S+$');
alter table distillation_run add constraint distillation_run_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table derived_artifact drop constraint derived_artifact_supersedes_fkey;
alter table derived_artifact alter column id type text using id::text;
alter table derived_artifact alter column supersedes type text using supersedes::text;
alter table derived_artifact add constraint derived_artifact_supersedes_fkey
  foreign key (supersedes) references derived_artifact(id);
alter table derived_artifact add constraint derived_artifact_id_identifier_check
  check (id ~ '^\S+$');
alter table derived_artifact add constraint derived_artifact_supersedes_identifier_check
  check (supersedes ~ '^\S+$');

alter table digital_manifestation alter column edition_id type text using edition_id::text;
alter table digital_manifestation add constraint digital_manifestation_edition_id_identifier_check
  check (edition_id ~ '^\S+$');

alter table citation alter column manifestation_id type text using manifestation_id::text;
alter table citation add constraint citation_manifestation_id_identifier_check
  check (manifestation_id ~ '^\S+$');
alter table citation alter column translation_segment_id type text using translation_segment_id::text;
alter table citation add constraint citation_translation_segment_id_identifier_check
  check (translation_segment_id ~ '^\S+$');

-- projection_event / projection_event_consumption (the outbox) and job / job_event (the queue): the same
-- widening, dropping and recreating the cross-table foreign keys that reference them.
alter table projection_event_consumption drop constraint
  projection_event_consumption_projection_event_id_fkey;
alter table job_event drop constraint job_event_job_id_fkey;

alter table projection_event alter column id type text using id::text;
alter table projection_event add constraint projection_event_id_identifier_check
  check (id ~ '^\S+$');

alter table projection_event_consumption alter column id type text using id::text;
alter table projection_event_consumption
  alter column projection_event_id type text using projection_event_id::text;
alter table projection_event_consumption add constraint projection_event_consumption_id_identifier_check
  check (id ~ '^\S+$');
alter table projection_event_consumption
  add constraint projection_event_consumption_projection_event_id_identifier_check
  check (projection_event_id ~ '^\S+$');
alter table projection_event_consumption add constraint
  projection_event_consumption_projection_event_id_fkey
  foreign key (projection_event_id) references projection_event(id);

alter table job alter column id type text using id::text;
alter table job add constraint job_id_identifier_check check (id ~ '^\S+$');

alter table job_event alter column id type text using id::text;
alter table job_event alter column job_id type text using job_id::text;
alter table job_event add constraint job_event_id_identifier_check check (id ~ '^\S+$');
alter table job_event add constraint job_event_job_id_identifier_check check (job_id ~ '^\S+$');
alter table job_event add constraint job_event_job_id_fkey foreign key (job_id) references job(id);

-- The outbox's domain-mapped columns: source_id, projection_kind and derivation_key mirror
-- holomind.domain.derived.ProjectionEvent (id, source_id, projection_kind, derivation_key, recorded_at)
-- exactly, and supersedes gives projection_event the same append-only correction lineage every other
-- canonical table already has. The pre-existing kind/payload columns are untouched data for a consumer,
-- not the domain record itself; payload becomes nullable since a domain-mapped row carries none.
alter table projection_event add column source_id text not null;
alter table projection_event add column projection_kind text not null;
alter table projection_event add column derivation_key char(64) not null;
alter table projection_event add column supersedes text references projection_event(id);
alter table projection_event add constraint projection_event_projection_kind_check
  check (projection_kind in ('graph_snapshot', 'fts_index', 'vector_index', 'lens_state'));
alter table projection_event add constraint projection_event_source_id_identifier_check
  check (source_id ~ '^\S+$');
alter table projection_event add constraint projection_event_supersedes_identifier_check
  check (supersedes ~ '^\S+$');
alter table projection_event alter column payload drop not null;

-- the operational pointers name canonical records: their values are identifiers too
alter table operational_pointer alter column value type text using value::text;
alter table operational_pointer drop constraint if exists operational_pointer_value_identifier_check;
alter table operational_pointer add constraint operational_pointer_value_identifier_check
  check (value is null or value ~ '^\S+$');
