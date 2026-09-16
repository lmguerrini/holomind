-- Precondition: guarded exactly as every migration from 0006 on is (see holomind.persistence.migrate for
-- the convention). Both tables below are created here for the first time (create table if not exists),
-- so a normal apply always finds nothing to guard against; the checks remain for a database that already
-- carries either table, built by hand outside this migration, holding rows this file's own constraints
-- could not represent.
do $$
declare
  offending bigint;
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'source_record'
  ) then
    execute format(
      $sql$select count(*) from source_record
        where id !~ %L
           or supersedes = id
           or (supersedes is not null and supersedes !~ %L)$sql$,
      '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$',
      '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'
    ) into offending;
    if offending > 0 then
      raise exception '% row(s) in source_record fall outside the shape 0007 requires; correct them before applying 0007',
        offending;
    end if;
  end if;

  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'manifestation_record'
  ) then
    execute format(
      $sql$select count(*) from manifestation_record
        where id !~ %L
           or supersedes = id
           or (supersedes is not null and supersedes !~ %L)
           or (source_id is not null and source_id !~ %L)
           or (storage_uri is not null and (storage_uri !~ %L or storage_uri ~ %L))
           or (sha256 is not null and sha256 !~ %L)$sql$,
      '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$',
      '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$',
      '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$',
      '^holomind://[a-z][a-z0-9_-]*/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$',
      '/\.+$',
      '^[0-9a-f]{64}$'
    ) into offending;
    if offending > 0 then
      raise exception '% row(s) in manifestation_record fall outside the shape 0007 requires; correct them before applying 0007',
        offending;
    end if;

    execute $sql$select count(*) from manifestation_record m
      where m.source_id is not null
        and not exists (select 1 from source_record s where s.id = m.source_id)$sql$
      into offending;
    if offending > 0 then
      raise exception '% row(s) in manifestation_record name a source_id absent from source_record; correct them before applying 0007',
        offending;
    end if;
  end if;
end $$;

-- source_record: one row per lineage entry of holomind.corpus.registry.SourceRecord, stored whole as
-- ``record`` -- the registry record is storage-independent and carries no recorded_at or supersedes
-- field of its own (holomind.corpus.registry, task A), so both are row bookkeeping here the same way
-- they are for projection_event's own domain-mapped columns.
create table if not exists source_record (
  id text primary key,
  supersedes text null references source_record(id),
  record jsonb not null,
  recorded_at timestamptz not null default now()
);

alter table source_record drop constraint if exists source_record_supersedes_not_self_check;
alter table source_record add constraint source_record_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table source_record drop constraint if exists source_record_id_identifier_check;
alter table source_record add constraint source_record_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table source_record drop constraint if exists source_record_supersedes_identifier_check;
alter table source_record add constraint source_record_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

-- manifestation_record: one row per lineage entry of holomind.corpus.registry.ManifestationRecord, stored
-- whole as ``record``. The registry record names no source of its own -- it is normally addressed as an
-- entry of a SourceRecord's own manifestations tuple -- so a standalone row also carries source_id,
-- naming the source_record it belongs to; storage_uri and sha256 are pulled out of ``record`` alongside
-- it, under the same allowlist and 64-hex check digital_manifestation's own columns carry (0004/0005),
-- so the database enforces the same shape on a standalone manifestation row. All three are nullable
-- because the registry record itself may state neither a digest nor a storage location; a null column
-- passes its check by the ordinary SQL rule (an unknown comparison is not a violation), and application
-- inserts always supply source_id.
create table if not exists manifestation_record (
  id text primary key,
  supersedes text null references manifestation_record(id),
  record jsonb not null,
  recorded_at timestamptz not null default now(),
  source_id text null references source_record(id),
  storage_uri text null,
  sha256 char(64) null
);

alter table manifestation_record drop constraint if exists manifestation_record_supersedes_not_self_check;
alter table manifestation_record add constraint manifestation_record_supersedes_not_self_check
  check (supersedes is null or supersedes <> id);

alter table manifestation_record drop constraint if exists manifestation_record_id_identifier_check;
alter table manifestation_record add constraint manifestation_record_id_identifier_check
  check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table manifestation_record drop constraint if exists manifestation_record_supersedes_identifier_check;
alter table manifestation_record add constraint manifestation_record_supersedes_identifier_check
  check (supersedes ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table manifestation_record drop constraint if exists manifestation_record_source_id_identifier_check;
alter table manifestation_record add constraint manifestation_record_source_id_identifier_check
  check (source_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$');

alter table manifestation_record drop constraint if exists manifestation_record_storage_uri_check;
alter table manifestation_record add constraint manifestation_record_storage_uri_check
  check (
    storage_uri ~ '^holomind://[a-z][a-z0-9_-]*/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$'
    and storage_uri !~ '/\.+$'
  );

alter table manifestation_record drop constraint if exists manifestation_record_sha256_check;
alter table manifestation_record add constraint manifestation_record_sha256_check
  check (sha256 ~ '^[0-9a-f]{64}$');

drop trigger if exists refuse_mutation on source_record;
create trigger refuse_mutation before update or delete on source_record
  for each row execute function refuse_canonical_mutation();
drop trigger if exists stamp_recorded_at on source_record;
create trigger stamp_recorded_at before insert on source_record
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on source_record;
create trigger refuse_truncate before truncate on source_record
  for each statement execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on manifestation_record;
create trigger refuse_mutation before update or delete on manifestation_record
  for each row execute function refuse_canonical_mutation();
drop trigger if exists stamp_recorded_at on manifestation_record;
create trigger stamp_recorded_at before insert on manifestation_record
  for each row execute function stamp_recorded_at();
drop trigger if exists refuse_truncate on manifestation_record;
create trigger refuse_truncate before truncate on manifestation_record
  for each statement execute function refuse_canonical_mutation();
