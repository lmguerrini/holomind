-- Precondition: a migration that cannot represent the rows a database already holds refuses to run, by
-- name, before changing anything (see holomind.persistence.migrate for the convention every migration
-- from this one on follows). The first two checks are the ones 0005 lacked, stated here retroactively:
-- 0005 added three not-null record columns to projection_event without a default and validated a
-- stricter storage_uri allowlist at once, so a schema still holding an outbox row written before those
-- columns existed, or a manifestation whose storage_uri the allowlist refuses, made it fail half-way. A
-- schema already past 0005 satisfies both. The remaining checks guard this migration's own constraints.
do $$
declare
  legacy_events bigint;
  offending bigint;
  target record;
begin
  if not exists (
    select 1 from information_schema.columns
    where table_schema = current_schema()
      and table_name = 'projection_event' and column_name = 'source_id'
  ) then
    execute 'select count(*) from projection_event' into legacy_events;
    if legacy_events > 0 then
      raise exception 'projection_event holds % event(s) written before the record columns existed; drain or migrate them before applying 0005',
        legacy_events;
    end if;
  end if;

  select count(*) into offending from digital_manifestation
  where storage_uri !~ '^holomind://[a-z][a-z0-9_-]*/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$'
     or storage_uri ~ '/\.+$';
  if offending > 0 then
    raise exception '% manifestation(s) carry a storage_uri outside the allowlist; correct them before applying 0005',
      offending;
  end if;

  for target in
    select table_name from information_schema.columns
    where table_schema = current_schema() and column_name = 'supersedes'
    order by table_name
  loop
    execute format('select count(*) from %I where supersedes = id', target.table_name) into offending;
    if offending > 0 then
      raise exception '% row(s) in % supersede themselves; correct them before applying 0006',
        offending, target.table_name;
    end if;
  end loop;

  for target in
    select table_name, column_name from information_schema.columns
    where table_schema = current_schema()
      and table_name <> 'schema_migrations'
      and column_name <> 'licence_id'  -- a closed vocabulary member, not an identifier
      and (
        column_name in ('id', 'supersedes')
        or column_name like '%\_id'
        or (table_name = 'operational_pointer' and column_name = 'value')
      )
    order by table_name, column_name
  loop
    execute format(
      'select count(*) from %I where %I::text !~ %L',
      target.table_name, target.column_name,
      '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'
    ) into offending;
    if offending > 0 then
      raise exception '% identifier(s) in %.% fall outside the identifier class; correct them before applying 0006',
        offending, target.table_name, target.column_name;
    end if;
  end loop;
end $$;

-- A row may never name itself as the row it corrects: the self-referencing foreign key alone admits it,
-- and a lineage walk would loop on it. The repository refuses the same shape before writing
-- (a record cannot supersede itself), and history() stops on any longer cycle a multi-row raw insert
-- could still create.

alter table work drop constraint if exists work_supersedes_not_self_check;
alter table work add constraint work_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table author drop constraint if exists author_supersedes_not_self_check;
alter table author add constraint author_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table tradition drop constraint if exists tradition_supersedes_not_self_check;
alter table tradition add constraint tradition_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table edition drop constraint if exists edition_supersedes_not_self_check;
alter table edition add constraint edition_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table digital_manifestation drop constraint if exists digital_manifestation_supersedes_not_self_check;
alter table digital_manifestation add constraint digital_manifestation_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table passage_revision drop constraint if exists passage_revision_supersedes_not_self_check;
alter table passage_revision add constraint passage_revision_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table translation_segment_revision drop constraint if exists translation_segment_revision_supersedes_not_self_check;
alter table translation_segment_revision add constraint translation_segment_revision_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table citation drop constraint if exists citation_supersedes_not_self_check;
alter table citation add constraint citation_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table assertion drop constraint if exists assertion_supersedes_not_self_check;
alter table assertion add constraint assertion_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table configuration drop constraint if exists configuration_supersedes_not_self_check;
alter table configuration add constraint configuration_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table review_decision drop constraint if exists review_decision_supersedes_not_self_check;
alter table review_decision add constraint review_decision_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table specification_record drop constraint if exists specification_record_supersedes_not_self_check;
alter table specification_record add constraint specification_record_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table corpus_revision drop constraint if exists corpus_revision_supersedes_not_self_check;
alter table corpus_revision add constraint corpus_revision_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table distillation_run drop constraint if exists distillation_run_supersedes_not_self_check;
alter table distillation_run add constraint distillation_run_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table derived_artifact drop constraint if exists derived_artifact_supersedes_not_self_check;
alter table derived_artifact add constraint derived_artifact_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table projection_event drop constraint if exists projection_event_supersedes_not_self_check;
alter table projection_event add constraint projection_event_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

-- The identifier check 0005 wrote as '^\S+$' admits U+0085 and U+FEFF, which the domain's identifier
-- pattern refuses: holomind.domain.vocabularies.IDENTIFIER_PATTERN (generated from the pinned contracts)
-- excludes exactly the class below and requires at least one character. Every id, supersedes and *_id
-- column, and the operational pointer's value, is re-checked against that same class, spelled with the
-- \u escapes PostgreSQL's advanced regular expressions accept inside a bracket expression.

alter table work drop constraint if exists work_id_identifier_check;
alter table work add constraint work_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table work drop constraint if exists work_supersedes_identifier_check;
alter table work add constraint work_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table author drop constraint if exists author_id_identifier_check;
alter table author add constraint author_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table author drop constraint if exists author_supersedes_identifier_check;
alter table author add constraint author_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table tradition drop constraint if exists tradition_id_identifier_check;
alter table tradition add constraint tradition_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table tradition drop constraint if exists tradition_supersedes_identifier_check;
alter table tradition add constraint tradition_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table edition drop constraint if exists edition_id_identifier_check;
alter table edition add constraint edition_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table edition drop constraint if exists edition_supersedes_identifier_check;
alter table edition add constraint edition_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table digital_manifestation drop constraint if exists digital_manifestation_id_identifier_check;
alter table digital_manifestation add constraint digital_manifestation_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table digital_manifestation drop constraint if exists digital_manifestation_supersedes_identifier_check;
alter table digital_manifestation add constraint digital_manifestation_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table passage_revision drop constraint if exists passage_revision_id_identifier_check;
alter table passage_revision add constraint passage_revision_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table passage_revision drop constraint if exists passage_revision_supersedes_identifier_check;
alter table passage_revision add constraint passage_revision_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table translation_segment_revision drop constraint if exists translation_segment_revision_id_identifier_check;
alter table translation_segment_revision add constraint translation_segment_revision_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table translation_segment_revision drop constraint if exists translation_segment_revision_supersedes_identifier_check;
alter table translation_segment_revision add constraint translation_segment_revision_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table citation drop constraint if exists citation_id_identifier_check;
alter table citation add constraint citation_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table citation drop constraint if exists citation_supersedes_identifier_check;
alter table citation add constraint citation_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table assertion drop constraint if exists assertion_id_identifier_check;
alter table assertion add constraint assertion_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table assertion drop constraint if exists assertion_supersedes_identifier_check;
alter table assertion add constraint assertion_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table configuration drop constraint if exists configuration_id_identifier_check;
alter table configuration add constraint configuration_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table configuration drop constraint if exists configuration_supersedes_identifier_check;
alter table configuration add constraint configuration_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table review_decision drop constraint if exists review_decision_id_identifier_check;
alter table review_decision add constraint review_decision_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table review_decision drop constraint if exists review_decision_supersedes_identifier_check;
alter table review_decision add constraint review_decision_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table specification_record drop constraint if exists specification_record_id_identifier_check;
alter table specification_record add constraint specification_record_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table specification_record drop constraint if exists specification_record_supersedes_identifier_check;
alter table specification_record add constraint specification_record_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table corpus_revision drop constraint if exists corpus_revision_id_identifier_check;
alter table corpus_revision add constraint corpus_revision_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table corpus_revision drop constraint if exists corpus_revision_supersedes_identifier_check;
alter table corpus_revision add constraint corpus_revision_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table distillation_run drop constraint if exists distillation_run_id_identifier_check;
alter table distillation_run add constraint distillation_run_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table distillation_run drop constraint if exists distillation_run_supersedes_identifier_check;
alter table distillation_run add constraint distillation_run_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table derived_artifact drop constraint if exists derived_artifact_id_identifier_check;
alter table derived_artifact add constraint derived_artifact_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table derived_artifact drop constraint if exists derived_artifact_supersedes_identifier_check;
alter table derived_artifact add constraint derived_artifact_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table digital_manifestation drop constraint if exists digital_manifestation_edition_id_identifier_check;
alter table digital_manifestation add constraint digital_manifestation_edition_id_identifier_check
  check (edition_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table citation drop constraint if exists citation_manifestation_id_identifier_check;
alter table citation add constraint citation_manifestation_id_identifier_check
  check (manifestation_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table citation drop constraint if exists citation_translation_segment_id_identifier_check;
alter table citation add constraint citation_translation_segment_id_identifier_check
  check (translation_segment_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table projection_event drop constraint if exists projection_event_id_identifier_check;
alter table projection_event add constraint projection_event_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table projection_event drop constraint if exists projection_event_source_id_identifier_check;
alter table projection_event add constraint projection_event_source_id_identifier_check
  check (source_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table projection_event drop constraint if exists projection_event_supersedes_identifier_check;
alter table projection_event add constraint projection_event_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table projection_event_consumption drop constraint if exists projection_event_consumption_id_identifier_check;
alter table projection_event_consumption add constraint projection_event_consumption_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table projection_event_consumption drop constraint if exists projection_event_consumption_projection_event_id_identifier_check;
alter table projection_event_consumption add constraint projection_event_consumption_projection_event_id_identifier_check
  check (projection_event_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table job drop constraint if exists job_id_identifier_check;
alter table job add constraint job_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table job_event drop constraint if exists job_event_id_identifier_check;
alter table job_event add constraint job_event_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table job_event drop constraint if exists job_event_job_id_identifier_check;
alter table job_event add constraint job_event_job_id_identifier_check
  check (job_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table operational_pointer drop constraint if exists operational_pointer_value_identifier_check;
alter table operational_pointer add constraint operational_pointer_value_identifier_check
  check (value is null or value ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');
